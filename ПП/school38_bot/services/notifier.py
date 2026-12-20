import asyncio
import html
from datetime import datetime, date, time, timedelta
from aiogram import Bot
from config import TIMEZONE
from database import db


async def broadcast_new_substitution(
    bot: Bot,
    class_id: int,
    date_iso: str,
    lesson_number: int,
    new_subject: str,
    new_teacher: str,
    new_room: str,
    is_cancelled: bool,
) -> int:
    """Мгновенная рассылка при внесении замены учителем."""
    cls = await db.get_class_by_id(class_id)
    class_name = html.escape(cls["name"]) if cls else ""
    students = await db.get_students_by_class(class_id)
    if not students:
        return 0

    pretty_date = datetime.strptime(date_iso, "%Y-%m-%d").strftime("%d.%m.%Y")
    if is_cancelled:
        details = "❌ <b>Урок отменён</b>"
    else:
        teacher = f" ({html.escape(new_teacher)})" if new_teacher else ""
        room = f", каб. {html.escape(new_room)}" if new_room else ""
        details = f"🔁 <b>Замена:</b> {html.escape(new_subject)}{teacher}{room}"

    text = (
        f"📢 <b>Обновление расписания ({class_name})!</b>\n"
        f"Дата: <b>{pretty_date}</b>, урок №<b>{lesson_number}</b>\n"
        f"{details}"
    )

    sent = 0
    for tg_id in students:
        try:
            await bot.send_message(tg_id, text)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass
    return sent


async def check_upcoming_substitutions(bot: Bot) -> None:
    """Фоновая проверка: уведомление за 2 часа до начала занятия."""
    now = datetime.now(TIMEZONE)
    today_iso = now.date().isoformat()
    tomorrow_iso = (now.date() + timedelta(days=1)).isoformat()

    pending = await db.get_pending_2h_substitutions([today_iso, tomorrow_iso])
    if not pending:
        return

    bells = await db.get_bell_schedule()

    for sub in pending:
        start_str, _ = bells.get(sub["lesson_number"], ("08:30", "09:15"))
        hh, mm = map(int, start_str.split(":"))
        sub_date = date.fromisoformat(sub["date"])
        lesson_dt = datetime.combine(sub_date, time(hh, mm), tzinfo=TIMEZONE)

        delta = lesson_dt - now
        # Если урок уже прошёл — просто закрываем флаг, чтобы не висел
        if delta <= timedelta(0):
            await db.mark_substitution_notified(sub["id"])
            continue

        # Если до начала урока осталось 2 часа или меньше
        if delta <= timedelta(hours=2):
            students = await db.get_students_by_class(sub["class_id"])
            class_name = html.escape(sub["class_name"])

            if sub["is_cancelled"]:
                details = "❌ <b>Урок отменён!</b>"
            else:
                teacher = f" ({html.escape(sub['new_teacher'])})" if sub["new_teacher"] else ""
                room = f", каб. {html.escape(sub['new_room'])}" if sub["new_room"] else ""
                details = f"🔁 <b>Замена:</b> {html.escape(sub['new_subject'])}{teacher}{room}"

            text = (
                f"⏰ <b>Напоминание за 2 часа до урока ({class_name})!</b>\n"
                f"Урок №<b>{sub['lesson_number']}</b> (начало в <code>{start_str}</code>):\n"
                f"{details}"
            )

            for tg_id in students:
                try:
                    await bot.send_message(tg_id, text)
                    await asyncio.sleep(0.05)
                except Exception:
                    pass

            await db.mark_substitution_notified(sub["id"])
