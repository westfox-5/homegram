# Home Assistant guide

HomeGram works on its own as a shopping-list bot. Connecting it to your Home Assistant (HA) unlocks the price tracker, scenes, and the energy, robot vacuum, waste and empty-house features.

**You do not need to write any automation, helper or YAML in Home Assistant.** What you need is a token, a reachable URL, and (per feature) the integration or entities listed below. The bot subscribes to HA triggers by itself.

- [1. Connect the bot](#1-connect-the-bot)
- [2. What each feature needs](#2-what-each-feature-needs)
- [3. Feature by feature](#3-feature-by-feature)
- [4. What the bot does in your Home Assistant](#4-what-the-bot-does-in-your-home-assistant)
- [5. Troubleshooting](#5-troubleshooting)

## 1. Connect the bot

1. **Create a token.** In HA open your profile (bottom left) → **Security** → **Long-lived access tokens** → **Create token**. Copy it: HA shows it once.
2. **Use an administrator.** The token belongs to the user that creates it. It must be an **administrator**:
   - the price tracker creates and deletes [Scrape](https://www.home-assistant.io/integrations/scrape/) integrations, which needs admin rights;
   - `/scenes` reads script definitions to hide scripts that need input. With a non-admin token it cannot read them, so it lists only scenes and leaves scripts out (a warning is logged): name the scripts you want in `HA_SCENES` to show them.

   Prefer a dedicated administrator user for the bot, so the token is easy to revoke.
3. **Pick `HA_URL`.** It is the address of HA *as seen from the HomeGram container*:

   | Where Home Assistant runs | `HA_URL` |
   | --- | --- |
   | Same host, e.g. a container with `network_mode: host` | `http://host.docker.internal:8123` (mapped by `extra_hosts` in `docker-compose.yml`) |
   | Same compose project / Docker network | `http://<service-name>:8123` |
   | Another machine on the LAN | `http://<ip>:8123` |
   | Behind a reverse proxy | `https://ha.example.com` |

   The bot uses the REST API (`/api/…`) **and** the WebSocket API (`/api/websocket`, `ws://` or `wss://` derived from `HA_URL`). A reverse proxy must forward WebSocket connections. Give the base URL, without `/api`.
4. **Fill in `.env`:**

   ```ini
   HA_URL=http://host.docker.internal:8123
   HA_TOKEN=eyJ...
   ```

   then `docker compose up -d` and send `/ping` to the bot: it answers *🏡 Home Assistant: ok* when it can reach HA.

The settings of each feature below go in the same `.env` (see [`.env.example`](../.env.example)). Entity ids are in HA under **Settings → Devices & services → Entities** (or **Developer tools → States**).

## 2. What each feature needs

| Feature | In Home Assistant | Settings |
| --- | --- | --- |
| Shopping list with HA backend | a to-do entity | `SHOPPING_BACKEND=homeassistant`, `HA_SHOPPING_ENTITY` |
| Price tracker (`/tracker…`) | nothing to install (Scrape is built in), admin token | none: on with `HA_URL` + `HA_TOKEN` |
| Scenes (`/scenes`) | scenes and/or scripts | none (optional `HA_SCENES`) |
| Waste collection (`/waste`) | the `waste_collection_schedule` custom integration | none (optional `HA_WASTE_SENSORS`) |
| Robot vacuum notifications | a `vacuum.*` entity | `HA_VACUUM` |
| Energy (`/energy`) | energy sensors (and optionally a solar forecast) | `ENERGY_*` |
| Empty house | `person` entities with a tracker, optionally a script, devices | `HA_HOME_SCENE` and/or `HA_HOME_DEVICES` and/or `HA_VACUUM` |

Features that need a setting stay off (no commands in the menu) until it is set.

## 3. Feature by feature

### Shopping list

Works without HA (`SHOPPING_BACKEND=sqlite`: one list per Telegram chat). With `SHOPPING_BACKEND=homeassistant` the list is a HA to-do entity, shared by every chat and by the HA app. Add the built-in **Shopping list** integration (**Settings → Devices & services → Add integration**) to get `todo.shopping_list`, or use any other to-do entity and set `HA_SHOPPING_ENTITY`.

### Price tracker

- Needs a **recent Home Assistant**: the bot adds each product page as a Scrape integration and its sensors as configuration *sub-entries*, a mechanism that arrived in HA 2025.7 as a general feature (use 2025.7 or later; if adding a product fails with a Home Assistant error, update HA first).
- Supported shops: wisp.store and Amazon (`.it`, `.de`, `.fr`, `.es`; share links like `amzn.eu/d/…` work).
- Each link is a Scrape entry named after its URL, with the sensors `<product> · <shop> · price` and `<product> · <shop> · availability`. HA is the only source of truth: remove entries from `/tracker`, or delete the integration in HA.
- Pages are refreshed at 00:00, 08:00 and 16:00; the bot turns off HA's own polling of those entries.
- Notifications go to the topics attached with `/bind tracker`.

### Scenes

`/scenes` shows every `scene.*` and every script that has no input fields, or the entities in `HA_SCENES` (listed as they are, without checking their fields; this is also how to show scripts with a non-admin token). Pressing a button calls `scene.turn_on` / `script.turn_on`.

### Waste collection

Install [Waste Collection Schedule](https://github.com/mampfes/hacs_waste_collection_schedule) through [HACS](https://hacs.xyz/) and add the source for your municipality. The bot reads the sensors of that integration (all of them, or those in `HA_WASTE_SENSORS`) through their attributes: with the sensor's default `upcoming` details format each attribute is an upcoming pickup, named by its date (`2026-11-12`) and holding its waste type.

**Create one sensor per waste type**, using the sensor option `types` (for example a sensor named *Plastic* with `types: [Vpl]` and another named *Organic* with `types: [Umido]`). When a single sensor lists several types, the integration joins the types of the same day in one value (`Vpl, Umido`), and the bot would show them as one unknown type. Leave the sensor's `date_template` and `details_format` at their defaults, because they change the attributes the bot reads.

Types are shown with an emoji and an English label when the name is a known one (`Carta`/`Paper`, `Secco`, `Umido`, `Vegetale`, `Vpl`/`Plastica`/`Plastic`, `Vetro`/`Glass`); any other name is shown as it is. The reminder arrives at `WASTE_REMINDER_TIME` the evening before, in the topics attached with `/bind waste`.

### Robot vacuum

Set `HA_VACUUM=vacuum.<name>` (the standard `docked` / `cleaning` / `error` states are used). The bot looks for the other sensors on the robot's **device**, unless you set them:

| Setting | Found automatically as |
| --- | --- |
| `HA_VACUUM_BATTERY` | the sensor with device class *battery* |
| `HA_VACUUM_ERROR` | the sensor whose id ends in `_error` or `_errore`; its `description` attribute is shown in the error message |
| `HA_VACUUM_PARTS` | every sensor of the device with unit `%` (brushes, filter, mop…) |

Notifications arrive in the topics attached with `/bind vacuum`.

### Energy

Set the sensors you have; missing ones are left out. Power sensors may be in W or kW, energy sensors in Wh or kWh.

| Setting | What it is |
| --- | --- |
| `ENERGY_SOLAR_POWER`, `ENERGY_LOAD_POWER` | production and house consumption now |
| `ENERGY_GRID_POWER` | **positive = import, negative = export**. If your inverter uses the opposite sign, create a template sensor that flips it |
| `ENERGY_BATTERY_POWER`, `ENERGY_BATTERY_SOC` | **positive = charging**; charge in % |
| `ENERGY_SOLAR_TODAY`, `ENERGY_LOAD_TODAY`, `ENERGY_IMPORT_TODAY`, `ENERGY_EXPORT_TODAY` | today's totals (kWh) |
| `ENERGY_FORECAST_TODAY`, `ENERGY_FORECAST_TOMORROW`, `ENERGY_PEAK_TOMORROW` | solar forecast (kWh) and the timestamp of tomorrow's peak, e.g. from the **Forecast.Solar** integration |

`ENERGY_SURPLUS_KW` and `ENERGY_REPORT_TIME` tune the surplus alert and the daily report. Notifications arrive in the topics attached with `/bind energy`.

### Empty house

The bot asks questions when **nobody has been home** for `HOME_EMPTY_MINUTES`. "Home" is the state of the zone `HA_HOME_ZONE` (default `zone.home`): the number of `person` entities at home. So:

- create a `person` for each member of the household and give them a device tracker (typically the phone with the HA Companion app); without one, the zone count never changes, so the bot never sees the house become empty. An unreadable zone (unavailable or missing) counts as "someone is home", so the bot never acts by mistake;
- optionally set `HA_HOME_SCENE` to the script or scene you run when going out, **or** `HA_HOME_DEVICES` to the devices to check and switch off (`climate`, `media_player`, `light`, `switch`, `cover`). `cover`s count as left on only when open after sunset, using `sun.sun`;
- with `HA_VACUUM` set the bot can also ask whether to start the robot (`HOME_VACUUM_HOURS`).

Questions arrive in the topics attached with `/bind home`.

## 4. What the bot does in your Home Assistant

Nothing is installed in HA. The bot:

- **reads** states, the history of the robot, template results (to find entities) and script definitions;
- **subscribes** over WebSocket to triggers (state changes, numeric states, time of day) and receives them when they fire. Triggers that fire while the bot is offline are lost. If you already have HA automations that send the same notifications, turn them off to avoid duplicates;
- **calls services**: `todo.*`, `scene.turn_on`, `script.turn_on`, `climate.set_hvac_mode`, `media_player.turn_off`, `cover.close_cover`, `homeassistant.turn_off`, `vacuum.start`, `homeassistant.update_entity` (tracker refresh) — always after a button press or a command, except the scheduled tracker refresh;
- **creates and deletes Scrape config entries**, one per tracked product link, and turns off their polling.

## 5. Troubleshooting

| Symptom | Check |
| --- | --- |
| `/ping` says Home Assistant is unreachable | `HA_URL` as seen from inside the container (`docker compose exec homegram python -c "import httpx; print(httpx.get('http://…:8123/api/').status_code)"` should print 401); firewall; the HA `http:` / proxy settings |
| Commands of a HA feature are missing from the menu | The feature is off: `HA_URL` + `HA_TOKEN` are set? the feature's setting is filled (see the table above)? Restart the bot after editing `.env` |
| Tracker: *Home Assistant refused the request* | The token does not belong to an administrator |
| Tracker: price stays empty | The shop may block the request, or the link is not a product page |
| No notifications | Attach the feature to a topic with `/bind <feature>`: an unattached feature sends nothing. Check `/bindings` |
| Notifications stopped after a restart of HA | The bot reconnects by itself with a backoff; look at the logs for the reconnection |
| `/waste` shows no pickups, or a type like *Vpl, Umido* | One sensor per waste type, default `details_format` and no `date_template` (see [Waste collection](#waste-collection)); `HA_WASTE_SENSORS` names the right sensors |
| `/energy` shows *No sensors available* | The sensors are unavailable, or the `ENERGY_*` entity ids are wrong |
