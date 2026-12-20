from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from config import TIMEZONE
from database import db
from keyboards.student_kb import student_main_kb, class_selection_kb
from services.schedule_service import format_day_schedule, format_week_schedule

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.upsert_user(message.from_user.id, message.from_user.full_name or "")
    user = await db.get_user(message.from_user.id)

    if user and user["class_id"]:
        cls = await db.get_class_by_id(user["class_id"])
        cls_name = cls["name"] if cls else "—"
        await message.answer(
            f"👋 Привет! Твой текущий класс: <b>{cls_name}</b>.\n"
            f"Выбери действие в меню ниже:",
            reply_markup=student_main_kb(),
        )
    else:
        classes = await db.get_all_classes()
        await message.answer(
            "👋 Добро пожаловать в бот расписания <b>Школы №38</b>!\n"
            "Выбери свой класс, чтобы смотреть уроки и получать уведомления о заменах:",
            reply_markup=class_selection_kb(classes),
        )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "ℹ️ <b>Справка по боту Школы №38:</b>\n"
        "• /start — главное меню и выбор класса\n"
        "• /schedule — расписание на сегодня\n"
        "• /admin — вход для учителя (по секретному ключу)\n\n"
        "Бот автоматически присылает уведомления о заменах сразу после публикации учителем и за 2 часа до начала урока."
    )


@router.message(F.text == "🔄 Сменить класс")
async def change_class(message: Message) -> None:
    classes = await db.get_all_classes()
    await message.answer("Выбери новый класс:", reply_markup=class_selection_kb(classes))


@router.callback_query(F.data.startswith("sel_cls:"))
async def cb_select_class(callback: CallbackQuery) -> None:
    class_id = int(callback.data.split(":")[1])
    await db.upsert_user(callback.from_user.id, callback.from_user.full_name or "")
    await db.set_user_class(callback.from_user.id, class_id)
    cls = await db.get_class_by_id(class_id)
    cls_name = cls["name"] if cls else ""

    await callback.message.answer(
        f"✅ Класс <b>{cls_name}</b> выбран! Теперь ты будешь получать уведомления о заменах.",
        reply_markup=student_main_kb(),
    )
    await callback.answer()


async def _get_student_class_id(message: Message) -> int | None:
    await db.upsert_user(message.from_user.id, message.from_user.full_name or "")
    user = await db.get_user(message.from_user.id)
    if not user or not user["class_id"]:
        classes = await db.get_all_classes()
        await message.answer("Сначала выбери свой класс:", reply_markup=class_selection_kb(classes))
        return None
    return user["class_id"]


@router.message(Command("schedule"))
@router.message(F.text == "📅 На сегодня")
async def show_today(message: Message) -> None:
    class_id = await _get_student_class_id(message)
    if not class_id:
        return
    today = datetime.now(TIMEZONE).date()
    await message.answer(await format_day_schedule(class_id, today))


@router.message(F.text == "📅 На завтра")
async def show_tomorrow(message: Message) -> None:
    class_id = await _get_student_class_id(message)
    if not class_id:
        return
    tomorrow = datetime.now(TIMEZONE).date() + timedelta(days=1)
    await message.answer(await format_day_schedule(class_id, tomorrow))


@router.message(F.text == "🗓 На всю неделю")
async def show_week(message: Message) -> None:
    class_id = await _get_student_class_id(message)
    if not class_id:
        return
    today = datetime.now(TIMEZONE).date()
    await message.answer(await format_week_schedule(class_id, today))
