"""User-facing texts (English). Kept in one place so they are easy to translate."""

BOT_NAME = "HomeGram"

START = (
    "🏠 <b>Hi, I'm {bot_name}!</b>\n"
    "I help with household chores. Here is what I can do:\n\n"
    "{commands}"
)
HELP_TOPIC_FEATURES = "\n\n📌 Active in this topic: <b>{features}</b>"
HELP_TOPIC_HINT = "\n<i>{hint}</i>"

PING_OK = "🏓 Pong!"
PING_DB = "🗄 Database: {status}"
PING_HA = "🏡 Home Assistant: {status}"
STATUS_OK = "ok"
STATUS_KO = "unreachable"

ID_INFO = (
    "🪪 <b>Identifiers</b>\n"
    "Chat: <code>{chat_id}</code>\n"
    "Topic: <code>{thread_id}</code>\n"
    "User: <code>{user_id}</code>"
)

NOT_ALLOWED = "⛔️ You are not allowed to use this bot."

BIND_UNKNOWN = "Unknown feature: <b>{feature}</b>.\nAvailable features: {features}"
BIND_ASK = "🔗 Which feature should I attach to this topic?"
UNBIND_ASK = "🔌 Which feature should I detach from this topic?"
UNBIND_NONE = "ℹ️ This topic is not attached to any feature."
BIND_ONLY_GROUPS = "This command only works in groups."
BIND_OK = "✅ This topic is now attached to <b>{feature}</b>."
BIND_ALREADY = "ℹ️ This topic is already attached to <b>{feature}</b>."
UNBIND_OK = "🔌 Topic detached from <b>{feature}</b>."
UNBIND_MISSING = "ℹ️ This topic is not attached to <b>{feature}</b>."
BINDINGS_EMPTY = "No topic is attached in this chat. Use <code>/bind &lt;feature&gt;</code>."
BINDINGS_HEADER = "📌 <b>Attached topics</b>"
BINDINGS_GENERAL = "main chat"
BINDINGS_TOPIC = "topic {thread_id}"

SHOP_TITLE = "🛒 <b>Shopping list</b> ({count})"
SHOP_EMPTY = "🛒 The shopping list is empty 🎉"
SHOP_MORE = "<i>…and {count} more</i>"
SHOP_ADDED = "🛒 Added: {items}"
SHOP_REMOVE_MISSING = "🤷 Not on the list: {items}"
SHOP_BTN_REFRESH = "🔄 Refresh"
SHOP_BTN_CLEAR = "🧹 Clear completed"
SHOP_DONE = "✅ Done!"
SHOP_NOT_FOUND = "Item not found (it may already be ticked off)."
SHOP_CLEARED = "🧹 Removed {count} completed"
SHOP_CLEARED_UNKNOWN = "🧹 Completed items removed"
SHOP_TOPIC_HINT = (
    "Write anything here and I add it to the list, or <code>-milk</code> to remove it. "
    "/shopping to see it."
)
SHOP_ASK_ADD = "🛒 What should I add to the list? Separate items with commas or new lines."

HA_UNAVAILABLE = "⚠️ Home Assistant is unreachable, try again in a moment."
GENERIC_ERROR = "⚠️ Something went wrong. Try again."

PROMPT_BTN_CANCEL = "✖️ Cancel"
PROMPT_CANCELLED = "↩️ Cancelled."
PROMPT_NOTHING = "No pending question."
PROMPT_REPLY_HINT = "\n<i>↩️ Reply to this message.</i>"
PROMPT_EXPIRED = "⌛ Question expired: run the command again."

