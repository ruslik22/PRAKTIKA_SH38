import html
from datetime import date, timedelta
from database import db

DAY_NAMES = {
    1: "Понедельник",
    2: "Вторник",
    3: "Среда",
    4: "Четверг",
    5: "Пятница",
    6: "Суббота",
    7: "Воскресенье",
}


async def format_day_schedule(class_id: int, target_date: date) -> str:
    cls = await db.get_class_by_id(class_id)
    if not cls:
        return "Класс не найден."

    day_num = target_date.isoweekday()
    day_title = DAY_NAMES[day_num]
    header = f"📚 <b>Расписание {html.escape(cls['name'])} — {day_title} ({target_date.strftime('%d.%m.%Y')})</b>\n\n"

    if day_num == 7:
        return header + "🎉 Воскресенье — выходной день!"

    bells = await db.get_bell_schedule()
    base_lessons = await db.get_schedule_for_day(class_id, day_num)
    subs = await db.get_substitutions_for_date(class_id, target_date.isoformat())

    all_nums = sorted(set(base_lessons.keys()) | set(subs.keys()))
    if not all_nums:
        return header + "Расписание на этот день пока не заполнено."

    lines = []
    for num in all_nums:
        start_t, end_t = bells.get(num, ("--:--", "--:--"))
        time_str = f"<code>{start_t}–{end_t}</code>"

        if num in subs:
            sub = subs[num]
            if sub["is_cancelled"]:
                lines.append(f"<b>{num}.</b> {time_str} | ❌ <b>УРОК ОТМЕНЁН</b>")
            else:
                subj = html.escape(sub["new_subject"] or "Предмет не указан")
                teacher = f" — {html.escape(sub['new_teacher'])}" if sub["new_teacher"] else ""
                room = f" (каб. {html.escape(sub['new_room'])})" if sub["new_room"] else ""
                lines.append(f"<b>{num}.</b> {time_str} | ⚠️ <b>ЗАМЕНА:</b> {subj}{teacher}{room}")
        else:
            les = base_lessons[num]
            subj = html.escape(les["subject"])
            teacher = f" — {html.escape(les['teacher'])}" if les["teacher"] else ""
            room = f" (каб. {html.escape(les['room'])})" if les["room"] else ""
            lines.append(f"<b>{num}.</b> {time_str} | {subj}{teacher}{room}")

    return header + "\n".join(lines)


async def format_week_schedule(class_id: int, ref_date: date) -> str:
    cls = await db.get_class_by_id(class_id)
    if not cls:
        return "Класс не найден."

    # Начало текущей учебной недели (понедельник)
    monday = ref_date - timedelta(days=ref_date.weekday())
    bells = await db.get_bell_schedule()

    parts = [f"🗓 <b>Расписание на неделю для {html.escape(cls['name'])}</b>\n"]
    for day_num in range(1, 7):
        cur_date = monday + timedelta(days=day_num - 1)
        base_lessons = await db.get_schedule_for_day(class_id, day_num)
        subs = await db.get_substitutions_for_date(class_id, cur_date.isoformat())
        all_nums = sorted(set(base_lessons.keys()) | set(subs.keys()))

        parts.append(f"\n📌 <b>{DAY_NAMES[day_num]} ({cur_date.strftime('%d.%m')})</b>")
        if not all_nums:
            parts.append("<i>Нет уроков</i>")
            continue

        for num in all_nums:
            start_t, _ = bells.get(num, ("--:--", "--:--"))
            if num in subs:
                sub = subs[num]
                if sub["is_cancelled"]:
                    parts.append(f"{num}. ({start_t}) ❌ <b>ОТМЕНА</b>")
                else:
                    subj = html.escape(sub["new_subject"])
                    room = f" [каб. {html.escape(sub['new_room'])}]" if sub["new_room"] else ""
                    parts.append(f"{num}. ({start_t}) ⚠️ <b>ЗАМЕНА:</b> {subj}{room}")
            else:
                les = base_lessons[num]
                subj = html.escape(les["subject"])
                room = f" [каб. {html.escape(les['room'])}]" if les["room"] else ""
                parts.append(f"{num}. ({start_t}) {subj}{room}")

    return "\n".join(parts)
