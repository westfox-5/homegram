from pathlib import Path

import pytest

from homegram.db import Database
from homegram.features.shopping.backends import ShoppingItem, SqliteShoppingBackend
from homegram.features.shopping.handlers import (
    MAX_SHOWN,
    match_item,
    parse_items,
    parse_shortcuts,
    render_list,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("latte", ["latte"]),
        ("latte, uova;pane", ["latte", "uova", "pane"]),
        ("- latte\n- uova\n\n1. pane\n2) burro", ["latte", "uova", "pane", "burro"]),
        ("  ,  ,", []),
        ("", []),
        (None, []),
    ],
)
def test_parse_items(text: str | None, expected: list[str]) -> None:
    assert parse_items(text) == expected


def test_parse_items_truncates_long_items() -> None:
    assert len(parse_items("x" * 1000)[0]) == 200


def test_render_empty_list() -> None:
    text, markup = render_list([])
    assert "empty" in text
    assert len(markup.inline_keyboard) == 1  # only refresh/clear


def test_render_list_escapes_and_limits() -> None:
    items = [ShoppingItem(str(i), f"<item {i}>") for i in range(MAX_SHOWN + 5)]
    text, markup = render_list(items)
    assert "&lt;item 0&gt;" in text
    assert "and 5 more" in text
    assert len(markup.inline_keyboard) == MAX_SHOWN + 1
    assert markup.inline_keyboard[0][0].callback_data == "shop:done:0"


async def test_sqlite_backend_flow(db: Database) -> None:
    backend = SqliteShoppingBackend(db)
    await backend.add(1, ["latte", "uova"], user_id=10)
    await backend.add(2, ["pane"], user_id=10)

    items = await backend.list_open(1)
    assert [i.text for i in items] == ["latte", "uova"]
    assert [i.text for i in await backend.list_open(2)] == ["pane"]

    assert await backend.complete(1, items[0].id) is True
    assert await backend.complete(1, items[0].id) is False  # already done
    assert await backend.complete(2, items[1].id) is False  # other chat
    assert await backend.complete(1, "not-a-number") is False
    assert [i.text for i in await backend.list_open(1)] == ["uova"]

    assert await backend.clear_completed(1) == 1
    assert await backend.clear_completed(1) == 0


async def test_shopping_list_survives_restart(db_path: Path) -> None:
    first = Database(db_path)
    await first.connect()
    await SqliteShoppingBackend(first).add(1, ["latte"], user_id=None)
    await first.close()

    second = Database(db_path)
    await second.connect()
    try:
        assert [i.text for i in await SqliteShoppingBackend(second).list_open(1)] == ["latte"]
    finally:
        await second.close()


def test_parse_shortcuts_per_line() -> None:
    add, remove, plain = parse_shortcuts("+aceto, latte\n-uova\n- pane\nburro\n+ sale")
    assert add == ["aceto", "latte", "sale"]
    assert remove == ["uova"]
    assert plain == ["pane", "burro"]


def test_parse_shortcuts_ignores_plain_text() -> None:
    assert parse_shortcuts("hello there") == ([], [], ["hello there"])
    assert parse_shortcuts("--- x") == ([], [], ["-- x"])


def test_match_item() -> None:
    items = [
        ShoppingItem("1", "Latte intero"),
        ShoppingItem("2", "Aceto"),
        ShoppingItem("3", "Latte"),
    ]
    assert match_item(items, "aceto").id == "2"
    assert match_item(items, "latte").id == "3"  # exact wins over partial
    assert match_item(items, "intero").id == "1"
    assert match_item(items, "att") is None  # ambiguous or unknown