TRACKER_TITLE = "📈 <b>Price tracker</b> ({count})"
TRACKER_EMPTY = "📈 No tracked products.\nAdd one with /tracker_add."
TRACKER_FOOTER = (
    "<i>The best price among the shops with stock is in bold. "
    "Pages are refreshed at {times}; /tracker_refresh to do it now.</i>"
)
TRACKER_NO_PRICE = "—"
TRACKER_STOCK_UNKNOWN = "❔ n/a"
TRACKER_STOCK_OUT = "❌ out of stock"
TRACKER_BTN_REFRESH = "🔄 Refresh"
TRACKER_REFRESHING = "🔄 Refreshing the shop pages…"
TRACKER_REFRESH_BUSY = "⏳ Already refreshing the pages, try again in a moment."
TRACKER_REFRESHED = "✅ Pages refreshed ({count})."
TRACKER_REFRESH_FAILED = (
    "⚠️ Home Assistant did not answer in time: the pages may still refresh, "
    "try /tracker again in a few minutes."
)
TRACKER_BTN_CONFIRM = "🗑 Yes, delete"
TRACKER_BTN_CANCEL = "↩️ Cancel"
TRACKER_USAGE = (
    "Usage: <code>/tracker_add &lt;product name&gt; &lt;link&gt;</code>\n"
    "Use the name of an already tracked product to add another shop.\n"
    "Supported shops: {shops}"
)
TRACKER_ASK_START = (
    "📈 Pick a tracked product to add a shop to it, or send me the link "
    "of a new product.\nSupported shops: {shops}"
)
TRACKER_ASK_START_EMPTY = "📈 Send me the link of the product to track.\nSupported shops: {shops}"
TRACKER_ASK_LINK_NEW = "🔗 Send me the link of <b>{product}</b>.\nSupported shops: {shops}"
TRACKER_ASK_LINK_EXISTING = (
    "🔗 Send me the link of another shop for <b>{product}</b>.\nSupported shops: {shops}"
)
TRACKER_ASK_LINK_AGAIN = "⚠️ I don't see a link: send me the product link (https://…)."
TRACKER_ASK_NAME = "🏷 {shop} link ok. What should I call this product?"
TRACKER_ASK_NAME_EXISTING = "\nOr add it to an already tracked product:"
TRACKER_ASK_REMOVE = "🗑 Which product should I stop tracking?"
TRACKER_RETRY = "\n<i>Try again or press Cancel.</i>"
TRACKER_REMOVE_USAGE = (
    "Usage: <code>/tracker_remove &lt;product name&gt;</code>\n"
    "To delete a single shop use the 🗑 buttons of /tracker."
)
TRACKER_ADDED_PRODUCT = "✅ Now tracking <b>{product}</b> on {shop}."
TRACKER_ADDED_LINK = "✅ Added {shop} to <b>{product}</b>."
TRACKER_NO_VALUE_YET = (
    "<i>Price not read yet: if it stays empty the shop may be blocking the scraper "
    "or the link is not a product page.</i>"
)
TRACKER_NOT_FOUND = "No tracked product is called <b>{product}</b>. See /tracker."
TRACKER_CONFIRM_PRODUCT = (
    "Stop tracking <b>{product}</b>? This deletes {count} scrapers from Home Assistant."
)
TRACKER_CONFIRM_LINK = "Confirm the deletion?"
TRACKER_CANCELLED = "↩️ Cancelled."
TRACKER_REMOVED_PRODUCT = "🗑 No longer tracking <b>{product}</b>."
TRACKER_REMOVED_TOAST = "🗑 Deleted"
TRACKER_GONE = "This scraper no longer exists."
TRACKER_ERR_SHOP = "⚠️ Unsupported link: I need the page of a product.\nSupported shops: {shops}"
TRACKER_ERR_SHORT_LINK = "⚠️ I can't open the short link. Try again or send the full product link."
TRACKER_ERR_LONG_NAME = "⚠️ Name too long (max {max} characters)."
TRACKER_ERR_DUPLICATE_URL = "ℹ️ This link is already tracked in <b>{product}</b>."
TRACKER_ERR_DUPLICATE_SHOP = (
    "ℹ️ <b>{product}</b> already has a {shop} link. Delete it from /tracker to replace it."
)
TRACKER_ERR_FLOW = (
    "⚠️ Home Assistant did not create the scraper (<code>{errors}</code>). "
    "Check that the link opens."
)
TRACKER_ERR_FORBIDDEN = (
    "⛔️ Home Assistant refused the request: the token in <code>HA_TOKEN</code> "
    "must belong to an <b>administrator</b> to manage the scrapers."
)

