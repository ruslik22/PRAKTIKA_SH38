from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

DAYS_SHORT = {
    1: "Пн",
    2: "Вт",
    3: "Ср",
    4: "Чт",
    5: "Пт",
    6: "Сб",
}


def admin_main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✏️ Редактировать расписание"), KeyboardButton(text="⚠️ Внести замену")],
            [KeyboardButton(text="📥 Импорт (.docx/.xls/.xlsx)"), KeyboardButton(text="📤 Экспорт (.docx/.xls/.xlsx)")],
            [KeyboardButton(text="👀 Просмотр расписания"), KeyboardButton(text="➕ Добавить класс")],
            [KeyboardButton(text="🔙 Режим ученика")],
        ],
        resize_keyboard=True,
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True,
    )


def admin_classes_kb(classes: list[dict], action: str) -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for cls in classes:
        row.append(
            InlineKeyboardButton(
                text=cls["name"],
                callback_data=f"adm_cls:{action}:{cls['id']}",
            )
        )
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_days_kb(class_id: int) -> InlineKeyboardMarkup:
    row = [
        InlineKeyboardButton(text=name, callback_data=f"adm_day:{class_id}:{day}")
        for day, name in DAYS_SHORT.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row[:3], row[3:]])


def admin_lessons_kb(class_id: int, day: int) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=f"{i} урок", callback_data=f"adm_les:{class_id}:{day}:{i}")
        for i in range(1, 9)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[:4], buttons[4:]])


def edit_lesson_action_kb(class_id: int, day: int, lesson: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Удалить этот урок", callback_data=f"adm_del:{class_id}:{day}:{lesson}")],
        ]
    )


def sub_date_kb(today_iso: str, tomorrow_iso: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"Сегодня ({today_iso})", callback_data=f"sub_date:{today_iso}"),
                InlineKeyboardButton(text=f"Завтра ({tomorrow_iso})", callback_data=f"sub_date:{tomorrow_iso}"),
            ],
            [InlineKeyboardButton(text="📆 Ввести другую дату", callback_data="sub_date:custom")],
        ]
    )


def sub_lessons_kb() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=f"{i} урок", callback_data=f"sub_les:{i}")
        for i in range(1, 9)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[:4], buttons[4:]])


def sub_type_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔁 Замена предмета/кабинета", callback_data="sub_type:replace")],
            [InlineKeyboardButton(text="❌ Полная отмена урока", callback_data="sub_type:cancel")],
        ]
    )


def import_template_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📄 Скачать пример шаблона (.xlsx)", callback_data="get_template")]
        ]
    )


def export_scope_kb(classes: list[dict]) -> InlineKeyboardMarkup:
    buttons = [[InlineKeyboardButton(text="🏫 Вся школа", callback_data="exp_scope:all")]]
    row = []
    for cls in classes:
        row.append(InlineKeyboardButton(text=cls["name"], callback_data=f"exp_scope:{cls['id']}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def export_format_kb(scope: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📝 Word (.docx)", callback_data=f"exp_fmt:{scope}:docx"),
                InlineKeyboardButton(text="📊 Excel (.xlsx)", callback_data=f"exp_fmt:{scope}:xlsx"),
            ],
            [
                InlineKeyboardButton(text="📊 Excel старый (.xls)", callback_data=f"exp_fmt:{scope}:xls"),
            ],
        ]
    )
