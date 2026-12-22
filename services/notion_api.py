import asyncio
from datetime import datetime
import logging

import httpx

from core.alerts import alerter
from core.config import config

logger = logging.getLogger(__name__)

BASE_URL = "https://api.notion.com/v1"
_HEADERS = {
    "Authorization": f"Bearer {config.NOTION_API_KEY}",
    "Content-Type": "application/json",
    "Notion-Version": config.NOTION_VERSION,
}

_notion_client: httpx.AsyncClient | None = None
_data_source_cache: dict[str, str] = {}
_resolve_lock = asyncio.Lock()


def _get_client() -> httpx.AsyncClient:
    global _notion_client
    if _notion_client is None or _notion_client.is_closed:
        _notion_client = httpx.AsyncClient(headers=_HEADERS, timeout=20.0)
    return _notion_client


async def close_notion_client() -> None:
    global _notion_client
    if _notion_client is not None and not _notion_client.is_closed:
        await _notion_client.aclose()
        _notion_client = None


def _today_local() -> str:
    return datetime.now(config.tz).strftime("%Y-%m-%d")


def _chunk_rich_text(text: str, chunk_size: int = 1900) -> list[dict]:
    """Splits text into chunks <= 1900 chars (Notion limit is 2000 chars per text block)."""
    clean = str(text or "")
    if not clean:
        return [{"text": {"content": ""}}]
    chunks = [clean[i : i + chunk_size] for i in range(0, len(clean), chunk_size)]
    return [{"text": {"content": chunk}} for chunk in chunks[:100]]


def _extract_plain_text(arr: list | None, fallback: str = "") -> str:
    if not isinstance(arr, list) or not arr:
        return fallback
    text = "".join(
        str(part.get("plain_text") or (part.get("text") or {}).get("content", ""))
        for part in arr
        if isinstance(part, dict)
    )
    return text or fallback


async def notion_request(
    method: str,
    endpoint: str,
    json_data: dict | None = None,
    *,
    suppress_alert_statuses: tuple[int, ...] = (),
) -> dict:
    client = _get_client()
    url = f"{BASE_URL}/{endpoint}"
    try:
        response = await client.request(method, url, json=json_data)
        if response.status_code >= 400:
            if response.status_code not in suppress_alert_statuses:
                err_preview = response.text[:400]
                level = "CRITICAL" if response.status_code in (401, 403) else "ERROR"
                await alerter.notify(
                    f"Notion API HTTP {response.status_code} ({method} {endpoint}): {err_preview}",
                    level=level,
                    key=f"notion_http_{response.status_code}_{endpoint.split('/')[0]}",
                )
            response.raise_for_status()
        return response.json()
    except httpx.TimeoutException:
        await alerter.error(
            f"Notion API timeout (20s) on {method} {endpoint}",
            key="notion_timeout",
        )
        raise
    except httpx.HTTPError as exc:
        if not isinstance(exc, httpx.HTTPStatusError):
            await alerter.error(
                f"Notion API network error on {method} {endpoint}: {type(exc).__name__}",
                key=f"notion_net_{type(exc).__name__}",
            )
        raise


async def _resolve_data_source_id(target_id: str) -> str:
    """Resolves either a database_id or a direct data_source_id for Notion API 2025-09-03+."""
    cleaned = target_id.strip()
    if cleaned in _data_source_cache:
        return _data_source_cache[cleaned]

    async with _resolve_lock:
        if cleaned in _data_source_cache:
            return _data_source_cache[cleaned]

        try:
            db = await notion_request(
                "GET",
                f"databases/{cleaned}",
                suppress_alert_statuses=(400, 404),
            )
            data_sources = db.get("data_sources") or []
            if data_sources and isinstance(data_sources[0], dict) and data_sources[0].get("id"):
                resolved = str(data_sources[0]["id"])
                if len(data_sources) > 1:
                    logger.warning(
                        "Database %s has %d data sources; using the first one (%s). "
                        "Provide the exact data_source_id in .env to target another.",
                        cleaned,
                        len(data_sources),
                        data_sources[0].get("name", resolved),
                    )
                _data_source_cache[cleaned] = resolved
                return resolved
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (400, 404):
                raise

        # Fallback: the configured value may already be a data_source_id
        await notion_request("GET", f"data_sources/{cleaned}")
        _data_source_cache[cleaned] = cleaned
        return cleaned


# === HABITS ===
async def get_today_habit() -> dict | None:
    ds_id = await _resolve_data_source_id(config.NOTION_HABITS_DB_ID)
    today = _today_local()
    data = await notion_request(
        "POST",
        f"data_sources/{ds_id}/query",
        {"filter": {"property": config.NOTION_HABIT_DATE_PROP, "date": {"equals": today}}},
    )

    results = data.get("results") or []
    if not results:
        return None

    page = results[0]
    props = page.get("properties", {})

    raw_rate = ((props.get(config.NOTION_HABIT_RATE_PROP) or {}).get("formula") or {}).get("number")
    rate = float(raw_rate) if raw_rate is not None else 0.0
    note = _extract_plain_text((props.get(config.NOTION_HABIT_NOTE_PROP) or {}).get("rich_text"))

    return {"page_id": page["id"], "rate": rate, "note": note}


