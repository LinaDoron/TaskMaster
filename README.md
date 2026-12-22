# Taskmaster

A **single-owner, self-hosted** Telegram assistant powered by any OpenAI-compatible LLM and **Notion**. It parses natural-language messages into structured tasks and habit check-ins, sends scheduled morning task reminders with inline action buttons, and delivers an evening habit review — all in a configurable **persona** (neutral assistant, supportive coach, strict mentor, or your own custom YAML preset).

---

## Features

- **Natural-language commands (LLM-powered)**
  - Create tasks with due date and severity (`Low`, `Medium`, `CRITICAL`)
  - Close matching pending tasks by describing them
  - Create today's habit log page in Notion
  - Check off one or more habits from your custom `habits.yaml`
- **Free zero-LLM commands**
  - `/start`, `/help` — usage guide in the active persona's voice
  - `/ping` — active persona, model, timezone, and schedule
  - `/today` — today's pending tasks and habit completion summary straight from Notion
- **Scheduled check-ins** (configurable timezone & times via `.env`)
  - Morning task reminders with inline **Done / Cancel** buttons (keyboard removed after click)
  - Evening habit review saved both to Telegram and back to your Notion row
- **Pluggable personas (`personas/*.yaml`)**
  - Choose from `neutral`, `friendly_coach`, or `strict_mentor` (tough-love accountability without profanity or abuse), or create your own
- **Single-user security & reliability**
  - Strict `ADMIN_ID` allowlist with 1/hour rate-limited replies to unknown users (bounded memory)
  - Separation of `system` and `user` prompt roles to mitigate prompt injection
  - Automatic Notion `database_id` → `data_source_id` discovery (compatible with Notion API `2026-03-11`)
  - Rich-text chunking (1,900 chars) to respect Notion's 2,000-char block limit
  - JSON extraction fallback for free OpenRouter models that ignore `response_format`
  - Standard Python logging + throttled Telegram error alerts to `ADMIN_ID`
  - Graceful shutdown closing scheduler, `httpx`, `AsyncOpenAI`, and `aiogram` sessions

---

## Architecture

```mermaid
flowchart LR
    U[Owner in Telegram] <-->|aiogram polling| MW[AuthMiddleware\nADMIN_ID + rate limit]
    MW --> H[Handlers\n/start /ping /today + text + callbacks]
    S[APScheduler\nMorning & Evening Jobs] --> U
    S --> LLM[services/llm.py\nOpenAI-compatible API]
    H --> LLM
    H --> N[services/notion_api.py\nNotion REST API 2026-03-11]
    S --> N
    P[personas/*.yaml\n& habits.yaml] --> H
    P --> LLM
    P --> S
    H & S & LLM & N --> A[core/alerts.py\nLogging + Throttled Telegram Alerts]
    A --> U
```

---

## Project Structure

```text
taskmaster/
├── .env.example          # Environment variable template
├── .gitignore
├── LICENSE
├── README.md
├── requirements.txt
├── habits.yaml           # Your Notion habit checkbox columns + LLM hints
├── personas/             # Pluggable bot personalities
│   ├── neutral.yaml
│   ├── friendly_coach.yaml
│   └── strict_mentor.yaml
├── main.py               # Entry point, scheduler, graceful shutdown
├── core/
│   ├── config.py         # Pydantic BaseSettings & validators
│   ├── alerts.py         # Logging + throttled Telegram alerts to ADMIN_ID
│   ├── habits.py         # Loads & validates habits.yaml
│   └── persona.py        # Loads & validates personas/<BOT_PERSONA>.yaml
├── middlewares/
│   └── auth.py           # Single-owner guard + stranger cooldown
├── keyboards/
│   └── inline.py         # Done / Cancel inline keyboard
├── handlers/
│   ├── callbacks.py      # Button handlers updating Notion status
│   └── tasks.py          # /start, /help, /ping, /today + free-text handler
├── services/
│   ├── llm.py            # AsyncOpenAI client, JSON parsing, billing detection
│   └── notion_api.py     # Shared httpx AsyncClient, data_source discovery, chunking
└── scheduler/
    └── jobs.py           # Morning reminders & evening habit review jobs
```

---

## Prerequisites

