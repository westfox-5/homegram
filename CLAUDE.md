# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

HomeGram is a modular Telegram bot for a household (python-telegram-bot v21/22, async), with optional Home Assistant integration. Everything (user-facing texts, commands, code, comments and docs) is in English.

## Commands

Always use the project virtualenv `.venv` for local tests and tooling, never the system Python:

```bash
.venv/bin/pytest                                  # all tests
.venv/bin/pytest tests/test_shopping.py           # one file
.venv/bin/pytest tests/test_shopping.py::test_parse_items   # one test
.venv/bin/ruff check && .venv/bin/ruff format --check   # lint, as in CI
.venv/bin/python -m homegram                      # run the bot (reads .env; set DATA_DIR=./data locally)
```

If `.venv` is missing: `python3 -m venv .venv && .venv/bin/pip install -e . --group dev`.
`uv` is not installed locally; the README, CI (`.github/workflows/ci.yml`) and the Dockerfile use `uv` with `uv.lock`, so update `uv.lock` when dependencies change. CI runs on Python 3.12: ruff check, ruff format --check, pytest.

pytest runs with `asyncio_mode = "auto"` (async tests need no marker). The `db` fixture in `tests/conftest.py` gives a migrated SQLite database in a tmp dir; Home Assistant HTTP calls are mocked with `respx`.

## Architecture

- **Entry point**: `__main__.py` loads `Settings` (pydantic-settings, env/.env) and calls `bot.build_application`, which registers the auth guard, every enabled feature and the error handler. `_post_init` opens the DB, builds the HA clients and the shopping backend, stores an `AppContext` in `app.bot_data`, runs each feature's `start` hook, then starts the HA WebSocket task.
- **AppContext** (`context.py`): the shared services (settings, db, repos, shopping backend, `ha`, `tracker`, `events`). Handlers get it with `get_ctx(context)`. `thread_id_of(message)` gives the forum topic id (0 = main chat).
- **Features** (`features/`): each module exposes `FEATURE = Feature(...)` (see `features/base.py`) and is listed in `FEATURES` in `features/__init__.py`. `enabled_features(settings)` filters by `requires_homeassistant` and `available(settings)`; disabled features register no handlers and no commands. Commands are `/<feature>` plus `/<feature>_<sub>` (e.g. `/shopping`, `/shopping_add`). The README "Adding a feature" section lists the steps.
- **Handler groups** matter: `auth.guard` runs in group -2 and stops unauthorized updates (`/id` is public); `prompts` runs in group -1 to capture answers to follow-up questions; feature handlers run after.
- **Prompts** (`prompts.py`): when a command lacks arguments, `prompts.ask(...)` stores a pending question per (user, topic); the next text message answers it via the handler registered with `prompts.on_answer(key, ...)`. Any command, ✖️ or `/cancel` cancels it; it expires after 10 minutes.
- **Topic bindings**: `/bind <feature>` stores (chat, thread, feature) in `topic_bindings`. Handlers check `ctx.bindings.features_for(chat_id, thread_id)`; notifications go through `notify.to_feature(...)` to every topic bound to that feature (none bound = nothing sent).
- **Home Assistant**: `integrations/homeassistant.py` is the REST client (raises `HomeAssistantError`, which the global error handler turns into a "HA unavailable" message). `integrations/ha_events.py` keeps a WebSocket connection and subscribes to HA *triggers*; features register them in their `start` hook with `ctx.events.subscribe(name, trigger, callback)` (inside `ctx.events.on_connect` if they need HA data first).
- **Shopping**: `ShoppingBackend` with SQLite (one list per chat) and Home Assistant to-do implementations, chosen by `SHOPPING_BACKEND`.
- **Tracker**: Home Assistant is the only source of truth. Each product link is a Scrape config entry in HA (title = URL, sensors named `<product> · <shop> · price|availability`); only muted products live in the bot DB. Shop profiles (URL normalization, CSS selectors) are in `features/tracker/shops.py`.
- **Database**: a single `homegram.db` in `DATA_DIR` (aiosqlite). Schema changes are appended to `MIGRATIONS` in `db/migrations.py`, applied at startup; never edit a released migration.
- **Configuration**: only environment variables, defined in `config.py`. `docker-compose.yml` lists every variable (`${VAR:-default}`), fed by a `.env` file or by the variables of the stack (Portainer), so a new setting needs `config.py`, `docker-compose.yml`, `.env.example` and the README table, plus `docs/home-assistant.md` when it needs something in Home Assistant.
- **Strings**: every user-facing text is in `strings.py` (English, HTML parse mode).