async def update_habit_verdict(page_id: str, verdict: str) -> None:
    await notion_request(
        "PATCH",
        f"pages/{page_id}",
        {"properties": {config.NOTION_HABIT_VERDICT_PROP: {"rich_text": _chunk_rich_text(verdict)}}},
    )


async def create_today_habit_page() -> tuple[str, bool]:
    """Creates today's habit row if missing. Returns (page_id, is_new)."""
    today = _today_local()
    existing = await get_today_habit()
    if existing:
        return existing["page_id"], False

    ds_id = await _resolve_data_source_id(config.NOTION_HABITS_DB_ID)
    payload = {
        "parent": {"type": "data_source_id", "data_source_id": ds_id},
        "properties": {
            config.NOTION_HABIT_TITLE_PROP: {
                "title": [{"text": {"content": f"Daily Log - {today}"}}]
            },
            config.NOTION_HABIT_DATE_PROP: {"date": {"start": today}},
        },
    }
    res = await notion_request("POST", "pages", payload)
    return res["id"], True


async def update_habit_checkboxes(page_id: str, habit_names: list[str]) -> None:
    properties = {name: {"checkbox": True} for name in habit_names}
    await notion_request("PATCH", f"pages/{page_id}", {"properties": properties})


# === TASKS ===
async def create_task(task: str, date: str, severity: str) -> None:
    ds_id = await _resolve_data_source_id(config.NOTION_TASKS_DB_ID)
    await notion_request(
        "POST",
        "pages",
        {
            "parent": {"type": "data_source_id", "data_source_id": ds_id},
            "properties": {
                config.NOTION_TASK_TITLE_PROP: {"title": [{"text": {"content": task[:500]}}]},
                config.NOTION_TASK_DATE_PROP: {"date": {"start": date}},
                config.NOTION_TASK_STATUS_PROP: {"status": {"name": config.NOTION_STATUS_PENDING}},
                config.NOTION_TASK_SEVERITY_PROP: {"select": {"name": severity}},
            },
        },
    )


async def get_all_pending_tasks() -> list[dict]:
    ds_id = await _resolve_data_source_id(config.NOTION_TASKS_DB_ID)
    tasks: list[dict] = []
    start_cursor: str | None = None

    for _ in range(5):  # Up to 500 pending tasks per lookup
        payload: dict = {
            "filter": {
                "property": config.NOTION_TASK_STATUS_PROP,
                "status": {"equals": config.NOTION_STATUS_PENDING},
            }
        }
        if start_cursor:
            payload["start_cursor"] = start_cursor

        data = await notion_request("POST", f"data_sources/{ds_id}/query", payload)
        for page in data.get("results", []):
            props = page.get("properties", {})
            title = _extract_plain_text(
                (props.get(config.NOTION_TASK_TITLE_PROP) or {}).get("title"),
                fallback="Untitled",
            )
            tasks.append({"page_id": page["id"], "title": title})

        if not data.get("has_more") or not data.get("next_cursor"):
            break
        start_cursor = data["next_cursor"]

    return tasks


async def get_today_tasks() -> list[dict]:
    ds_id = await _resolve_data_source_id(config.NOTION_TASKS_DB_ID)
    today = _today_local()
    data = await notion_request(
        "POST",
        f"data_sources/{ds_id}/query",
        {
            "filter": {
                "and": [
                    {"property": config.NOTION_TASK_DATE_PROP, "date": {"equals": today}},
                    {
                        "property": config.NOTION_TASK_STATUS_PROP,
                        "status": {"equals": config.NOTION_STATUS_PENDING},
                    },
                ]
            }
        },
    )

    tasks: list[dict] = []
    for page in data.get("results", []):
        props = page.get("properties", {})
        title = _extract_plain_text(
            (props.get(config.NOTION_TASK_TITLE_PROP) or {}).get("title"),
            fallback="Untitled",
        )
        select_obj = (props.get(config.NOTION_TASK_SEVERITY_PROP) or {}).get("select")
        sev = select_obj.get("name", "Medium") if isinstance(select_obj, dict) else "Medium"
        tasks.append({"page_id": page["id"], "title": title, "severity": sev})
    return tasks


async def update_task_status(page_id: str, status: str) -> None:
    await notion_request(
        "PATCH",
        f"pages/{page_id}",
        {"properties": {config.NOTION_TASK_STATUS_PROP: {"status": {"name": status}}}},
    )


async def update_task_log(page_id: str, log_text: str) -> None:
    await notion_request(
        "PATCH",
        f"pages/{page_id}",
        {"properties": {config.NOTION_TASK_LOG_PROP: {"rich_text": _chunk_rich_text(log_text)}}},
    )
