import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from homegram.db import ChatSettingsRepo, Database, TopicBindingRepo
from homegram.features import bidoni, casa, energia, pulizie, scene
from homegram.integrations.ha_events import HomeAssistantEvents, time_trigger, websocket_url
from homegram.integrations.homeassistant import HomeAssistantError

# --- WebSocket client ------------------------------------------------------------------


class FakeSocket:
    """Plays the Home Assistant side of the WebSocket protocol."""

    def __init__(self) -> None:
        self.inbox: asyncio.Queue[str] = asyncio.Queue()
        self.sent: list[dict[str, Any]] = []
        self.closed = False
        self.inbox.put_nowait(json.dumps({"type": "auth_required"}))

    async def send(self, message: str) -> None:
        data = json.loads(message)
        self.sent.append(data)
        if data["type"] == "auth":
            ok = data["access_token"] == "token"
            await self.inbox.put(json.dumps({"type": "auth_ok" if ok else "auth_invalid"}))
        elif data["type"] == "subscribe_trigger":
            await self.inbox.put(json.dumps({"id": data["id"], "type": "result", "success": True}))
        elif data["type"] == "config_entries/update":
            ok = data["entry_id"] == "e1"
            reply = {"id": data["id"], "type": "result", "success": ok}
            reply |= (
                {"result": {"require_restart": False}} if ok else {"error": {"message": "nope"}}
            )
            await self.inbox.put(json.dumps(reply))

    async def recv(self) -> str:
        return await self.inbox.get()

    async def close(self) -> None:
        self.closed = True

    def fire(self, message_id: int, trigger: dict[str, Any]) -> None:
        event = {"id": message_id, "type": "event", "event": {"variables": {"trigger": trigger}}}
        self.inbox.put_nowait(json.dumps(event))


def test_urls_and_time_trigger() -> None:
    assert websocket_url("https://ha.example/") == "wss://ha.example/api/websocket"
    assert websocket_url("http://10.0.0.2:8123") == "ws://10.0.0.2:8123/api/websocket"
    assert time_trigger("19:30") == {"trigger": "time", "at": "19:30:00"}


async def test_events_subscribe_dispatch_and_replace() -> None:
    socket = FakeSocket()

    async def connector(url: str) -> FakeSocket:
        assert url == "ws://ha.test/api/websocket"
        return socket

    events = HomeAssistantEvents("http://ha.test", "token", connector=connector)
    received: list[dict[str, Any]] = []
    hooks: list[int] = []

    async def callback(trigger: dict[str, Any]) -> None:
        received.append(trigger)

    async def hook() -> None:
        hooks.append(1)
        await events.subscribe("late", {"trigger": "time", "at": "21:00:00"}, callback)

    events.on_connect(hook)
    await events.subscribe("state", {"trigger": "state", "entity_id": "sensor.a"}, callback)
    task = asyncio.create_task(events.run())
    await asyncio.wait_for(events.connected.wait(), 1)

    subscribes = [m for m in socket.sent if m["type"] == "subscribe_trigger"]
    assert hooks == [1] and len(subscribes) == 2  # each trigger sent once
    state_id = next(m["id"] for m in subscribes if m["trigger"]["trigger"] == "state")
    socket.fire(state_id, {"entity_id": "sensor.a"})
    await asyncio.sleep(0.05)
    assert received == [{"entity_id": "sensor.a"}]

    await events.subscribe("state", [], callback)  # removing unsubscribes on the server
    assert socket.sent[-1] == {
        "id": socket.sent[-1]["id"],
        "type": "unsubscribe_events",
        "subscription": state_id,
    }
    socket.fire(state_id, {"entity_id": "sensor.a"})
    await asyncio.sleep(0.05)
    assert len(received) == 1

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_events_command_uses_its_own_connection() -> None:
    sockets: list[FakeSocket] = []

    async def connector(url: str) -> FakeSocket:
        sockets.append(FakeSocket())
        return sockets[-1]

    events = HomeAssistantEvents("http://ha.test", "token", connector=connector)
    update = {"type": "config_entries/update", "entry_id": "e1", "pref_disable_polling": True}
    assert await events.command(update) == {"require_restart": False}
    assert sockets[0].closed and sockets[0].sent[-1] == {"id": 1, **update}

    with pytest.raises(HomeAssistantError, match="nope"):
        await events.command({**update, "entry_id": "missing"})
    assert len(sockets) == 2 and sockets[1].closed


