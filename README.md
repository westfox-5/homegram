# 🏠 HomeGram

A small, modular Telegram bot for your home. Add it to your household group chat (forum **topics** supported) and use it for everyday home stuff.

**Features**

- 🛒 **Shared shopping list**: add items with `/shopping_add`, see the list with `/shopping`, tick them off with inline buttons, clear completed ones.
- 📌 **Topic bindings**: attach a feature to a forum topic. In a topic bound to the shopping list, *any* message is added to the list. Anywhere, `+milk` adds and `-milk` removes, line by line.
- 💾 **Persistent state** in a single SQLite file: survives restarts and upgrades.
- 🏡 **Optional Home Assistant integration**: use a Home Assistant to-do entity as the shopping list.
- 📈 **Price tracker** *(Home Assistant only)*: track prices and stock of products across shops with `/tracker_add`; the bot creates the scrapers in Home Assistant for you and posts price and stock changes to a topic.
- 🎬 **Scenes** *(Home Assistant only)*: `/scenes` runs your Home Assistant scenes and scripts from buttons.
- ⚡️ **Energy** *(Home Assistant only)*: `/energy` shows solar, battery, house and grid; a daily report and solar surplus alerts go to a topic.
- 🤖 **Robot vacuum** *(Home Assistant only)*: notifications when it starts, gets stuck or a part wears out.
- 🗑 **Waste collection** *(Home Assistant only)*: `/waste` lists the next pickups; a reminder with "Done" / "Not needed" buttons the evening before.
- 🔒 **Whitelist** of users and chats.

