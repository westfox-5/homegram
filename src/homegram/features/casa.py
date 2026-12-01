"""Empty house: what was left on, posted to the topics bound with ``/bind casa``.

When the home zone (HA_HOME_ZONE, ``zone.home``: the number of people at home) has been at 0
for HOME_EMPTY_MINUTES, the bot checks HA_HOME_DEVICES and lists the ones still on, with a
button to turn off each one and one to turn off everything. Nothing is sent when everything
is already off, or during HOME_QUIET_HOURS (phones that drop the Wi-Fi at night look away).

Covers count only when open after sunset (``sun.sun`` below the horizon); the button closes
them.
"""

from __future__ import annotations

import html
import logging
from dataclasses import dataclass
from datetime import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import Application, CallbackQueryHandler, ContextTypes

from homegram import notify, strings
from homegram.config import Settings
from homegram.context import CTX_KEY, AppContext, get_ctx
from homegram.features.base import Feature
from homegram.integrations.homeassistant import HomeAssistantClient, HomeAssistantError

log = logging.getLogger(__name__)

FEATURE_NAME = "casa"
CALLBACK_PREFIX = "casa"
LABEL_LENGTH = 24
UNKNOWN = ("unavailable", "unknown", "")
MEDIA_OFF = ("off", "standby", "idle")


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
    if in_hours(now.time(), parse_hours(ctx.settings.home_quiet_hours)):
        log.info("House empty during the quiet hours: no notification")
        return
    devices = await check(ctx.ha, ctx.settings)
    if not devices:
        return
    text, markup = render(devices)
    await notify.to_feature(app.bot, ctx, FEATURE_NAME, text, markup)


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


def _configured(settings: Settings) -> bool:
    return bool(settings.ha_home_devices)


FEATURE = Feature(
    name=FEATURE_NAME,
    description="Casa vuota: cosa è rimasto acceso",
    register=register,
    bindable=True,
    topic_hint=strings.HOME_TOPIC_HINT,
    requires_homeassistant=True,
    available=_configured,
    start=start,
)