# --- energy ------------------------------------------------------------------------------

NOW = datetime(2026, 11, 11, 18, 0, tzinfo=timezone(timedelta(hours=1)))


def st(value: str, unit: str = "") -> dict[str, Any]:
    return {"state": value, "attributes": {"unit_of_measurement": unit} if unit else {}}


def test_energy_render() -> None:
    sensors = {
        "solar_power": "s.solar",
        "grid_power": "s.grid",
        "battery_power": "s.batt",
        "battery_soc": "s.soc",
        "load_today": "s.load",
        "import_today": "s.imp",
        "forecast_tomorrow": "s.fc",
        "peak_tomorrow": "s.peak",
    }
    states = {
        "s.solar": st("1530", "W"),
        "s.grid": st("-1.2", "kW"),
        "s.batt": st("-0.5", "kW"),
        "s.soc": st("80.4", "%"),
        "s.load": st("10", "kWh"),
        "s.imp": st("2.5", "kWh"),
        "s.fc": st("9.5", "kWh"),
        "s.peak": st("2026-11-12T11:00:00+00:00"),
    }
    e = energia.read(sensors, states, NOW)
    text = energia.render_now(e)
    assert "☀️ Fotovoltaico: 1,53 kW" in text
    assert "🔋 Batteria: 80% · in uso 0,50 kW" in text
    assert "🔌 Rete: immissione 1,20 kW" in text
    assert "🏠 Consumati 10,0 kWh · autosufficienza 75%" in text
    assert "🔌 Prelevati 2,5 kWh" in text
    assert "previsti 9,5 kWh, picco alle 12:00." in text  # HA's time zone
    assert "lavatrice" in text  # good day tomorrow
    assert energia.render_report(energia.Energy()) is None


# --- waste -------------------------------------------------------------------------------


WASTE_STATES = {
    "sensor.vpl": {"attributes": {"2026-11-12": "Vpl", "2026-11-19": "Vpl", "friendly_name": "x"}},
    "sensor.umido": {"attributes": {"2026-11-12": "Umido"}},
    "sensor.carta": {"attributes": {"2026-12-30": "Carta"}},
}


def test_waste_schedule_and_texts() -> None:
    schedule = bidoni.pickups(WASTE_STATES, ["sensor.vpl", "sensor.umido", "sensor.carta"])
    today = date(2026, 11, 11)
    tomorrow = schedule[date(2026, 11, 12)]
    assert [w.label for w in tomorrow] == ["🔵 Plastica", "🟤 Umido"]
    text = bidoni.render_upcoming(today, schedule)
    assert "<b>Gio 12/11 (domani)</b>: 🔵 Plastica, 🟤 Umido" in text
    assert "30/12" not in text  # beyond 14 days
    assert bidoni.reminder_text(tomorrow) == (
        "🗑 <b>Domani: 🔵 PLASTICA + 🟤 UMIDO</b>\nStasera metti fuori la plastica e l'umido."
    )


