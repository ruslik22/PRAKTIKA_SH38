from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)


def student_main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 На сегодня"), KeyboardButton(text="📅 На завтра")],
            [KeyboardButton(text="🗓 На всю неделю"), KeyboardButton(text="🔄 Сменить класс")],
        ],
        resize_keyboard=True,
    )


def class_selection_kb(classes: list[dict], prefix: str = "sel_cls") -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for cls in classes:
        row.append(
            InlineKeyboardButton(
                text=cls["name"],
                callback_data=f"{prefix}:{cls['id']}",
            )
        )
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)