**New here? The [User guide](#user-guide) explains every feature step by step, the [Quick start](#quick-start) gets the bot running, and the [Home Assistant guide](docs/home-assistant.md) connects it to Home Assistant.**

Commands are grouped by feature: each feature has a main command (`/shopping`, `/tracker`) and sub-commands prefixed with its name (`/shopping_add`, `/tracker_add`, …). `/shopping <items>` also adds the items.

All the bot's messages are in English (they live in [`src/homegram/strings.py`](src/homegram/strings.py), so you can translate them).

## Commands

| Command | Description |
| --- | --- |
| `/help` | List commands and the features active in the current topic |
| `/ping` | Check that the bot, the database and Home Assistant (if configured) are working |
| `/id` | Show chat, topic and user ids (available to everyone, useful for setup) |
| `/cancel` | Cancel the pending follow-up question |
| `/bind [feature]` | Attach a feature to the current topic (e.g. `/bind shopping`; without it, pick from buttons) |
| `/unbind [feature]` | Detach a feature from the current topic |
| `/bindings` | List the topic bindings of this chat |
| `/shopping` | Show the shopping list with ✅ buttons |
| `/shopping_add [milk, eggs]` | Add one or more items (commas, semicolons or new lines separate them) |
| `/tracker` | Prices and stock of the tracked products, with 🗑 buttons to remove a shop *(Home Assistant only)* |
| `/tracker_add [product] [link]` | Track a product page. With the name of a product already tracked, adds another shop *(Home Assistant only)* |
| `/tracker_refresh` | Scrape every tracked page now instead of waiting for the next scheduled refresh, then show the updated prices *(Home Assistant only)* |
| `/tracker_remove [product]` | Stop tracking a product and delete all its scrapers *(Home Assistant only)* |
| `/tracker_notifications` | Where the tracker notifications go, and which products to mute *(Home Assistant only)* |
| `/scenes` | Buttons to run Home Assistant scenes and scripts *(Home Assistant only)* |
| `/energy` | Solar, battery, house and grid now and today, tomorrow's forecast *(Home Assistant, `ENERGY_*` set)* |
| `/waste` | Next waste pickups *(Home Assistant, waste_collection_schedule)* |

Arguments in brackets can be left out: the bot then asks for them. For example `/tracker_add` alone shows the tracked products as buttons (to add another shop to one of them) and waits for the link of a new product, then for its name. The next text message you send in the same chat or topic is the answer; any other command, the ✖️ button or `/cancel` cancel the question, and it expires after 10 minutes.

## User guide

How to use every feature once the bot is running. Messages and buttons are shown as the bot writes them. Features marked *(Home Assistant)* exist only when the bot is connected to Home Assistant and the related settings are filled in (see [Configuration](#configuration)); otherwise their commands are not in the menu.

### The basics

**Who can use it.** Only the chats and users in the whitelist (`ALLOWED_CHAT_IDS`, `ALLOWED_USER_IDS`). Everyone else gets *⛔️ You are not allowed to use this bot.* — except for `/id`, which works for anyone so you can find the ids during setup.

**Group, topics and private chat.** The bot works in a private chat and in groups. In a group with **forum topics** you can dedicate a topic to a feature (see [Topics](#topics-one-place-per-feature)). Commands work everywhere; notifications only go to the topics you choose.

**Useful commands**

| Command | What it does |
| --- | --- |
| `/help` (or `/start`) | Lists every available command. Inside a topic it also says which features are attached to it and what happens there |
| `/ping` | 🏓 Pong, plus the state of the database and of Home Assistant (*ok* / *unreachable*). The first thing to try when something does not answer |
| `/id` | Chat, topic and user ids |
| `/cancel` | Cancels the question the bot is waiting for |

**When a command needs more information, the bot asks.** You can always write everything in one go (`/shopping_add milk, eggs`), but if you leave something out the bot asks for it (*🛒 What should I add to the list?*). Then:

- your **next text message** in the same chat or topic is the answer (only a message from the person who ran the command counts);
- **✖️ Cancel**, `/cancel` or any other command drops the question; after **10 minutes** it expires (*⌛ Question expired: run the command again.*);
- if the bot's privacy mode is still on in BotFather, it can only read **replies** to its own messages: the question then says *↩️ Reply to this message.*

### Topics: one place per feature

In a forum group, attach a feature to a topic by writing in that topic:

```
/bind shopping
```

`/bind` alone shows a button for each feature. `/unbind` detaches one (again, with buttons if you do not name it), and `/bindings` lists all the attachments of the chat. A topic can hold several features, and a feature can be attached to several topics: notifications are then sent to each of them. `/bind` only works in groups.

What attaching does depends on the feature:

| Feature | In its topic |
| --- | --- |
| `shopping` | **Every message** written there is added to the shopping list |
| `tracker` | Price and stock notifications arrive here |
| `vacuum` | Robot vacuum notifications arrive here |
| `energy` | The evening energy report and the solar surplus alerts arrive here |
| `waste` | The waste collection reminder arrives here |
| `home` | The "empty house, something is still on" alert and the "start the robot?" question arrive here |
| `scenes` | Nothing is sent: it just marks the topic where you use `/scenes` |

**A notification feature that is not attached anywhere sends nothing.** A typical setup: a "🛒 Shopping" topic with `shopping`, a "Tracker" topic with `tracker`, and a "Home" topic with `vacuum`, `energy`, `waste`, `home` and `scenes`.

### 🛒 Shopping list

**Add items**, in any of these ways:

- `/shopping_add milk, eggs, bread` — commas, semicolons or new lines separate the items; bullets and numbers at the start of a line (`-`, `•`, `1.`) are removed, so you can paste a list;
- `/shopping_add` alone — the bot asks what to add (`/shopping milk` works too);
- **shortcut, one message**: write `+milk, eggs` to add and `-milk` to remove (tick off). It works **line by line**, so one message can mix `+bread` and `-eggs`. The bot reacts with 👍 instead of answering; if an item to remove is not on the list it says so. A removal matches the item name ignoring case, or a part of it when that is unambiguous. The dash must touch the word (`-milk`): `- milk` is read as a bullet to add. This needs the bot's privacy mode **off** (see Quick start), otherwise Telegram does not deliver plain messages in groups;
- in a topic attached with `/bind shopping`, lines without a prefix are added too: just write `milk` or a whole list.

**See and tick off.** `/shopping` shows the list (*🛒 Shopping list (5)*) with one **✅** button per item: tap it when you put the item in the cart. **🔄 Refresh** reloads the list, **🧹 Clear completed** deletes the ticked items for good. Up to 30 items are shown; the rest are counted (*…and 4 more*).

**The list keeps itself up to date.** The last list message sent in the chat is updated in place whenever someone adds or ticks something, so you do not need to call `/shopping` again.

**Where the list lives.** With `SHOPPING_BACKEND=sqlite` each chat has its own list, stored in the bot's database. With `SHOPPING_BACKEND=homeassistant` the list is the Home Assistant to-do list (`HA_SHOPPING_ENTITY`): the same one in every chat and in the Home Assistant app, so you can also add items by voice or from the phone.

### 📈 Price tracker *(Home Assistant)*

Follows the price and the availability of products on **wisp.store** and **Amazon** (`.it`, `.de`, `.fr`, `.es`). A product can be tracked on several shops, to compare them.

**Track a product**

- `/tracker_add U7 Pro Wall https://wisp.store/…` — name and link in one go;
- `/tracker_add` alone — the bot shows the products you already track as buttons (tap one to add **another shop** to it) and otherwise waits for the link of a new product, then asks its name;
- to add a second shop to a product, use the same name: `/tracker_add U7 Pro Wall https://www.amazon.it/dp/…`.

Amazon share links from the app (`amzn.eu/d/…`, `amzn.to`, `a.co`) work too. The bot answers *✅ Now tracking U7 Pro Wall on wisp.store*. If the price stays empty after a while, the shop may be blocking the requests or the link is not a product page. The same link cannot be tracked twice, and a product has at most one link per shop (delete the old one to replace it).

**See prices.** `/tracker` lists every product with its shops: price, availability (number of pieces, *❌ out of stock* or *❔ n/a*) and a link to the page. **The best price among the shops that have it in stock is in bold.** Pages are refreshed three times a day (00:00, 08:00, 16:00); `/tracker_refresh` refreshes them now and then shows the new prices — use it sparingly, shops limit frequent requests.

**Remove.** In `/tracker`, the **🗑 product · shop** buttons delete a single shop (after a confirmation). `/tracker_remove U7 Pro Wall` (or `/tracker_remove` alone, to pick from buttons) stops tracking the product on all its shops, after a confirmation that says how many scrapers it deletes from Home Assistant.

**Notifications** (topic attached with `/bind tracker`):

- 🔴 / 🟢 the price changed by **at least €1** — *wisp.store: €189.00 → €179.00 (▼ €10.00)*;
- ✅ back in stock, ❌ sold out (not every piece sold).

Every notification has a **🔕 Mute this product** button. `/tracker_notifications` shows where the notifications go and lists the products with 🔔 / 🔕: tap one to mute or unmute it.

### 🎬 Scenes *(Home Assistant)*

`/scenes` shows a button for each Home Assistant scene or script (the list in `HA_SCENES`, or every scene and every script that needs no input). Tap one to run it: the bot confirms with *▶️ Evening started* and the message remembers the last one (*Last: 🌆 Evening · Davide at 19:42*). Scripts start in the background, so the button answers at once even if the script takes minutes.

### ⚡️ Energy *(Home Assistant)*

`/energy` shows, for the sensors that are configured (missing ones are simply left out):

- **now**: solar production, house consumption, battery (charge % and whether it is charging or in use), grid (*importing* = buying, *exporting* = selling);
- **today**: energy produced (with the forecast), consumed, **self-sufficiency** (the share of the consumption not bought from the grid), bought and sold;
- **tomorrow**: the solar forecast and the time of the peak; above 8 kWh it suggests *Good day for the washing machine and the dishwasher*.

**Notifications** (topic attached with `/bind energy`):

- **☀️ Solar surplus** — you have been selling more than `ENERGY_SURPLUS_KW` (1 kW) to the grid for 10 minutes: a good moment for the washing machine, the dishwasher or the oven. At most once a day.
- **🌙 Energy today** at `ENERGY_REPORT_TIME` (21:00): today's totals and tomorrow's forecast.

### 🤖 Robot vacuum *(Home Assistant)*

Notifications only (topic attached with `/bind vacuum`):

- **🤖 Cleaning started** — the robot left the dock, with its battery level. Robots that go back to wash the mop are announced only once per cleaning: the next start counts as new only after 10 minutes at the dock.
- **🤖 Robot error** — stuck or in error for a minute, with the robot's own description of the problem when available.
- **🧰 Part worn out** — a brush, the filter, the dust bag, the mop or the detergent dropped below `VACUUM_PARTS_THRESHOLD` (10%).

### 🗑 Waste collection *(Home Assistant)*

`/waste` lists the pickups of the next 14 days, with *(today)* and *(tomorrow)* marked: *Thu 12 Nov (tomorrow): 🔵 Plastic, 🟤 Organic*.

**Reminder** (topic attached with `/bind waste`): at `WASTE_REMINDER_TIME` (15:30), if something is collected tomorrow — *🗑 Tomorrow: 🔵 PLASTIC + 🟤 ORGANIC. Tonight put out the plastic and the organic waste.* — with two buttons:

- **✅ Done** — you put the bins out;
- **👌 Not needed** — nothing to put out this time.

The first tap closes the reminder for everyone (*✅ Done by Ilenia*), in every topic. If nobody taps, it is repeated at `WASTE_REPEAT_TIME` (20:00) with *⏰ Remember to put out…*.

### 🏠 Empty house *(Home Assistant)*

Needs Home Assistant to know who is at home (people with a phone tracker; `HA_HOME_ZONE` counts them) and, for the first message, either the scene you run when going out (`HA_HOME_SCENE`) or a list of devices to check (`HA_HOME_DEVICES`).

**The "going out" scene.** With `HA_HOME_SCENE` set (a script or scene, e.g. `script.away`), when **nobody has been at home for `HOME_EMPTY_MINUTES` (15)** the bot writes in the topic attached with `/bind home`:

> 🏠 **Empty house**
> You left, but you did not run the **Away** scene. Shall I run it?

with **✅ Yes, run Away** and **👌 No, leave it**. The first tap closes the question for everyone, in every topic (*▶️ Scene run by Davide at 10:32*).

- Not asked when the scene ran in the last hour (you usually run it as you leave), is running now, or during `HOME_QUIET_HOURS` (23:00–07:00: at night phones often drop the Wi-Fi and the house looks empty when it is not).
- If someone is already back when you tap ✅, the scene does **not** run (*Someone is already home*) and the question closes: it would switch things off on people who are at home.
- Only the latest question is live: the buttons of an earlier departure answer *Question expired*.

**What was left on.** Without `HA_HOME_SCENE`, when nobody has been at home for `HOME_EMPTY_MINUTES` the bot checks the `HA_HOME_DEVICES` instead and, if something was left on, writes in the topic attached with `/bind home`:

> 🏠 **Empty house**
> Everyone has left, but these are still on:
> • Living room AC
> • TV

with a **⏻** button for each device and **⏻ Turn everything off**. After a tap the message shows what is still on and who turned off what (*Turned off TV · Davide at 10:32*); when everything is off it says *✅ Everything is off.* and the buttons go away.

- What counts as on: air conditioners not *off*, a TV or media player that is playing or on (not *off*, *standby* or *idle*), lights and plugs *on*. **Covers** count only when open **after sunset**, and their button closes them.
- **Nothing is sent** when everything is already off, or during `HOME_QUIET_HOURS` (23:00–07:00): at night phones often drop the Wi-Fi and the house looks empty when it is not. If you leave during those hours, no alert comes later either.
- The buttons only control the devices in `HA_HOME_DEVICES`, and they still work after you are back.

**Start the robot vacuum.** With `HA_VACUUM` set, the same empty house also brings a second message in the `home` topic:

> 🤖 **Empty house**
> The robot has not cleaned yet today. Shall I start it?

with **▶️ Start** (starts a full cleaning) and **👌 Not needed**. The first tap closes the question for everyone, in every topic (*▶️ Started by Davide at 10:32*). It is asked:

- only during `HOME_VACUUM_HOURS` (08:00–20:00; empty: never);
- only when the robot is at the dock and has **not cleaned yet today** (any cleaning since midnight, also one started from the robot's app or its own schedule);
- at most **once a day**, even if you leave again later, and also when nothing was left on.

If the robot is in error when you tap ▶️ Start, the bot says so and leaves the question open.

## Quick start

### 1. Create the bot

1. Talk to [@BotFather](https://t.me/BotFather), run `/newbot` and copy the token.
2. Run `/setprivacy` → choose your bot → **Disable**. This lets the bot read normal messages in a bound topic and the answers to its questions (otherwise it only sees commands and replies to its own messages). Telegram applies the change to a group only after you remove the bot and add it again; making the bot an admin of the group works too. The bot logs a warning at startup while privacy mode is on, and its questions then ask you to reply to them.
3. Add the bot to your group.

### 2. Configure

```bash
git clone https://github.com/westfox-5/homegram.git
cd homegram
cp .env.example .env
```

Set `TELEGRAM_BOT_TOKEN` in `.env`. To find the ids to allow, start the bot and send `/id` in the group (or in a private chat with the bot), then fill in:

- `ALLOWED_CHAT_IDS`: your group id (e.g. `-1001234567890`). Everyone in the group can use the bot.
- `ALLOWED_USER_IDS`: users allowed anywhere, including private chats with the bot.

After changing `.env`, run `docker compose up -d` again: it recreates the container with the new values.

### 3. Run with Docker

The compose file runs the prebuilt image from GHCR (`linux/amd64` and `linux/arm64`). Everything is configured through `.env`; nothing is baked into the image.

```bash
docker compose up -d
docker compose logs -f
```

Pin a version with `HOMEGRAM_VERSION=0.1.0-alpha.1` in `.env`, or build from source with `docker compose build`.

Settings come from a `.env` file next to `docker-compose.yml`, or from the variables of the stack on Portainer and similar tools: the compose file lists every variable with its default.

### 4. Set up topics

In your group, open the topic you want to use for groceries (e.g. "🛒 Shopping") and send:

```
/bind shopping
```

From now on, every message written in that topic is added to the list (the bot reacts with 👍). Use `/shopping` to see it and tick items off.

### 5. Connect Home Assistant (optional)

Follow the **[Home Assistant guide](docs/home-assistant.md)**.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | — | Bot token from BotFather (required) |
| `ALLOWED_USER_IDS` | empty | Comma-separated Telegram user ids |
| `ALLOWED_CHAT_IDS` | empty | Comma-separated chat ids |
| `DATA_DIR` | `/data` | Folder holding `homegram.db` (used with every backend). |
| `PUID` / `PGID` | `1000` | Docker only: user/group the bot runs as; `DATA_DIR` is chown'ed to them at startup, so bind mounts owned by root work |
| `LOG_LEVEL` | `INFO` | Python log level |
| `SHOPPING_BACKEND` | `sqlite` | `sqlite` (one list per chat) or `homeassistant` |
| `HA_URL` | — | e.g. `http://homeassistant.local:8123` |
| `HA_TOKEN` | — | Home Assistant long-lived access token |
| `HA_SHOPPING_ENTITY` | `todo.shopping_list` | To-do entity used by the `homeassistant` backend |
| `HA_SCENES` | auto | Comma-separated scenes/scripts for `/scenes`. Empty: every `scene.*` and every script without input fields |
| `HA_VACUUM` | — | Robot vacuum entity; enables the `vacuum` notifications |
| `HA_VACUUM_BATTERY` / `HA_VACUUM_ERROR` | auto | Battery sensor and error sensor (its `description` attribute) of the robot. Empty: found on the robot's device |
| `HA_VACUUM_PARTS` | auto | Comma-separated lifespan sensors (%). Empty: every `%` sensor of the robot's device |
| `VACUUM_PARTS_THRESHOLD` | `10` | Notify when a part drops below this % |
| `HA_WASTE_SENSORS` | auto | Comma-separated waste_collection_schedule sensors. Empty: all of them |
| `WASTE_REMINDER_TIME` / `WASTE_REPEAT_TIME` | `15:30` / `20:00` | Reminder the evening before a pickup, and its repetition if nobody answered (empty: no repetition) |
| `HA_HOME_SCENE` | — | Script or scene you run when going out (e.g. `script.away`). An empty house then asks "shall I run it?" (unless it ran in the last hour) instead of listing what was left on; enables the `home` notifications |
| `HA_HOME_DEVICES` | — | Comma-separated devices to check when the house is empty (climate, media players, lights, switches, covers), used when `HA_HOME_SCENE` is not set; enables the `home` notifications (`HA_VACUUM` alone enables only the robot question) |
| `HA_HOME_ZONE` | `zone.home` | Zone whose state is the number of people at home |
| `HOME_EMPTY_MINUTES` | `15` | Minutes with nobody at home before the check |
| `HOME_QUIET_HOURS` | `23:00-07:00` | No `home` notification in this window (phones that drop the Wi-Fi at night look away); empty: always |
| `HOME_VACUUM_HOURS` | `08:00-20:00` | With `HA_VACUUM`, an empty house in this window asks whether to start the robot, if it has not cleaned yet today; empty: never |
| `ENERGY_SOLAR_POWER`, `ENERGY_LOAD_POWER`, `ENERGY_GRID_POWER`, `ENERGY_BATTERY_POWER`, `ENERGY_BATTERY_SOC` | — | Power sensors (W or kW) and battery %. Grid: > 0 import, < 0 export. Battery: > 0 charging |
| `ENERGY_SOLAR_TODAY`, `ENERGY_LOAD_TODAY`, `ENERGY_IMPORT_TODAY`, `ENERGY_EXPORT_TODAY` | — | Today's totals (kWh) |
| `ENERGY_FORECAST_TOMORROW`, `ENERGY_PEAK_TOMORROW` | — | Solar forecast (e.g. Forecast.Solar): kWh and the time of tomorrow's peak |
| `ENERGY_SURPLUS_KW` | `1` | Surplus alert when exporting more than this for 10 minutes (once a day) |
| `ENERGY_REPORT_TIME` | `21:00` | Daily energy report (empty: off) |
| `HOMEGRAM_VERSION` | `latest` | Image tag used by `docker-compose.yml` |

If both whitelists are empty, the bot ignores everyone except for `/id`.

## Home Assistant (optional)

Without Home Assistant the bot is a shopping-list bot. Setting `HA_URL` and `HA_TOKEN` unlocks the tracker, scenes and notifications; the **[Home Assistant guide](docs/home-assistant.md)** explains, step by step, the token (it must belong to an administrator), the URL to use from the container, what each feature needs in Home Assistant, and how to troubleshoot. You do not need to add automations or YAML to Home Assistant.

With `SHOPPING_BACKEND=homeassistant` the shopping list is a Home Assistant to-do entity (`HA_SHOPPING_ENTITY`), shared by every chat and by the Home Assistant app. `/ping` reports whether Home Assistant is reachable.

## Price tracker (Home Assistant)

> [!IMPORTANT]
> The price tracker works **only when the bot is connected to Home Assistant** (`HA_URL` and `HA_TOKEN` set). Without them the `/tracker*` commands are not registered and do not appear in the command menu.
> The token must belong to a Home Assistant **administrator**: the bot creates and deletes [Scrape](https://www.home-assistant.io/integrations/scrape/) integrations, which requires admin rights.

```
/tracker_add U7 Pro Wall https://wisp.store/unifi/10765-ubiquiti-unifi-u7-pro-wall-u7-pro-wall.html
/tracker_add U7 Pro Wall https://www.amazon.it/dp/B0D9JTNXNL
/tracker
/tracker_refresh
/tracker_notifications
/tracker_remove U7 Pro Wall
```

Supported shops: **wisp.store** and **Amazon** (`.it`, `.de`, `.fr`, `.es`). Amazon app share links (`https://amzn.eu/d/…`, `amzn.to`, `a.co`) work too: the bot follows the redirect to the product page. Shop profiles (URL normalization and CSS selectors) live in [`src/homegram/features/tracker/shops.py`](src/homegram/features/tracker/shops.py).

How it works:

- Each link is a Scrape config entry in Home Assistant (its title is the product URL) with two sensors named `<product> · <shop> · price` and `<product> · <shop> · availability`. Home Assistant is the only source of truth: nothing about the tracker is stored in the bot's database.
- The bot refreshes every page every 8 hours (`homeassistant.update_entity`, at 00:00, 08:00 and 16:00) and turns off Home Assistant's own polling of those entries (every 10 minutes, not configurable from the UI). `/tracker_refresh` refreshes them on demand (one refresh at a time, scheduled or manual: don't overdo it, shops rate-limit frequent requests). While the bot is offline the sensors are not refreshed. At every connection the bot also updates entries created with an older shop profile (e.g. the request headers).
- Requests use a browser User-Agent: wisp.store (behind Cloudflare) answers 403 to Home Assistant's own. Some shops may still start blocking requests: the price sensor then becomes *unavailable* instead of showing a wrong value.
- Dashboards and automations can find every tracked product through the same naming convention, e.g. in a template: `integration_entities('scrape')` + `state_attr(e, 'friendly_name').split(' · ')`, and the URL with `config_entry_attr(config_entry_id(e), 'title')`.
- **Notifications** go to the topics bound with `/bind tracker` (`/unbind tracker` to stop): a price change of at least €1 (🔴 up, 🟢 down), or a product going in or out of stock (not every piece sold). Each one has a button to mute that product; `/tracker_notifications` shows where they go and mutes or unmutes products. Muted products are stored in the bot's database.

## Notifications from Home Assistant

Some features post Home Assistant events to a topic. Bind each one to the topic where you want it, e.g. `/bind tracker` in a "Tracker" topic and `/bind vacuum`, `/bind energy`, `/bind waste`, `/bind home` in a "Home" topic. A feature that is not bound anywhere sends nothing.

| Feature | Sends |
| --- | --- |
| `tracker` | Price (±€1) and stock changes of the tracked products |
| `vacuum` | The robot vacuum starts cleaning (once, not when it goes back to wash the mop), is stuck or in error for a minute, a part drops below `VACUUM_PARTS_THRESHOLD` |
| `energy` | Solar surplus (export above `ENERGY_SURPLUS_KW` for 10 minutes, once a day), daily report at `ENERGY_REPORT_TIME` |
| `waste` | At `WASTE_REMINDER_TIME`, if something is collected tomorrow: what to put out, with ✅ Done / 👌 Not needed buttons. Repeated at `WASTE_REPEAT_TIME` if nobody tapped them |
| `home` | Nobody at home for `HOME_EMPTY_MINUTES`: with `HA_HOME_SCENE`, "you left without the scene, shall I run it?" (not if it ran in the last hour; it does not run if someone is back); otherwise the `HA_HOME_DEVICES` still on (covers: open after sunset), with a button to turn off each one and ⏻ Turn everything off. Nothing if everything is off or during `HOME_QUIET_HOURS`. With `HA_VACUUM`, during `HOME_VACUUM_HOURS`: ▶️ Start / 👌 Not needed to start the robot, if it has not cleaned yet today (once a day) |
| `scenes` | Nothing: bind it to the topic where you use `/scenes` |

How it works: the bot keeps a connection to the Home Assistant WebSocket API and subscribes to *triggers* (state, numeric state, time of day), the same ones you would use in an automation. Home Assistant evaluates them, including durations and times in its own time zone, and tells the bot when they fire. Events that fire while the bot is offline are lost. If you used Home Assistant automations for the same notifications, turn them off to avoid duplicates.

## Data and backups

All the bot's state (topic bindings, the SQLite shopping list, small per-chat settings) is stored in `homegram.db` inside the `homegram-data` Docker volume. Schema migrations run automatically at startup, so upgrading the image keeps your data.

Backup:

```bash
docker compose exec homegram python -c "import sqlite3; sqlite3.connect('/data/homegram.db').backup(sqlite3.connect('/data/backup.db'))"
docker compose cp homegram:/data/backup.db ./homegram-backup.db
```

## Development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
uv run python -m homegram   # reads .env from the current directory
```

When running locally, set `DATA_DIR=./data` in `.env`.

### Project layout

```
src/homegram/
├── bot.py              # wiring: DB lifecycle, auth guard, features, error handler
├── config.py           # settings from env
├── auth.py             # whitelist guard
├── strings.py          # user-facing texts
├── prompts.py          # follow-up questions for missing command arguments
├── notify.py           # post a feature's notifications to its bound topics
├── db/                 # SQLite connection, migrations, repositories
├── integrations/       # Home Assistant REST client and WebSocket events
└── features/           # one module per feature (core, topics, shopping, tracker, scenes,
                        # energy, vacuum, waste, home)
```

### Adding a feature

1. Create `src/homegram/features/<name>.py` with a `register(app)` function and a `FEATURE = Feature(...)`.
2. Add it to `FEATURES` in [`src/homegram/features/__init__.py`](src/homegram/features/__init__.py).
3. If it needs new tables, append a migration to [`src/homegram/db/migrations.py`](src/homegram/db/migrations.py) (never edit released ones).
4. Set `bindable=True` if it can be attached to a topic, then check `ctx.bindings.features_for(chat_id, thread_id)` in your handlers.
5. Set `requires_homeassistant=True` if it only makes sense with Home Assistant: it is then registered only when `HA_URL` and `HA_TOKEN` are set. Use `available=` for extra conditions on the settings (e.g. an entity must be configured).
6. To notify from Home Assistant events, set `start=` to a coroutine that registers triggers with `ctx.events.subscribe(name, trigger, callback)` (inside an `ctx.events.on_connect` hook if they depend on HA data) and posts with `notify.to_feature(...)`.
7. To ask for missing command arguments, use `prompts.ask(...)` and register the answer handler with `prompts.on_answer(...)`.

## License

[MIT](LICENSE)