@pytest.fixture
async def app_ctx(db: Database) -> SimpleNamespace:
    bindings = TopicBindingRepo(db)
    await bindings.bind(-100, 5, "bidoni", None)
    ha = MagicMock()
    ha.now = AsyncMock(return_value=datetime(2026, 11, 11, 19, 30, tzinfo=UTC1))
    ha.states = AsyncMock(return_value=WASTE_STATES)
    ha.render_template = AsyncMock(return_value='["sensor.vpl", "sensor.umido"]')
    ctx = SimpleNamespace(
        ha=ha,
        bindings=bindings,
        chat_settings=ChatSettingsRepo(db),
        settings=SimpleNamespace(ha_waste_sensors=()),
    )
    bot = MagicMock()
    counter = iter(range(100, 200))

    async def send_message(chat_id: int, text: str, **kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(chat_id=chat_id, message_id=next(counter), text=text, kw=kwargs)

    bot.send_message = AsyncMock(side_effect=send_message)
    bot.edit_message_text = AsyncMock()
    return SimpleNamespace(ctx=ctx, app=SimpleNamespace(bot=bot, bot_data={"homegram": ctx}))


UTC1 = timezone(timedelta(hours=1))


async def test_waste_reminder_flow(app_ctx: SimpleNamespace) -> None:
    app, bot = app_ctx.app, app_ctx.app.bot
    await bidoni.send_reminder(app, again=False)
    assert bot.send_message.await_count == 1
    call = bot.send_message.call_args
    assert call.args[0] == -100 and call.kwargs["message_thread_id"] == 5
    assert "PLASTICA" in call.args[1]

    await bidoni.send_reminder(app, again=False)  # same evening: not twice
    await bidoni.send_reminder(app, again=True)  # nobody answered: repeated
    assert bot.send_message.await_count == 2
    assert bot.send_message.call_args.args[1].startswith("⏰")

    query = MagicMock()
    query.data = "bid:done:2026-11-12"
    query.from_user = SimpleNamespace(first_name="Ilenia")
    query.answer = AsyncMock()
    context = MagicMock()
    context.application.bot_data = {"homegram": app_ctx.ctx}
    context.bot = bot
    await bidoni.on_callback(SimpleNamespace(callback_query=query), context)
    edited = [c.kwargs["message_id"] for c in bot.edit_message_text.call_args_list]
    assert edited == [100, 101]  # both reminders updated
    assert bot.edit_message_text.call_args.args[0].endswith("✅ Fatto da Ilenia")

    await bidoni.send_reminder(app, again=True)  # done: no more reminders
    assert bot.send_message.await_count == 2


# --- vacuum & scenes ----------------------------------------------------------------------


def test_vacuum_part_name() -> None:
    assert pulizie.part_name("DEEBOT X11 Durata filtro", "DEEBOT X11") == "Durata filtro"
    assert pulizie.part_name("Filtro", "") == "Filtro"


async def test_vacuum_started_once_until_docked(app_ctx: SimpleNamespace) -> None:
    await app_ctx.ctx.bindings.bind(-100, 9, "pulizie", None)
    app_ctx.ctx.ha.states = AsyncMock(return_value={"sensor.batt": st("80", "%")})
    watcher = pulizie.Watcher(app_ctx.app, pulizie.Robot("vacuum.r", battery="sensor.batt"))
    await watcher.on_started({})
    await watcher.on_started({})  # back from washing the mop
    assert app_ctx.app.bot.send_message.await_count == 1
    assert "batteria 80%" in app_ctx.app.bot.send_message.call_args.args[1]
    await watcher.on_docked({})
    await watcher.on_started({})
    assert app_ctx.app.bot.send_message.await_count == 2


def test_scene_buttons() -> None:
    scenes = [
        scene.Scene("script.sera", "Sera", "mdi:weather-sunset-down"),
        scene.Scene("scene.x", "Una scena dal nome molto molto lungo"),
    ]
    _, markup = scene.render(scenes)
    assert markup is not None
    labels = [b.text for row in markup.inline_keyboard for b in row]
    assert labels == ["🌆 Sera", "▶️ Una scena dal nome molt…"]
    assert markup.inline_keyboard[0][0].callback_data == "scn:run:script.sera"
    assert scene.render([]) == (scene.strings.SCENE_EMPTY, None)


# --- empty house -------------------------------------------------------------------------

HOME_DEVICES = ("climate.ac", "media_player.tv", "switch.sale", "light.led", "cover.camera")


def home_states(**overrides: str) -> dict[str, Any]:
    values = {
        "climate.ac": "heat",
        "media_player.tv": "on",
        "switch.sale": "off",
        "light.led": "unavailable",
        "cover.camera": "open",
        "sun.sun": "above_horizon",
    } | overrides
    return {
        e: {"state": v, "attributes": {"friendly_name": e.split(".")[1].upper()}}
        for e, v in values.items()
    }


def test_home_left_on() -> None:
    devices = casa.left_on(home_states(), HOME_DEVICES)
    assert [d.entity_id for d in devices] == ["climate.ac", "media_player.tv"]
    dark = casa.left_on(home_states(**{"sun.sun": "below_horizon"}), HOME_DEVICES)
    assert [d.entity_id for d in dark][-1] == "cover.camera"  # open covers only after sunset
    standby = home_states(**{"media_player.tv": "standby", "climate.ac": "off"})
    assert casa.left_on(standby, HOME_DEVICES) == []
    assert casa.off_call("climate.ac") == (
        "climate",
        "set_hvac_mode",
        {"entity_id": "climate.ac", "hvac_mode": "off"},
    )
    assert casa.off_call("cover.camera")[:2] == ("cover", "close_cover")
    assert casa.off_call("switch.sale")[:2] == ("homeassistant", "turn_off")


def test_home_render_and_quiet_hours() -> None:
    text, markup = casa.render(casa.left_on(home_states(), HOME_DEVICES))
    assert "• AC" in text and "• TV" in text
    assert markup is not None
    data = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert data == ["casa:off:climate.ac", "casa:off:media_player.tv", "casa:all"]
    assert casa.render([]) == (casa.strings.HOME_ALL_OFF, None)

    hours = casa.parse_hours("23:00-07:00")
    assert casa.in_hours(datetime(2026, 1, 1, 3, 0).time(), hours)
    assert casa.in_hours(datetime(2026, 1, 1, 23, 30).time(), hours)
    assert not casa.in_hours(datetime(2026, 1, 1, 12, 0).time(), hours)
    assert not casa.in_hours(datetime(2026, 1, 1, 3, 0).time(), casa.parse_hours(""))


@pytest.fixture
async def home_ctx(app_ctx: SimpleNamespace) -> SimpleNamespace:
    ctx = app_ctx.ctx
    await ctx.bindings.bind(-100, 7, "casa", None)
    ctx.settings = SimpleNamespace(
        ha_home_devices=HOME_DEVICES,
        home_quiet_hours="23:00-07:00",
        ha_vacuum=None,
        home_vacuum_hours="08:00-20:00",
        ha_home_scene=None,
        ha_home_zone="zone.home",
    )
    ctx.ha.states = AsyncMock(return_value=home_states())
    ctx.ha.call_service = AsyncMock()
    return app_ctx


async def test_home_empty_notifies_only_when_needed(home_ctx: SimpleNamespace) -> None:
    app, ha = home_ctx.app, home_ctx.ctx.ha
    await casa.on_empty(app, {})  # 19:30, two devices on
    assert app.bot.send_message.await_count == 1
    call = app.bot.send_message.call_args
    assert call.args[0] == -100 and call.kwargs["message_thread_id"] == 7
    assert "AC" in call.args[1]

    ha.now = AsyncMock(return_value=datetime(2026, 11, 11, 3, 0, tzinfo=UTC1))
    await casa.on_empty(app, {})  # quiet hours
    ha.now = AsyncMock(return_value=datetime(2026, 11, 11, 12, 0, tzinfo=UTC1))
    ha.states = AsyncMock(
        return_value=home_states(**{"climate.ac": "off", "media_player.tv": "off"})
    )
    await casa.on_empty(app, {})  # everything off
    assert app.bot.send_message.await_count == 1


async def test_home_buttons_turn_off(home_ctx: SimpleNamespace) -> None:
    ctx = home_ctx.ctx

    def press(data: str) -> tuple[SimpleNamespace, Any]:
        query = MagicMock()
        query.data = data
        query.message = MagicMock()
        query.from_user = SimpleNamespace(first_name="Davide")
        query.answer = AsyncMock()
        query.edit_message_text = AsyncMock()
        context = MagicMock()
        context.application.bot_data = {"homegram": ctx}
        return SimpleNamespace(callback_query=query), context

    update, context = press("casa:off:media_player.tv")
    await casa.on_callback(update, context)
    ctx.ha.call_service.assert_awaited_once_with(
        "media_player", "turn_off", {"entity_id": "media_player.tv"}
    )
    text = update.callback_query.edit_message_text.call_args.args[0]
    assert "• AC" in text and "• TV" not in text  # the TV is gone even if HA is still slow
    assert text.endswith("<i>Spento TV · Davide alle 19:30</i>")

    update, context = press("casa:off:lock.porta")  # not configured: nothing happens
    await casa.on_callback(update, context)
    assert ctx.ha.call_service.await_count == 1

    ctx.ha.call_service.reset_mock()
    update, context = press("casa:all")
    await casa.on_callback(update, context)
    assert ctx.ha.call_service.await_count == 2
    kwargs = update.callback_query.edit_message_text.call_args.kwargs
    assert kwargs["reply_markup"] is None


@pytest.fixture
async def vacuum_ctx(home_ctx: SimpleNamespace) -> SimpleNamespace:
    ctx = home_ctx.ctx
    await ctx.bindings.bind(-100, 9, "casa", None)  # two topics
    ctx.settings.ha_vacuum = "vacuum.robot"
    ctx.ha.now = AsyncMock(return_value=datetime(2026, 11, 11, 12, 0, tzinfo=UTC1))
    off = {"climate.ac": "off", "media_player.tv": "off", "vacuum.robot": "docked"}
    ctx.ha.states = AsyncMock(return_value=home_states(**off))
    ctx.ha.history = AsyncMock(return_value=["unavailable", "docked"])
    return home_ctx


async def test_home_vacuum_question_once_a_day(vacuum_ctx: SimpleNamespace) -> None:
    app, ha = vacuum_ctx.app, vacuum_ctx.ctx.ha
    await casa.on_empty(app, {})  # everything off: only the robot question, in both topics
    assert app.bot.send_message.await_count == 2
    call = app.bot.send_message.call_args
    assert call.args[1] == casa.strings.HOME_VACUUM_ASK
    data = [b.callback_data for b in call.kwargs["reply_markup"].inline_keyboard[0]]
    assert data == ["casav:start:2026-11-11", "casav:skip:2026-11-11"]
    start = ha.history.call_args.args
    assert start == ("vacuum.robot", datetime(2026, 11, 11, 0, 0, tzinfo=UTC1))

    await casa.on_empty(app, {})  # same day: not again
    assert app.bot.send_message.await_count == 2


@pytest.mark.parametrize(
    ("hour", "robot", "history"),
    [
        (12, "docked", ["docked", "cleaning", "returning", "docked"]),  # cleaned today
        (20, "docked", ["docked"]),  # outside 08-20
        (7, "docked", ["docked"]),
        (12, "cleaning", ["docked", "cleaning"]),  # already out
        (12, "error", ["docked"]),
    ],
)
async def test_home_vacuum_question_skipped(
    vacuum_ctx: SimpleNamespace, hour: int, robot: str, history: list[str]
) -> None:
    app, ha = vacuum_ctx.app, vacuum_ctx.ctx.ha
    ha.now = AsyncMock(return_value=datetime(2026, 11, 11, hour, 0, tzinfo=UTC1))
    off = {"climate.ac": "off", "media_player.tv": "off", "vacuum.robot": robot}
    ha.states = AsyncMock(return_value=home_states(**off))
    ha.history = AsyncMock(return_value=history)
    await casa.on_empty(app, {})
    assert app.bot.send_message.await_count == 0


async def test_home_vacuum_question_and_left_on_are_independent(
    vacuum_ctx: SimpleNamespace,
) -> None:
    app, ha = vacuum_ctx.app, vacuum_ctx.ctx.ha
    ha.states = AsyncMock(return_value=home_states(**{"vacuum.robot": "docked"}))  # AC, TV on
    ha.history = AsyncMock(side_effect=HomeAssistantError("boom"))
    await casa.on_empty(app, {})
    texts = [c.args[1] for c in app.bot.send_message.call_args_list]
    assert len(texts) == 2 and all("AC" in t for t in texts)  # left-on alert still sent


async def test_home_vacuum_buttons(vacuum_ctx: SimpleNamespace) -> None:
    app, ctx = vacuum_ctx.app, vacuum_ctx.ctx
    ctx.ha.call_service = AsyncMock()
    await casa.on_empty(app, {})

    def press(data: str, who: str = "Davide") -> tuple[SimpleNamespace, Any]:
        query = MagicMock()
        query.data = data
        query.from_user = SimpleNamespace(first_name=who)
        query.answer = AsyncMock()
        query.edit_message_reply_markup = AsyncMock()
        context = MagicMock()
        context.application.bot_data = {"homegram": ctx}
        context.bot = app.bot
        return SimpleNamespace(callback_query=query), context

    # The robot is in error when pressed: alert, question still open.
    states = ctx.ha.states.return_value
    ctx.ha.states = AsyncMock(return_value=states | {"vacuum.robot": {"state": "error"}})
    update, context = press("casav:start:2026-11-11")
    await casa.on_vacuum_callback(update, context)
    update.callback_query.answer.assert_awaited_once_with(
        casa.strings.HOME_VACUUM_FAILED, show_alert=True
    )
    ctx.ha.call_service.assert_not_awaited()

    ctx.ha.states = AsyncMock(return_value=states)
    update, context = press("casav:start:2026-11-11")
    await casa.on_vacuum_callback(update, context)
    ctx.ha.call_service.assert_awaited_once_with("vacuum", "start", {"entity_id": "vacuum.robot"})
    edited = [c.kwargs["message_id"] for c in app.bot.edit_message_text.call_args_list]
    assert edited == [100, 101]  # closed in both topics
    assert app.bot.edit_message_text.call_args.args[0].endswith(
        "<i>▶️ Avviato da Davide alle 12:00</i>"
    )

    update, context = press("casav:skip:2026-11-11", who="Ilenia")  # late tap: no change
    await casa.on_vacuum_callback(update, context)
    assert ctx.ha.call_service.await_count == 1
    assert "Davide" in app.bot.edit_message_text.call_args.args[0]

    update, context = press("casav:start:2026-11-10")  # yesterday's question
    await casa.on_vacuum_callback(update, context)
    update.callback_query.answer.assert_awaited_once_with(
        casa.strings.HOME_VACUUM_OLD, show_alert=True
    )
    assert ctx.ha.call_service.await_count == 1


def scene_state(last: str | None, state: str = "off") -> dict[str, Any]:
    attributes = {"friendly_name": "Esco", "last_triggered": last}
    return {"state": state, "attributes": attributes}


@pytest.fixture
async def scene_ctx(home_ctx: SimpleNamespace) -> SimpleNamespace:
    ctx = home_ctx.ctx
    await ctx.bindings.bind(-100, 9, "casa", None)  # two topics
    ctx.settings.ha_home_scene = "script.esco"
    ctx.ha.now = AsyncMock(return_value=datetime(2026, 11, 11, 12, 0, tzinfo=UTC1))
    ctx.ha.call_service = AsyncMock()
    set_scene_states(ctx, scene_state("2026-11-10T09:00:00+00:00"), zone="0")
    return home_ctx


def set_scene_states(ctx: Any, scene: dict[str, Any], zone: str) -> None:
    # AC and TV are on: with a scene configured the left-on list must not be sent.
    ctx.ha.states = AsyncMock(
        return_value=home_states() | {"script.esco": scene, "zone.home": {"state": zone}}
    )


async def test_home_scene_replaces_the_left_on_list(scene_ctx: SimpleNamespace) -> None:
    app = scene_ctx.app
    await casa.on_empty(app, {})
    assert app.bot.send_message.await_count == 2  # one per topic
    call = app.bot.send_message.call_args
    assert "non avete attivato la scena <b>Esco</b>" in call.args[1]
    assert "AC" not in call.args[1] and "TV" not in call.args[1]
    data = [b.callback_data for b in call.kwargs["reply_markup"].inline_keyboard[0]]
    token = int(datetime(2026, 11, 11, 12, 0, tzinfo=UTC1).timestamp())
    assert data == [f"casas:run:{token}", f"casas:skip:{token}"]


@pytest.mark.parametrize(
    ("scene", "hour"),
    [
        (scene_state("2026-11-11T10:30:00+00:00"), 12),  # ran 30 min ago (11:30 local)
        (scene_state("2026-11-10T09:00:00+00:00", state="on"), 12),  # running now
        (scene_state("2026-11-10T09:00:00+00:00"), 3),  # quiet hours
    ],
)
async def test_home_scene_question_skipped(
    scene_ctx: SimpleNamespace, scene: dict[str, Any], hour: int
) -> None:
    app, ctx = scene_ctx.app, scene_ctx.ctx
    ctx.ha.now = AsyncMock(return_value=datetime(2026, 11, 11, hour, 0, tzinfo=UTC1))
    set_scene_states(ctx, scene, zone="0")
    await casa.on_empty(app, {})
    assert app.bot.send_message.await_count == 0


def test_home_people_home_fails_closed() -> None:
    assert not casa.people_home({"zone.home": {"state": "0"}}, "zone.home")
    assert casa.people_home({"zone.home": {"state": "2"}}, "zone.home")
    for states in ({}, {"zone.home": {"state": "unavailable"}}, {"zone.home": {"state": ""}}):
        assert casa.people_home(states, "zone.home")  # unknown: do not run the scene


def test_home_scene_ran_recently() -> None:
    now = datetime(2026, 11, 11, 12, 0, tzinfo=UTC1)
    assert not casa.scene_ran_recently(scene_state(None), now)  # never run
    assert not casa.scene_ran_recently(scene_state("2026-11-11T10:00:00+00:00"), now)  # 2 h
    # A scene entity keeps the time of its last activation as its state.
    recent = {"state": "2026-11-11T10:50:00+00:00", "attributes": {}}
    assert casa.scene_ran_recently(recent, now)
    assert not casa.scene_ran_recently({"state": "unknown", "attributes": {}}, now)


async def test_home_scene_buttons(scene_ctx: SimpleNamespace) -> None:
    app, ctx = scene_ctx.app, scene_ctx.ctx
    await casa.on_empty(app, {})
    token = int(datetime(2026, 11, 11, 12, 0, tzinfo=UTC1).timestamp())

    def press(data: str, who: str = "Davide") -> tuple[SimpleNamespace, Any]:
        query = MagicMock()
        query.data = data
        query.from_user = SimpleNamespace(first_name=who)
        query.answer = AsyncMock()
        query.edit_message_reply_markup = AsyncMock()
        context = MagicMock()
        context.application.bot_data = {"homegram": ctx}
        context.bot = app.bot
        return SimpleNamespace(callback_query=query), context

    # Someone is already back: the scene must not run, and the question closes.
    set_scene_states(ctx, scene_state(None), zone="1")
    update, context = press(f"casas:run:{token}")
    await casa.on_scene_callback(update, context)
    update.callback_query.answer.assert_awaited_once_with(
        casa.strings.HOME_SCENE_BACK_ALERT, show_alert=True
    )
    ctx.ha.call_service.assert_not_awaited()
    assert app.bot.edit_message_text.call_args.args[0].endswith(casa.strings.HOME_SCENE_BACK)

    # A new departure, nobody home: the scene runs once, in both topics.
    ctx.ha.now = AsyncMock(return_value=datetime(2026, 11, 11, 15, 0, tzinfo=UTC1))
    set_scene_states(ctx, scene_state(None), zone="0")
    app.bot.edit_message_text.reset_mock()
    await casa.on_empty(app, {})
    token2 = int(datetime(2026, 11, 11, 15, 0, tzinfo=UTC1).timestamp())
    update, context = press(f"casas:run:{token}")  # the first question is stale now
    await casa.on_scene_callback(update, context)
    update.callback_query.answer.assert_awaited_once_with(
        casa.strings.HOME_SCENE_OLD, show_alert=True
    )
    ctx.ha.call_service.assert_not_awaited()

    update, context = press(f"casas:run:{token2}")
    await casa.on_scene_callback(update, context)
    ctx.ha.call_service.assert_awaited_once_with("script", "turn_on", {"entity_id": "script.esco"})
    assert app.bot.edit_message_text.await_count == 2
    assert app.bot.edit_message_text.call_args.args[0].endswith(
        "<i>▶️ Scena attivata da Davide alle 15:00</i>"
    )

    update, context = press(f"casas:skip:{token2}", who="Ilenia")  # late tap: no change
    await casa.on_scene_callback(update, context)
    assert ctx.ha.call_service.await_count == 1
    assert "Davide" in app.bot.edit_message_text.call_args.args[0]


async def test_home_scene_unset_keeps_the_left_on_list(home_ctx: SimpleNamespace) -> None:
    await casa.on_empty(home_ctx.app, {})
    assert home_ctx.app.bot.send_message.call_args.args[1].startswith("🏠 <b>Casa vuota</b>\nSiete")
    assert "AC" in home_ctx.app.bot.send_message.call_args.args[1]
