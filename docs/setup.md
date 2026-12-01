# Setup Guide — Opportunity Scout

## 1. Prerequisites
- **Python:** 3.10 or higher.
- **Telegram Bot Token:** Obtained from [@BotFather](https://t.me/botfather).
- **Google Gemini API Key:** Obtained from [Google AI Studio](https://aistudio.google.com/) for Google Gemma 4 26B A4B inference.
- **Browser Automation Engine:** Obscura binary installed in system PATH or Playwright browsers (`playwright install`).

*Note: No database (SQLite, PostgreSQL, Turso) or Redis installation is required.*

---

## 2. Environment Setup

### 2.1 Virtual Environment
```bash
python -m venv .venv
# On Windows (PowerShell):
.venv\Scripts\Activate.ps1
# On Linux / macOS:
source .venv/bin/activate
```

### 2.2 Dependencies
```bash
pip install -r requirements.txt
```

---

## 3. Configuration (`.env`)

Copy the configuration template:
```bash
cp .env.example .env
```

Populate the required configuration variables:
- `TELEGRAM_BOT_TOKEN`: Your Telegram bot API token (single server-side bot credential).
- `TELEGRAM_BOT_USERNAME`: (Optional) The public username of your bot. If omitted, Opportunity Scout automatically retrieves and verifies the bot's public username using Telegram's `getMe` API upon startup.
- `GEMINI_API_KEY`: Your Google AI Studio API key.

Ensure settings match your environment:
- `APP_ENV=development`
- `BOT_ACCESS_MODE=public`
- `AI_MODEL=gemma-4-26b-a4b-it`
- `OBSCURA_BINARY_PATH=/usr/local/bin/obscura` (or path to your local binary)

---

## 4. Running the Bot

Start the application process:
```bash
python scripts/run_bot.py
```

The bot will connect to Telegram via long polling and begin serving public users without any database initialization requirements.