- **Python 3.11+**
- A **Telegram** account and bot token
- A **Notion** workspace (free plan works)
- An API key for an **OpenAI-compatible LLM provider** (e.g., [OpenRouter](https://openrouter.ai/), [DeepSeek](https://platform.deepseek.com/), or [OpenAI](https://platform.openai.com/))

> **Single-owner design:** This bot stores zero user databases and only accepts commands from one `ADMIN_ID`. It is intentionally built as a self-hosted personal tool so you keep full control over your own data.

---

## Step-by-Step Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/<your-username>/taskmaster.git
cd taskmaster

python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
```

---

### 2. Telegram setup

1. Open [@BotFather](https://t.me/BotFather), run `/newbot`, and copy the bot token into `TELEGRAM_TOKEN` in `.env`.
2. Find your numeric Telegram user ID (for example via `@userinfobot` or by inspecting a Telegram update) and put it in `ADMIN_ID`.
3. Open your new bot in Telegram and press **Start** so it can send you scheduled messages and startup alerts.

---

### 3. Notion setup (updated for 2026)

Notion renamed *integrations* to **Connections**, moved developer tools behind **Developer Mode**, and migrated databases to the **data sources** model (`Notion-Version: 2025-09-03` / `2026-03-11`).

#### A. Create an Internal Connection & get your API token

1. In Notion (desktop or web), open **Settings → Connections** (if your workspace shows the newer Developer portal, enable **Settings → Developer Mode** first and open the developer section in the left sidebar — old links like `notion.so/my-integrations` also redirect to the right place).
2. Click **+ New connection** (choose **Internal connection**, not Public/OAuth).
   > **Note:** Notion also offers *Personal Access Tokens* (added in May 2026), which grant access to **everything** your user account can see. An **Internal connection** is safer for this bot because it can only access the two databases you explicitly share with it.
3. Give it a name (e.g., `Taskmaster`) and enable only these capabilities:
   - **Read content**
   - **Insert content**
   - **Update content**
4. Save and copy the **API token** into `NOTION_API_KEY` in `.env`.
   - Tokens created since September 2024 start with `ntn_`; older `secret_` tokens still work.

#### B. Create the two databases

Create two Notion databases (as full pages or inline tables). Column names are **case-sensitive** — match the defaults below, or override them in `.env`.

**1. Tasks Database (`NOTION_TASKS_DB_ID`)**

| Column Name | Notion Property Type | Notes |
| --- | --- | --- |
| `Task` | **Title** | Primary title column |
| `Due Date` | **Date** | Date the task should be reminded |
| `Status` | **Status** | Must include options: `Pending`, `Done`, `Canceled` |
| `Severity` | **Select** | Options: `Low`, `Medium`, `CRITICAL` |
| `AI Log` | **Text** (`rich_text`) | Bot saves the morning reminder here |

**2. Habits Database (`NOTION_HABITS_DB_ID`)**

| Column Name | Notion Property Type | Notes |
| --- | --- | --- |
| `Name` | **Title** | Bot sets this to `Daily Log - YYYY-MM-DD` |
| `Date` | **Date** | Unique date for each daily entry |
| `Completion Rate` | **Formula** | Must return a number from `0` to `1` (see below) |
| `Daily Note` | **Text** (`rich_text`) | Optional note you write (e.g., sick day, travel) |
| `AI Verdict` | **Text** (`rich_text`) | Bot saves the evening review here |
| *(your habits)* | **Checkbox** | One Checkbox column per entry in `habits.yaml` |

**Formula for `Completion Rate` (Notion Formulas 2.0):**

Assuming you use the 6 default habits from `habits.yaml`, paste this into the `Completion Rate` formula editor and set its **Number format** to **Percent** (with a bar/ring if you like):

```text
round(
  (
    toNumber(prop("Wake up on time")) +
    toNumber(prop("Workout")) +
    toNumber(prop("Reading")) +
    toNumber(prop("Walk (5,000 steps)")) +
    toNumber(prop("Language practice")) +
    toNumber(prop("Sleep on time"))
  ) / 6 * 100
) / 100
```

> **Customizing habits:** Replace the column names inside `prop("...")` with your exact habit checkbox column names, and change `6` to your total number of habits. The formula must evaluate to a decimal between `0` and `1` (Notion displays `0.5` as `50%`, and the API returns `0.5`).

#### C. Share both databases with your Connection (most common gotcha!)

For **both** databases:
1. Open the database page.
2. Click the **`•••`** menu in the top-right corner.
3. Choose **Connections** (or **Add connections**) and attach your `Taskmaster` connection.

If you skip this step, Notion returns `404 object_not_found` even when the ID is valid.

#### D. Copy Database IDs (or Data Source IDs)

You can use **either** ID — Taskmaster automatically resolves `database_id` → `data_source_id` on startup:

- **Database ID (from URL):** Open the database as a full page and copy the 32-character alphanumeric string after your workspace/page slash and **before** `?v=`.
- **Data Source ID (optional, recommended if your database has multiple data sources):** Open the database menu → **Manage data sources** → **Copy data source ID** (or turn on **Developer Mode** in Notion Settings to view IDs in the bottom bar / right-click menu).

Put them into `NOTION_TASKS_DB_ID` and `NOTION_HABITS_DB_ID` in `.env`.

> **API Version note:** This project targets `Notion-Version: 2026-03-11` (stable multi-source API without requiring `filter_properties` on every list query, which became mandatory in `2026-12-01`).

---

### 4. Configure your LLM provider

Set `LLM_API_KEY`, `LLM_BASE_URL`, and `LLM_MODEL` in `.env`. Any OpenAI-compatible Chat Completions endpoint works:

- **OpenRouter:** `LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL=deepseek/deepseek-chat` (or any model slug from OpenRouter)
- **DeepSeek direct:** `LLM_BASE_URL=https://api.deepseek.com`, `LLM_MODEL=deepseek-chat`
- **OpenAI:** `LLM_BASE_URL=https://api.openai.com/v1`, `LLM_MODEL=gpt-4o-mini`

---

### 5. Customize habits & persona

- **Habits:** Edit `habits.yaml` so every `name` matches a Checkbox column in your Notion Habits database. Optional `hint` text improves natural-language matching (for example, `"went for a jog"` → `"Workout"`).
- **Persona:** Set `BOT_PERSONA` in `.env` to:
  - `neutral` — calm, concise assistant
  - `friendly_coach` — warm, encouraging coach
  - `strict_mentor` — blunt, dryly sarcastic mentor *(for users motivated by tough love; no profanity or slurs)*
- **Custom persona:** Copy any file inside `personas/` (e.g., `personas/my_coach.yaml`), customize the prompts and reply templates, and set `BOT_PERSONA=my_coach` in `.env`.

---

### 6. Run the bot

```bash
python main.py
```

On startup you should see a confirmation message in Telegram with your active persona, schedule, timezone, and number of loaded habits.

---

## Usage Examples

Send plain messages to your bot in Telegram:

- *"Remind me tomorrow to pay rent — urgent"* → creates a `CRITICAL` task due tomorrow
- *"Finish reading chapter 4 on Friday, low priority"* → creates a `Low` task
- *"I paid the rent"* → finds the matching pending task and marks it `Done`
- *"Start today's habit log"* → creates today's row in the Habits database
- *"Did my workout and walked 6000 steps"* → checks off `Workout` and `Walk (5,000 steps)` for today (auto-creating today's row if missing)

Built-in commands (no LLM calls):
- `/start` or `/help` — instructions
- `/ping` — bot status, persona, model, timezone, and schedule
- `/today` — today's habit completion percentage + pending tasks

---

## Troubleshooting

- **Notion returns `404 object_not_found`:** Double-check that your Connection is attached to **both** databases via `••• → Connections`.
- **Notion returns `400 validation_error`:** A column name or property type doesn't match your database schema (remember `Status` must be the Notion **Status** type with `Pending`, `Done`, `Canceled`; `Severity` must be **Select**; `Completion Rate` must be **Formula** returning `0..1`).
- **Habit completion always shows `0%`:** Make sure your formula uses `toNumber(...)` and evaluates to a decimal `0..1` (formatted as **Percent**).
- **LLM returns empty JSON / formatting errors:** Some free OpenRouter models return empty content with `response_format: json_object`; Taskmaster automatically retries once without it. If issues persist, try another model slug in `LLM_MODEL`.
- **Bot reports billing/auth error (`401` / `402`):** Verify `LLM_API_KEY` and account credits/quota with your provider.
- **Wrong schedule time:** Verify `TIMEZONE` is a valid IANA name (e.g., `Europe/London`, `America/New_York`, `UTC`) and times use 24-hour `HH:MM` format. On Windows, ensure `tzdata` is installed (`pip install -r requirements.txt`).

---

## License

This project is licensed under the [MIT License](LICENSE).
