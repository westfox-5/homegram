"""Shopping list: /shopping, /shopping_add, buttons, +/- shortcuts, free text in a bound topic."""

from __future__ import annotations

import html
import logging
import re
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from homegram import prompts, strings
from homegram.context import get_ctx, thread_id_of
from homegram.features.base import Feature
from homegram.features.shopping.backends import ShoppingItem

log = logging.getLogger(__name__)

FEATURE_NAME = "shopping"
CALLBACK_PREFIX = "shop"
# chat_settings key holding the id of the latest list message, kept up to date in place.
LIVE_MESSAGE_KEY = "shopping.live_message"
ASK_ADD = "shopping.add"
# Handler group for free-text messages, so other features can also react to the same text.
TEXT_HANDLER_GROUP = 10

MAX_ITEM_LENGTH = 200
MAX_SHOWN = 30
BUTTON_LABEL_LENGTH = 40

_SEPARATORS = re.compile(r"[,;\n]+")
_BULLET = re.compile(r"^\s*(?:[-*•·]|\d+[.)])\s*")


def parse_items(text: str | None) -> list[str]:
    """Split free text into list items: commas, semicolons and new lines separate items."""
    items = []
    for part in _SEPARATORS.split(text or ""):
        cleaned = _BULLET.sub("", part).strip()
        if cleaned:
            items.append(cleaned[:MAX_ITEM_LENGTH])
    return items


# One shortcut per line: `+milk, eggs` adds, `-milk` removes. A removal needs the dash glued to the
# word, so a bullet list ("- milk") is still read as items to add.
_SHORTCUT = re.compile(r"^\s*(?:(\+)\s*|(-)(?=[^\s\-]))(.+)$")


def parse_shortcuts(text: str | None) -> tuple[list[str], list[str], list[str]]:
    """Split a message per line into (to add, to remove, plain lines without a prefix)."""
    add: list[str] = []
    remove: list[str] = []
    plain: list[str] = []
    for line in (text or "").splitlines():
        match = _SHORTCUT.match(line)
        if match is None:
            plain.append(line)
        elif match.group(1):
            add += parse_items(match.group(3))
        else:
            remove += parse_items(match.group(3))
    return add, remove, [i for line in plain for i in parse_items(line)]


def match_item(items: list[ShoppingItem], query: str) -> ShoppingItem | None:
    """Find the open item a removal refers to: exact (case-insensitive), else a unique substring."""
    wanted = query.casefold()
    for item in items:
        if item.text.casefold() == wanted:
            return item
    partial = [item for item in items if wanted in item.text.casefold()]
    return partial[0] if len(partial) == 1 else None


def _truncate(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1] + "…"


def render_list(items: list[ShoppingItem]) -> tuple[str, InlineKeyboardMarkup]:
    shown = items[:MAX_SHOWN]
    if not items:
        text = strings.SHOP_EMPTY
    else:
        lines = [strings.SHOP_TITLE.format(count=len(items))]
        lines += [f"• {html.escape(_truncate(item.text, 100))}" for item in shown]
        if len(items) > len(shown):
            lines.append(strings.SHOP_MORE.format(count=len(items) - len(shown)))
        text = "\n".join(lines)

    rows = []
    for item in shown:
        data = f"{CALLBACK_PREFIX}:done:{item.id}"
        if len(data.encode()) <= 64:  # Telegram callback_data limit
            label = f"✅ {_truncate(item.text, BUTTON_LABEL_LENGTH)}"
            rows.append([InlineKeyboardButton(label, callback_data=data)])
    rows.append(
        [
            InlineKeyboardButton(
                strings.SHOP_BTN_REFRESH, callback_data=f"{CALLBACK_PREFIX}:refresh"
            ),
            InlineKeyboardButton(strings.SHOP_BTN_CLEAR, callback_data=f"{CALLBACK_PREFIX}:clear"),
        ]
    )
    return text, InlineKeyboardMarkup(rows)


def _is_not_modified(exc: BadRequest) -> bool:
    return "not modified" in str(exc).lower()


