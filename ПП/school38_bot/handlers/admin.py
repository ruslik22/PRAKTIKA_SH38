import os
import tempfile
from datetime import datetime, timedelta
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.fsm.context import FSMContext

from config import ADMIN_KEY, TIMEZONE
from database import db
from states.states import (
    AdminAuthState,
    AddClassState,
    EditScheduleState,
    SubstitutionState,
    ImportState,
)
from keyboards.admin_kb import (
    admin_main_kb,
    cancel_kb,
    admin_classes_kb,
    admin_days_kb,
    admin_lessons_kb,
    edit_lesson_action_kb,
    sub_date_kb,
    sub_lessons_kb,
    sub_type_kb,
    import_template_kb,
    export_scope_kb,
    export_format_kb,
    DAYS_SHORT,
)
from keyboards.student_kb import student_main_kb
from services.schedule_service import format_day_schedule
from services.file_service import import_schedule_file, export_schedule_file, create_template_xlsx
from services.notifier import broadcast_new_substitution

router = Router()


async def is_admin(telegram_id: int) -> bool:
    user = await db.get_user(telegram_id)
    return bool(user and user["role"] == "admin")


@router.message(F.text == "❌ Отмена")
async def cancel_fsm(message: Message, state: FSMContext) -> None:
    await state.clear()
    if await is_admin(message.from_user.id):
        await message.answer("Действие отменено.", reply_markup=admin_main_kb())
    else:
        await message.answer("Действие отменено.", reply_markup=student_main_kb())


# --- Авторизация по ключу ---

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.upsert_user(message.from_user.id, message.from_user.full_name or "")

    if await is_admin(message.from_user.id):
        await message.answer("👨‍🏫 Вы уже авторизованы как учитель (админ).", reply_markup=admin_main_kb())
        return

    await state.set_state(AdminAuthState.waiting_for_key)
    await message.answer("🔑 Введите секретный ключ учителя для доступа к панели:", reply_markup=cancel_kb())


@router.message(AdminAuthState.waiting_for_key)
async def process_admin_key(message: Message, state: FSMContext) -> None:
    entered = (message.text or "").strip()
    try:
        await message.delete()
    except Exception:
        pass

    if entered == ADMIN_KEY:
        await db.set_user_admin(message.from_user.id)
        await state.clear()
        await message.answer("✅ Ключ подтверждён! Добро пожаловать в панель учителя.", reply_markup=admin_main_kb())
    else:
        await message.answer("❌ Неверный ключ. Попробуйте ещё раз или нажмите «❌ Отмена».")