TRACKER_TOPIC_HINT = "Tracker notifications arrive here: prices and stock."
TRACKER_NOTIFY_TITLE = "🔔 <b>Tracker notifications</b>"
TRACKER_NOTIFY_WHERE = "📍 They arrive here: {topics}"
TRACKER_NOTIFY_NOWHERE = (
    "📍 They arrive nowhere: write <code>/bind tracker</code> in the topic where you "
    "want them (<code>/unbind tracker</code> to stop)."
)
TRACKER_NOTIFY_HELP = (
    "<i>Price changes of at least €1 (🔴 up, 🟢 down) and products that come back in "
    "stock or sell out. Tap a product to mute it.</i>"
)
TRACKER_BTN_MUTE = "🔕 Mute this product"
TRACKER_MUTED_TOAST = "🔕 Notifications muted for {product}"
TRACKER_ALERT_PRICE = "{dot} <b>{product}</b>\n{shop}: {old} → {new} ({arrow} {delta})"
TRACKER_ALERT_BACK = "✅ <b>{product}</b>\nBack in stock on {shop} ({stock})"
TRACKER_ALERT_OUT = "❌ <b>{product}</b>\nSold out on {shop}"
TRACKER_NOTIFY_PRODUCTS = "📦 <b>Products</b>"
TRACKER_NOTIFY_NO_PRODUCTS = "<i>No tracked products.</i>"

SCENE_TITLE = "🎬 <b>Scenes</b>\nTap one to run it."
SCENE_EMPTY = "No scenes or scripts found in Home Assistant."
SCENE_GONE = "This scene no longer exists: run /scenes again."
SCENE_FAILED = "⚠️ Home Assistant did not run the scene."
SCENE_STARTED = "▶️ {scene} started"
SCENE_LAST = "<i>Last: {scene} · {who} at {time}</i>"
SCENE_TOPIC_HINT = "Run scenes here with /scenes."

ENERGY_TITLE = "⚡️ <b>Energy now</b>"
ENERGY_SOLAR_NOW = "☀️ Solar: {value}"
ENERGY_LOAD_NOW = "🏠 House: {value}"
ENERGY_BATTERY = "🔋 Battery: {value}"
ENERGY_CHARGING = "charging {value}"
ENERGY_DISCHARGING = "in use {value}"
ENERGY_GRID_IMPORT = "🔌 Grid: importing {value}"
ENERGY_GRID_EXPORT = "🔌 Grid: exporting {value}"
ENERGY_TODAY = "📅 <b>Today</b>"
ENERGY_SOLAR_TODAY = "☀️ Produced {value}"
ENERGY_LOAD_TODAY = "🏠 Consumed {value}"
ENERGY_SELF_SUFFICIENCY = " · self-sufficiency {percent}%"
ENERGY_IMPORTED = "imported {value}"
ENERGY_EXPORTED = "exported {value}"
ENERGY_TOMORROW = "🌤 <b>Tomorrow</b>: forecast {value}{peak}."
ENERGY_PEAK = ", peak at {time}"
ENERGY_GOOD_DAY = "Good day for the washing machine and the dishwasher."
ENERGY_NO_DATA = "<i>No sensors available.</i>"
ENERGY_REPORT_TITLE = "🌙 <b>Energy today</b>"
ENERGY_SURPLUS = (
    "☀️ <b>Solar surplus</b>\nYou are exporting {value} to the grid: a good moment for the "
    "washing machine, the dishwasher or the oven."
)
ENERGY_SURPLUS_UNKNOWN = "energy"
ENERGY_TOPIC_HINT = "The evening energy summary and the solar surplus alerts arrive here."

