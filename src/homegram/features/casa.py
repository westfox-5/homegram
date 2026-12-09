"""Empty house: what was left on, posted to the topics bound with ``/bind casa``.

When the home zone (HA_HOME_ZONE, ``zone.home``: the number of people at home) has been at 0
for HOME_EMPTY_MINUTES, the bot checks HA_HOME_DEVICES and lists the ones still on, with a
button to turn off each one and one to turn off everything. Nothing is sent when everything
is already off, or during HOME_QUIET_HOURS (phones that drop the Wi-Fi at night look away).

Covers count only when open after sunset (``sun.sun`` below the horizon); the button closes
them.

With HA_HOME_SCENE set (e.g. ``script.esco``), the left-on list is replaced by a question:
"you left without the scene, shall I run it?", skipped when the scene already ran in the last
hour (people run it as they leave). A tap runs it only if the house is still empty.

With HA_VACUUM set, the same trigger also asks, in a message of its own, whether to start the
robot: only during HOME_VACUUM_HOURS, when it is at the dock and has not cleaned yet today
(HA history from midnight), and at most once a day. The first answer closes the question in
every topic.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import Application, CallbackQueryHandler, ContextTypes

from homegram import notify, strings
from homegram.config import Settings
from homegram.context import CTX_KEY, AppContext, get_ctx
from homegram.db.repositories import GLOBAL_CHAT
from homegram.features.base import Feature
from homegram.integrations.homeassistant import HomeAssistantClient, HomeAssistantError

log = logging.getLogger(__name__)

FEATURE_NAME = "casa"
CALLBACK_PREFIX = "casa"
LABEL_LENGTH = 24
UNKNOWN = ("unavailable", "unknown", "")
MEDIA_OFF = ("off", "standby", "idle")
VACUUM_PREFIX = "casav"  # not "casa:": the device buttons own that one
VACUUM_KEY = "casa.vacuum"
VACUUM_READY = ("docked", "idle")
SCENE_PREFIX = "casas"
SCENE_KEY = "casa.scene"
SCENE_RECENT = timedelta(hours=1)  # the scene run this recently counts as "done on the way out"


@dataclass(frozen=True)
class Device:
    entity_id: str
    name: str

    @property
    def domain(self) -> str:
        return self.entity_id.split(".", 1)[0]

    @property
    def label(self) -> str:
        name = self.name if len(self.name) <= LABEL_LENGTH else self.name[: LABEL_LENGTH - 1] + "…"
        return f"⏻ {name}"


def is_on(entity_id: str, state: dict[str, Any] | None, *, dark: bool) -> bool:
    """Whether the device counts as left on (covers: open, and only after sunset)."""
    value = str((state or {}).get("state", "")).lower()
    if value in UNKNOWN:
        return False
    domain = entity_id.split(".", 1)[0]
    if domain == "climate":
        return value != "off"
    if domain == "media_player":
        return value not in MEDIA_OFF
    if domain == "cover":
        return dark and value in ("open", "opening")
    return value == "on"


def left_on(
    states: dict[str, dict[str, Any]], entity_ids: tuple[str, ...] | list[str]
) -> list[Device]:
    dark = str((states.get("sun.sun") or {}).get("state", "")) == "below_horizon"
    devices = []
    for entity_id in entity_ids:
        state = states.get(entity_id)
        if is_on(entity_id, state, dark=dark):
            name = ((state or {}).get("attributes") or {}).get("friendly_name") or entity_id
            devices.append(Device(entity_id, str(name)))
    return devices


def off_call(entity_id: str) -> tuple[str, str, dict[str, Any]]:
    """(domain, service, data) that turns the device off."""
    domain = entity_id.split(".", 1)[0]
    if domain == "climate":
        return "climate", "set_hvac_mode", {"entity_id": entity_id, "hvac_mode": "off"}
    if domain == "media_player":
        return "media_player", "turn_off", {"entity_id": entity_id}
    if domain == "cover":
        return "cover", "close_cover", {"entity_id": entity_id}
    return "homeassistant", "turn_off", {"entity_id": entity_id}


def render(devices: list[Device], last: str = "") -> tuple[str, InlineKeyboardMarkup | None]:
    footer = f"\n\n{last}" if last else ""
    if not devices:
        return strings.HOME_ALL_OFF + footer, None
    lines = "\n".join(f"• {html.escape(d.name)}" for d in devices)
    buttons = [
        InlineKeyboardButton(d.label, callback_data=f"{CALLBACK_PREFIX}:off:{d.entity_id}")
        for d in devices
        if len(f"{CALLBACK_PREFIX}:off:{d.entity_id}".encode()) <= 64
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    rows.append(
        [InlineKeyboardButton(strings.HOME_BTN_ALL, callback_data=f"{CALLBACK_PREFIX}:all")]
    )
    return strings.HOME_LEFT_ON.format(devices=lines) + footer, InlineKeyboardMarkup(rows)


def parse_hours(value: str) -> tuple[time, time] | None:
    """'23:00-07:00' -> (23:00, 07:00); empty -> None."""
    if not value.strip():
        return None
    start, end = (part.strip() for part in value.split("-", 1))
    return time.fromisoformat(start), time.fromisoformat(end)


def in_hours(now: time, hours: tuple[time, time] | None) -> bool:
    if hours is None:
        return False
    start, end = hours
    if start <= end:
        return start <= now < end
    return now >= start or now < end  # across midnight


async def check(ha: HomeAssistantClient, settings: Settings) -> list[Device]:
    return left_on(await ha.states(), settings.ha_home_devices)


async def on_empty(app: Application, trigger: dict[str, Any]) -> None:
    ctx: AppContext = app.bot_data[CTX_KEY]
    assert ctx.ha is not None
    now = await ctx.ha.now()  # HA's time zone, not the container's
    # Independent: an error in one does not stop the other.
    for part in (_ask_scene if ctx.settings.ha_home_scene else _notify_left_on, _ask_vacuum):
        try:
            await part(app, ctx, now)
        except Exception:
            log.exception("Empty house: %s failed", part.__name__)


async def _notify_left_on(app: Application, ctx: AppContext, now: datetime) -> None:
    if not ctx.settings.ha_home_devices:
        return
    if in_hours(now.time(), parse_hours(ctx.settings.home_quiet_hours)):
        log.info("House empty during the quiet hours: no notification")
        return
    assert ctx.ha is not None
    devices = await check(ctx.ha, ctx.settings)
    if not devices:
        return
    text, markup = render(devices)
    await notify.to_feature(app.bot, ctx, FEATURE_NAME, text, markup)


# --- scene on the way out ---------------------------------------------------------------


def scene_markup(token: int, name: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    strings.HOME_SCENE_BTN_RUN.format(scene=name),
                    callback_data=f"{SCENE_PREFIX}:run:{token}",
                ),
                InlineKeyboardButton(
                    strings.HOME_SCENE_BTN_SKIP, callback_data=f"{SCENE_PREFIX}:skip:{token}"
                ),
            ]
        ]
    )


def scene_ran_recently(state: dict[str, Any], now: datetime) -> bool:
    if str(state.get("state", "")) == "on":  # a script that is running right now
        return True
    # Scripts keep the time in `last_triggered`; a scene's state is when it was last activated.
    last = (state.get("attributes") or {}).get("last_triggered") or state.get("state")
    try:
        return now - datetime.fromisoformat(str(last)) < SCENE_RECENT
    except ValueError:  # never run
        return False


def people_home(states: dict[str, dict[str, Any]], zone: str) -> bool:
    """Whether someone is home. Fails closed: a missing or unreadable zone counts as someone."""
    try:
        return int(float(str((states.get(zone) or {})["state"]))) > 0
    except (KeyError, ValueError):
        return True


async def _ask_scene(app: Application, ctx: AppContext, now: datetime) -> None:
    scene = ctx.settings.ha_home_scene
    assert ctx.ha is not None and scene
    if in_hours(now.time(), parse_hours(ctx.settings.home_quiet_hours)):
        log.info("House empty during the quiet hours: no notification")
        return
    state = (await ctx.ha.states()).get(scene)
    if state is None:
        log.warning("HA_HOME_SCENE %s not found in Home Assistant", scene)
        return
    if scene_ran_recently(state, now):
        log.info("House empty, %s already ran: not asking", scene)
        return
    name = str((state.get("attributes") or {}).get("friendly_name") or scene)
    token = int(now.timestamp())
    sent = await notify.to_feature(
        app.bot,
        ctx,
        FEATURE_NAME,
        strings.HOME_SCENE_ASK.format(scene=html.escape(name)),
        scene_markup(token, name),
    )
    if sent:
        messages = [[m.chat_id, m.message_id] for m in sent]
        await ctx.chat_settings.set(
            GLOBAL_CHAT,
            SCENE_KEY,
            json.dumps({"id": token, "name": name, "messages": messages, "done": ""}),
        )


_scene_lock = asyncio.Lock()  # two quick taps must not run the scene twice


async def on_scene_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    ctx = get_ctx(context)
    assert ctx.ha is not None
    scene = ctx.settings.ha_home_scene
    _, action, token = [*(query.data or "").split(":", 2), "", ""][:3]
    who = html.escape(query.from_user.first_name if query.from_user else "")
    answered = False
    async with _scene_lock:
        raw = await ctx.chat_settings.get(GLOBAL_CHAT, SCENE_KEY)
        question = json.loads(raw) if raw else {}
        # Only the latest question is live: buttons of an earlier departure are stale.
        if str(question.get("id")) != token or action not in ("run", "skip") or not scene:
            await query.answer(strings.HOME_SCENE_OLD, show_alert=True)
            await query.edit_message_reply_markup(None)
            return
        if not question.get("done"):
            if action == "skip":
                done = strings.HOME_SCENE_SKIPPED.format(who=who)
            else:
                try:
                    if people_home(await ctx.ha.states(), ctx.settings.ha_home_zone):
                        done = strings.HOME_SCENE_BACK
                        await query.answer(strings.HOME_SCENE_BACK_ALERT, show_alert=True)
                        answered = True
                    else:
                        domain = scene.split(".", 1)[0]
                        # script.turn_on returns right away, without waiting for the script.
                        await ctx.ha.call_service(domain, "turn_on", {"entity_id": scene})
                        when = (await ctx.ha.now()).strftime("%H:%M")
                        done = strings.HOME_SCENE_STARTED.format(who=who, time=when)
                except HomeAssistantError as exc:
                    log.warning("Could not run %s: %s", scene, exc)
                    await query.answer(strings.HOME_SCENE_FAILED, show_alert=True)
                    return
            question["done"] = done
            await ctx.chat_settings.set(GLOBAL_CHAT, SCENE_KEY, json.dumps(question))
    if not answered:
        await query.answer()
    text = strings.HOME_SCENE_ASK.format(scene=html.escape(str(question.get("name") or scene)))
    text = f"{text}\n\n{question['done']}"
    for chat_id, message_id in question.get("messages") or []:
        try:
            await context.bot.edit_message_text(
                text, chat_id=chat_id, message_id=message_id, parse_mode=ParseMode.HTML
            )
        except TelegramError as exc:
            log.debug("Could not update the scene question %s/%s: %s", chat_id, message_id, exc)


# --- robot vacuum -------------------------------------------------------------------------


def vacuum_markup(day: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    strings.HOME_VACUUM_BTN_START, callback_data=f"{VACUUM_PREFIX}:start:{day}"
                ),
                InlineKeyboardButton(
                    strings.HOME_VACUUM_BTN_SKIP, callback_data=f"{VACUUM_PREFIX}:skip:{day}"
                ),
            ]
        ]
    )


async def _get_question(ctx: AppContext) -> dict[str, Any]:
    raw = await ctx.chat_settings.get(GLOBAL_CHAT, VACUUM_KEY)
    return json.loads(raw) if raw else {}


async def _set_question(ctx: AppContext, question: dict[str, Any]) -> None:
    await ctx.chat_settings.set(GLOBAL_CHAT, VACUUM_KEY, json.dumps(question))


async def cleaned_since(ha: HomeAssistantClient, vacuum: str, start: datetime) -> bool:
    return "cleaning" in await ha.history(vacuum, start)


async def _ask_vacuum(app: Application, ctx: AppContext, now: datetime) -> None:
    settings, ha = ctx.settings, ctx.ha
    assert ha is not None
    hours = parse_hours(settings.home_vacuum_hours)
    if not settings.ha_vacuum or hours is None or not in_hours(now.time(), hours):
        return
    day = now.date().isoformat()
    if (await _get_question(ctx)).get("day") == day:
        return  # already asked today
    state = str(((await ha.states()).get(settings.ha_vacuum) or {}).get("state", ""))
    if state not in VACUUM_READY:
        log.info("House empty, robot %s: not asking to start it", state or "missing")
        return
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if await cleaned_since(ha, settings.ha_vacuum, midnight):
        log.info("House empty, the robot already cleaned today: not asking")
        return
    sent = await notify.to_feature(
        app.bot, ctx, FEATURE_NAME, strings.HOME_VACUUM_ASK, vacuum_markup(day)
    )
    if sent:
        messages = [[m.chat_id, m.message_id] for m in sent]
        await _set_question(ctx, {"day": day, "messages": messages, "done": ""})


_vacuum_lock = asyncio.Lock()  # two quick taps must not start the robot twice


async def on_vacuum_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    ctx = get_ctx(context)
    assert ctx.ha is not None
    _, action, day = [*(query.data or "").split(":", 2), "", ""][:3]
    who = html.escape(query.from_user.first_name if query.from_user else "")
    async with _vacuum_lock:
        question = await _get_question(ctx)
        if question.get("day") != day or action not in ("start", "skip"):
            await query.answer(strings.HOME_VACUUM_OLD, show_alert=True)
            await query.edit_message_reply_markup(None)
            return
        if not question.get("done"):
            if action == "skip":
                done = strings.HOME_VACUUM_SKIPPED.format(who=who)
            else:
                vacuum = ctx.settings.ha_vacuum
                try:
                    state = str(((await ctx.ha.states()).get(vacuum) or {}).get("state", ""))
                    if state in VACUUM_READY:
                        await ctx.ha.call_service("vacuum", "start", {"entity_id": vacuum})
                        when = (await ctx.ha.now()).strftime("%H:%M")
                        done = strings.HOME_VACUUM_STARTED.format(who=who, time=when)
                    elif state in ("cleaning", "returning"):
                        done = strings.HOME_VACUUM_BUSY
                    else:  # error, paused, unavailable: leave the buttons
                        raise HomeAssistantError(f"robot {state or 'missing'}")
                except HomeAssistantError as exc:
                    log.warning("Could not start the robot: %s", exc)
                    await query.answer(strings.HOME_VACUUM_FAILED, show_alert=True)
                    return
            question["done"] = done
            await _set_question(ctx, question)
    await query.answer()
    # Close the question in every topic.
    text = f"{strings.HOME_VACUUM_ASK}\n\n{question['done']}"
    for chat_id, message_id in question.get("messages") or []:
        try:
            await context.bot.edit_message_text(
                text, chat_id=chat_id, message_id=message_id, parse_mode=ParseMode.HTML
            )
        except TelegramError as exc:  # BadRequest included ("not modified")
            log.debug("Could not update the robot question %s/%s: %s", chat_id, message_id, exc)


# --- device buttons ---------------------------------------------------------------------


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query.message is None or not query.data:
        await query.answer()
        return
    ctx = get_ctx(context)
    assert ctx.ha is not None
    _, action, entity_id = [*query.data.split(":", 2), "", ""][:3]
    try:
        devices = await check(ctx.ha, ctx.settings)
        if action == "all":
            targets = devices
        elif action == "off" and entity_id in ctx.settings.ha_home_devices:
            targets = [d for d in devices if d.entity_id == entity_id]
        else:
            targets = []
        for device in targets:
            domain, service, data = off_call(device.entity_id)
            await ctx.ha.call_service(domain, service, data)
    except HomeAssistantError as exc:
        log.warning("Could not turn off %s: %s", entity_id or "everything", exc)
        await query.answer(strings.HOME_FAILED, show_alert=True)
        return
    await query.answer()
    who = query.from_user.first_name if query.from_user else ""
    try:
        when = (await ctx.ha.now()).strftime("%H:%M")
        # Ask again: HA has already changed the states it could change.
        remaining = await check(ctx.ha, ctx.settings)
    except HomeAssistantError:
        when, remaining = "", [d for d in devices if d not in targets]
    remaining = [d for d in remaining if d not in targets]  # slow devices (TV, AC)
    what = (
        strings.HOME_WHAT_ALL
        if action == "all"
        else ", ".join(html.escape(d.name) for d in targets) or strings.HOME_WHAT_NOTHING
    )
    last = strings.HOME_LAST.format(what=what, who=html.escape(who), time=when)
    text, markup = render(remaining, last)
    try:
        await query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise


async def start(app: Application) -> None:
    ctx: AppContext = app.bot_data[CTX_KEY]
    if ctx.events is None:
        return
    settings = ctx.settings
    minutes = max(settings.home_empty_minutes, 1)
    trigger = {
        "trigger": "numeric_state",
        "entity_id": settings.ha_home_zone,
        "below": 1,
        "for": f"{minutes // 60:02d}:{minutes % 60:02d}:00",
    }

    async def empty(trigger: dict[str, Any]) -> None:
        await on_empty(app, trigger)

    await ctx.events.subscribe("casa.empty", trigger, empty)


def register(app: Application) -> None:
    app.add_handler(CallbackQueryHandler(on_callback, pattern=rf"^{CALLBACK_PREFIX}:"))
    app.add_handler(CallbackQueryHandler(on_vacuum_callback, pattern=rf"^{VACUUM_PREFIX}:"))
    app.add_handler(CallbackQueryHandler(on_scene_callback, pattern=rf"^{SCENE_PREFIX}:"))


def _configured(settings: Settings) -> bool:
    return bool(
        settings.ha_home_devices
        or settings.ha_home_scene
        or (settings.ha_vacuum and settings.home_vacuum_hours)
    )


FEATURE = Feature(
    name=FEATURE_NAME,
    description="Casa vuota: cosa è rimasto acceso, avvio del robot",
    register=register,
    bindable=True,
    topic_hint=strings.HOME_TOPIC_HINT,
    requires_homeassistant=True,
    available=_configured,
    start=start,
)