@router.message(F.text == "🔙 Режим ученика")
async def switch_to_student(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Переключено в меню ученика.", reply_markup=student_main_kb())


# --- Добавление класса ---

@router.message(F.text == "➕ Добавить класс")
async def add_class_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.set_state(AddClassState.waiting_for_name)
    await message.answer("Введите название нового класса (например: <b>10Б</b>):", reply_markup=cancel_kb())


@router.message(AddClassState.waiting_for_name)
async def add_class_finish(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip().upper()
    if not name or len(name) > 10:
        await message.answer("Введите корректное название (до 10 символов).")
        return
    await db.get_or_create_class(name)
    await state.clear()
    await message.answer(f"✅ Класс <b>{name}</b> добавлен!", reply_markup=admin_main_kb())


# --- Просмотр расписания админом ---

@router.message(F.text == "👀 Просмотр расписания")
async def admin_view_schedule(message: Message) -> None:
    if not await is_admin(message.from_user.id):
        return
    classes = await db.get_all_classes()
    await message.answer("Выберите класс для просмотра на сегодня:", reply_markup=admin_classes_kb(classes, "view"))


@router.callback_query(F.data.startswith("adm_cls:view:"))
async def cb_admin_view_class(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    class_id = int(callback.data.split(":")[2])
    today = datetime.now(TIMEZONE).date()
    text = await format_day_schedule(class_id, today)
    await callback.message.answer(text)
    await callback.answer()


# --- Редактирование основного расписания ---

@router.message(F.text == "✏️ Редактировать расписание")
async def edit_schedule_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    classes = await db.get_all_classes()
    await message.answer("Выберите класс для редактирования:", reply_markup=admin_classes_kb(classes, "edit"))


@router.callback_query(F.data.startswith("adm_cls:edit:"))
async def cb_edit_choose_day(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    class_id = int(callback.data.split(":")[2])
    cls = await db.get_class_by_id(class_id)
    await callback.message.edit_text(
        f"Класс <b>{cls['name']}</b>. Выберите день недели:",
        reply_markup=admin_days_kb(class_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_day:"))
async def cb_edit_choose_lesson(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    _, cid_s, day_s = callback.data.split(":")
    class_id, day = int(cid_s), int(day_s)
    lessons = await db.get_schedule_for_day(class_id, day)
    lines = [f"<b>{n}.</b> {l['subject']} ({l['teacher']}, каб. {l['room']})" for n, l in lessons.items()]
    cur_text = "\n".join(lines) if lines else "<i>Уроки пока не заданы</i>"

    await callback.message.edit_text(
        f"День: <b>{DAYS_SHORT[day]}</b>\n{cur_text}\n\nВыберите номер урока для изменения:",
        reply_markup=admin_lessons_kb(class_id, day),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_les:"))
async def cb_edit_input_lesson(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    _, cid_s, day_s, les_s = callback.data.split(":")
    class_id, day, lesson = int(cid_s), int(day_s), int(les_s)

    await state.set_state(EditScheduleState.waiting_for_lesson_data)
    await state.update_data(class_id=class_id, day=day, lesson=lesson)

    await callback.message.answer(
        f"Урок №<b>{lesson}</b> ({DAYS_SHORT[day]}).\n"
        f"Введите данные через <code>|</code> (разделитель):\n"
        f"<code>Предмет | Учитель | Кабинет</code>\n"
        f"Например: <code>Физика | Петров В.И. | 305</code>",
        reply_markup=cancel_kb(),
    )
    await callback.message.answer("Или удалите этот урок:", reply_markup=edit_lesson_action_kb(class_id, day, lesson))
    await callback.answer()


@router.callback_query(F.data.startswith("adm_del:"))
async def cb_delete_lesson(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    _, cid_s, day_s, les_s = callback.data.split(":")
    await db.delete_lesson(int(cid_s), int(day_s), int(les_s))
    await state.clear()
    await callback.message.answer("🗑 Урок удалён из расписания.", reply_markup=admin_main_kb())
    await callback.answer()


@router.message(EditScheduleState.waiting_for_lesson_data)
async def process_edit_lesson_data(message: Message, state: FSMContext) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if not parts or not parts[0]:
        await message.answer("Укажите хотя бы название предмета.")
        return
    subject = parts[0]
    teacher = parts[1] if len(parts) > 1 else ""
    room = parts[2] if len(parts) > 2 else ""

    data = await state.get_data()
    await db.upsert_lesson(data["class_id"], data["day"], data["lesson"], subject, teacher, room)
    await state.clear()
    await message.answer(
        f"✅ Сохранено: урок №{data['lesson']} — <b>{subject}</b>.",
        reply_markup=admin_main_kb(),
    )


# --- Внесение замены ---

@router.message(F.text == "⚠️ Внести замену")
async def sub_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    classes = await db.get_all_classes()
    await message.answer("Выберите класс для внесения замены:", reply_markup=admin_classes_kb(classes, "sub"))


@router.callback_query(F.data.startswith("adm_cls:sub:"))
async def cb_sub_choose_date(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    class_id = int(callback.data.split(":")[2])
    await state.update_data(class_id=class_id)
    today = datetime.now(TIMEZONE).date()
    tomorrow = today + timedelta(days=1)

    await callback.message.edit_text(
        "Выберите дату замены:",
        reply_markup=sub_date_kb(today.isoformat(), tomorrow.isoformat()),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sub_date:"))
async def cb_sub_date(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    val = callback.data.split(":")[1]
    if val == "custom":
        await state.set_state(SubstitutionState.waiting_for_custom_date)
        await callback.message.answer("Введите дату в формате <code>ДД.ММ.ГГГГ</code>:", reply_markup=cancel_kb())
        await callback.answer()
        return

    await state.update_data(date_iso=val)
    await callback.message.edit_text(
        f"Дата: <b>{val}</b>. Выберите номер урока:",
        reply_markup=sub_lessons_kb(),
    )
    await callback.answer()


@router.message(SubstitutionState.waiting_for_custom_date)
async def process_custom_sub_date(message: Message, state: FSMContext) -> None:
    try:
        dt = datetime.strptime((message.text or "").strip(), "%d.%m.%Y").date()
    except ValueError:
        await message.answer("Неверный формат. Введите дату как <code>15.05.2025</code>.")
        return

    await state.update_data(date_iso=dt.isoformat())
    await state.set_state(None)
    await message.answer(f"Дата: <b>{dt.isoformat()}</b>. Выберите номер урока:", reply_markup=sub_lessons_kb())


@router.callback_query(F.data.startswith("sub_les:"))
async def cb_sub_lesson(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    lesson_num = int(callback.data.split(":")[1])
    await state.update_data(lesson_number=lesson_num)
    await callback.message.edit_text(
        f"Урок №<b>{lesson_num}</b>. Выберите тип изменения:",
        reply_markup=sub_type_kb(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sub_type:"))
async def cb_sub_type(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    action = callback.data.split(":")[1]
    data = await state.get_data()

    if action == "cancel":
        await db.upsert_substitution(
            class_id=data["class_id"],
            date_iso=data["date_iso"],
            lesson_number=data["lesson_number"],
            is_cancelled=True,
        )
        sent = await broadcast_new_substitution(
            bot, data["class_id"], data["date_iso"], data["lesson_number"],
            "", "", "", is_cancelled=True,
        )
        await state.clear()
        await callback.message.answer(
            f"✅ Отмена урока сохранена.\n📨 Мгновенных уведомлений отправлено: <b>{sent}</b>\n"
            f"⏰ Напоминание также придёт ученикам за 2 часа до урока.",
            reply_markup=admin_main_kb(),
        )
        await callback.answer()
        return

    await state.set_state(SubstitutionState.waiting_for_sub_data)
    await callback.message.answer(
        "Введите данные замены через <code>|</code>:\n"
        "<code>Новый предмет | Учитель | Кабинет</code>\n"
        "Например: <code>Информатика | Смирнов А.А. | 401</code>",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(SubstitutionState.waiting_for_sub_data)
async def process_sub_data(message: Message, state: FSMContext, bot: Bot) -> None:
    parts = [p.strip() for p in (message.text or "").split("|")]
    if not parts or not parts[0]:
        await message.answer("Укажите хотя бы название предмета.")
        return

    new_subject = parts[0]
    new_teacher = parts[1] if len(parts) > 1 else ""
    new_room = parts[2] if len(parts) > 2 else ""

    data = await state.get_data()
    await db.upsert_substitution(
        class_id=data["class_id"],
        date_iso=data["date_iso"],
        lesson_number=data["lesson_number"],
        new_subject=new_subject,
        new_teacher=new_teacher,
        new_room=new_room,
        is_cancelled=False,
    )
    sent = await broadcast_new_substitution(
        bot, data["class_id"], data["date_iso"], data["lesson_number"],
        new_subject, new_teacher, new_room, is_cancelled=False,
    )
    await state.clear()
    await message.answer(
        f"✅ Замена сохранена!\n📨 Уведомлений отправлено сейчас: <b>{sent}</b>\n"
        f"⏰ Напоминание за 2 часа до занятия поставлено в очередь.",
        reply_markup=admin_main_kb(),
    )


# --- Импорт (.docx / .xls / .xlsx) ---

@router.message(F.text == "📥 Импорт (.docx/.xls/.xlsx)")
async def import_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.set_state(ImportState.waiting_for_file)
    await message.answer(
        "📎 Отправьте в чат файл <b>.docx</b>, <b>.xls</b> или <b>.xlsx</b> с таблицей расписания.\n"
        "Столбцы: <code>Класс | День недели | № урока | Предмет | Учитель | Кабинет</code>",
        reply_markup=cancel_kb(),
    )
    await message.answer("Нужен пример таблицы?", reply_markup=import_template_kb())


@router.callback_query(F.data == "get_template")
async def cb_get_template(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "template_schedule.xlsx")
        create_template_xlsx(path)
        await callback.message.answer_document(FSInputFile(path), caption="📄 Шаблон таблицы для импорта")
    await callback.answer()


@router.message(ImportState.waiting_for_file, F.document)
async def process_import_file(message: Message, state: FSMContext, bot: Bot) -> None:
    doc = message.document
    filename = doc.file_name or "file.xlsx"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".docx", ".xls", ".xlsx"):
        await message.answer("❌ Поддерживаются только файлы <b>.docx</b>, <b>.xls</b> и <b>.xlsx</b>.")
        return

    with tempfile.TemporaryDirectory() as tmpdir:
        local_path = os.path.join(tmpdir, filename)
        file_info = await bot.get_file(doc.file_id)
        await bot.download_file(file_info.file_path, destination=local_path)
        imported, errors = await import_schedule_file(local_path)

    await state.clear()
    err_text = ""
    if errors:
        preview = "\n".join(errors[:5])
        err_text = f"\n\n⚠️ Ошибки ({len(errors)}):\n{preview}"

    await message.answer(
        f"✅ Импорт завершён!\nЗагружено/обновлено уроков: <b>{imported}</b>{err_text}",
        reply_markup=admin_main_kb(),
    )


@router.message(ImportState.waiting_for_file)
async def import_wrong_content(message: Message) -> None:
    await message.answer("Пожалуйста, прикрепите документ (.docx, .xls или .xlsx) или нажмите «❌ Отмена».")


# --- Экспорт (.docx / .xls / .xlsx) ---

@router.message(F.text == "📤 Экспорт (.docx/.xls/.xlsx)")
async def export_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    classes = await db.get_all_classes()
    await message.answer("Что экспортировать?", reply_markup=export_scope_kb(classes))


@router.callback_query(F.data.startswith("exp_scope:"))
async def cb_export_scope(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    scope = callback.data.split(":")[1]
    await callback.message.edit_text("Выберите формат файла:", reply_markup=export_format_kb(scope))
    await callback.answer()


@router.callback_query(F.data.startswith("exp_fmt:"))
async def cb_export_format(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return
    _, scope, fmt = callback.data.split(":")
    class_id = None if scope == "all" else int(scope)

    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = await export_schedule_file(tmpdir, fmt, class_id=class_id)
        await callback.message.answer_document(
            FSInputFile(out_path),
            caption=f"📤 Экспорт расписания ({fmt})",
        )
    await callback.answer()