VACUUM_STARTED = "🤖 <b>Cleaning started</b>\nThe robot left the dock{battery}."
VACUUM_BATTERY = " (battery {value}%)"
VACUUM_ERROR = "🤖 <b>Robot error</b>\nIt is stuck or in error, take a look.{detail}"
VACUUM_ERROR_DETAIL = "\n<i>{detail}</i>"
VACUUM_PART = "🧰 <b>{part}</b>: {value}%, replace or refill it."
VACUUM_TOPIC_HINT = "Robot notifications arrive here: start, errors, spare parts."

WASTE_TITLE = "🗑 <b>Next pickups</b>"
WASTE_NONE = "🗑 No pickups in the next 14 days."
WASTE_TODAY = " (today)"
WASTE_TOMORROW = " (tomorrow)"
WASTE_REMINDER = "🗑 <b>Tomorrow: {title}</b>\nTonight put out {things}."
WASTE_REMINDER_AGAIN = "⏰ <b>Tomorrow: {title}</b>\nRemember to put out {things}."
WASTE_BTN_DONE = "✅ Done"
WASTE_BTN_SKIP = "👌 Not needed"
WASTE_DONE_BY = "✅ Done by {who}"
WASTE_SKIPPED_BY = "👌 Not needed ({who})"
WASTE_OLD = "Old reminder: nothing to do."
WASTE_TOPIC_HINT = "The waste reminder arrives here the evening before a pickup."

HOME_LEFT_ON = "🏠 <b>Empty house</b>\nEveryone has left, but these are still on:\n{devices}"
HOME_ALL_OFF = "🏠 <b>Empty house</b>\n✅ Everything is off."
HOME_BTN_ALL = "⏻ Turn everything off"
HOME_FAILED = "⚠️ Home Assistant did not turn the device off."
HOME_LAST = "<i>Turned off {what} · {who} at {time}</i>"
HOME_WHAT_ALL = "everything"
HOME_WHAT_NOTHING = "nothing (it was already off)"
HOME_TOPIC_HINT = (
    "Questions arrive here when the house is empty: run the going-out scene "
    "(or what was left on) and start the robot."
)
HOME_SCENE_ASK = (
    "🏠 <b>Empty house</b>\nYou left, but you did not run the <b>{scene}</b> scene. Shall I run it?"
)
HOME_SCENE_BTN_RUN = "✅ Yes, run {scene}"
HOME_SCENE_BTN_SKIP = "👌 No, leave it"
HOME_SCENE_STARTED = "<i>▶️ Scene run by {who} at {time}</i>"
HOME_SCENE_SKIPPED = "<i>👌 Left as it is · {who}</i>"
HOME_SCENE_BACK = "<i>🏠 Someone is already back: scene not run.</i>"
HOME_SCENE_BACK_ALERT = "🏠 Someone is already home: I am not running the scene."
HOME_SCENE_FAILED = "⚠️ Home Assistant did not run the scene."
HOME_SCENE_OLD = "⌛ Question expired."
HOME_VACUUM_ASK = "🤖 <b>Empty house</b>\nThe robot has not cleaned yet today. Shall I start it?"
HOME_VACUUM_BTN_START = "▶️ Start"
HOME_VACUUM_BTN_SKIP = "👌 Not needed"
HOME_VACUUM_STARTED = "<i>▶️ Started by {who} at {time}</i>"
HOME_VACUUM_SKIPPED = "<i>👌 Not needed · {who}</i>"
HOME_VACUUM_BUSY = "<i>🤖 The robot had already started.</i>"
HOME_VACUUM_FAILED = "⚠️ Home Assistant did not start the robot."
HOME_VACUUM_OLD = "⌛ Question expired."