async def refresh_live_list(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """Update the latest list message of the chat, if there is one."""
    ctx = get_ctx(context)
    raw = await ctx.chat_settings.get(chat_id, LIVE_MESSAGE_KEY)
    if not raw:
        return
    text, markup = render_list(await ctx.shopping.list_open(chat_id))
    try:
        await context.bot.edit_message_text(
            text,
            chat_id=chat_id,
            message_id=int(raw),
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
        )
    except BadRequest as exc:
        if not _is_not_modified(exc):
            log.info("Live list message %s in chat %s is gone: %s", raw, chat_id, exc)
            await ctx.chat_settings.delete(chat_id, LIVE_MESSAGE_KEY)


async def send_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    ctx = get_ctx(context)
    chat_id = update.effective_chat.id
    text, markup = render_list(await ctx.shopping.list_open(chat_id))
    sent = await update.effective_message.reply_text(
        text, parse_mode=ParseMode.HTML, reply_markup=markup
    )
    await ctx.chat_settings.set(chat_id, LIVE_MESSAGE_KEY, str(sent.message_id))


async def add_items(update: Update, context: ContextTypes.DEFAULT_TYPE, items: list[str]) -> None:
    ctx = get_ctx(context)
    chat_id = update.effective_chat.id
    user = update.effective_user
    await ctx.shopping.add(chat_id, items, user.id if user else None)
    await update.effective_message.reply_text(
        strings.SHOP_ADDED.format(items=html.escape(", ".join(items))),
        parse_mode=ParseMode.HTML,
    )
    await refresh_live_list(context, chat_id)


async def remove_items(
    update: Update, context: ContextTypes.DEFAULT_TYPE, queries: list[str]
) -> list[str]:
    """Tick off the items matching `queries`. Returns the queries that matched nothing."""
    ctx = get_ctx(context)
    chat_id = update.effective_chat.id
    open_items = await ctx.shopping.list_open(chat_id)
    missing = []
    for query in queries:
        item = match_item(open_items, query)
        if item is None:
            missing.append(query)
            continue
        open_items = [i for i in open_items if i.id != item.id]
        await ctx.shopping.complete(chat_id, item.id)
    return missing


async def _confirm(message: Any, text: str | None) -> None:
    """React with 👍; fall back to a reply when reactions are not possible."""
    try:
        await message.set_reaction("👍")
    except TelegramError:
        log.debug("Could not react to message, falling back to a reply", exc_info=True)
        if text:
            await message.reply_text(text, parse_mode=ParseMode.HTML)


def _command_items(update: Update) -> list[str]:
    parts = (update.effective_message.text or "").split(maxsplit=1)
    return parse_items(parts[1]) if len(parts) > 1 else []


async def shopping_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the list. With arguments it adds them (`/shopping milk` works too)."""
    items = _command_items(update)
    if items:
        await add_items(update, context, items)
    else:
        await send_list(update, context)


async def add_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    items = _command_items(update)
    if items:
        await add_items(update, context, items)
    else:
        await prompts.ask(update, context, ASK_ADD, strings.SHOP_ASK_ADD)


async def answer_add(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, data: dict[str, Any]
) -> None:
    items = parse_items(text)
    if not items:
        await prompts.ask(update, context, ASK_ADD, strings.SHOP_ASK_ADD)
        return
    await add_items(update, context, items)


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """`+milk` adds and `-milk` removes, line by line, in any chat where the bot reads messages.

    In a topic bound to the shopping list, lines without a prefix are added as well.
    """
    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None or not message.text:
        return
    ctx = get_ctx(context)
    add, remove, plain = parse_shortcuts(message.text)
    if chat.type != "private" and FEATURE_NAME in await ctx.bindings.features_for(
        chat.id, thread_id_of(message)
    ):
        add = add + plain
    if not add and not remove:
        return

    user = update.effective_user
    if add:
        await ctx.shopping.add(chat.id, add, user.id if user else None)
    missing = await remove_items(update, context, remove) if remove else []

    if missing:
        await message.reply_text(
            strings.SHOP_REMOVE_MISSING.format(items=html.escape(", ".join(missing))),
            parse_mode=ParseMode.HTML,
        )
    else:
        await _confirm(
            message, strings.SHOP_ADDED.format(items=html.escape(", ".join(add or remove)))
        )
    await refresh_live_list(context, chat.id)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    message = query.message
    if message is None or not query.data:
        await query.answer()
        return
    ctx = get_ctx(context)
    chat_id = message.chat.id
    _, action, *rest = query.data.split(":", 2)

    toast: str | None = None
    if action == "done" and rest:
        ok = await ctx.shopping.complete(chat_id, rest[0])
        toast = strings.SHOP_DONE if ok else strings.SHOP_NOT_FOUND
    elif action == "clear":
        removed = await ctx.shopping.clear_completed(chat_id)
        toast = (
            strings.SHOP_CLEARED_UNKNOWN
            if removed is None
            else strings.SHOP_CLEARED.format(count=removed)
        )
    await query.answer(toast)

    text, markup = render_list(await ctx.shopping.list_open(chat_id))
    try:
        await query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
    except BadRequest as exc:
        if not _is_not_modified(exc):
            raise
    await ctx.chat_settings.set(chat_id, LIVE_MESSAGE_KEY, str(message.message_id))


def register(app: Application) -> None:
    app.add_handler(CommandHandler("shopping", shopping_command))
    app.add_handler(CommandHandler("shopping_add", add_command))
    app.add_handler(CallbackQueryHandler(on_callback, pattern=rf"^{CALLBACK_PREFIX}:"))
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.UpdateType.MESSAGE,
            on_text,
        ),
        group=TEXT_HANDLER_GROUP,
    )
    prompts.on_answer(ASK_ADD, answer_add)


FEATURE = Feature(
    name=FEATURE_NAME,
    description="Shared shopping list",
    register=register,
    commands=[
        ("shopping", "show the shopping list"),
        ("shopping_add", "add to the list (e.g. /shopping_add milk, eggs)"),
    ],
    bindable=True,
    topic_hint=strings.SHOP_TOPIC_HINT,
)
