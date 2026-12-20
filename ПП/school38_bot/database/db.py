from datetime import datetime
import aiosqlite
from config import DB_PATH, TIMEZONE

DEFAULT_BELLS = [
    (1, "08:30", "09:15"),
    (2, "09:25", "10:10"),
    (3, "10:25", "11:10"),
    (4, "11:25", "12:10"),
    (5, "12:25", "13:10"),
    (6, "13:20", "14:05"),
    (7, "14:15", "15:00"),
    (8, "15:10", "15:55"),
]

DEFAULT_CLASSES = ["5А", "5Б", "6А", "7А", "8А", "9А", "9Б", "10А", "11А"]


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON;")

        await db.execute("""
            CREATE TABLE IF NOT EXISTS classes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            );
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                telegram_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL DEFAULT '',
                role TEXT NOT NULL DEFAULT 'student',
                class_id INTEGER REFERENCES classes(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL
            );
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS bell_schedule (
                lesson_number INTEGER PRIMARY KEY,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL
            );
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
                day_of_week INTEGER NOT NULL,
                lesson_number INTEGER NOT NULL,
                subject TEXT NOT NULL,
                teacher TEXT NOT NULL DEFAULT '',
                room TEXT NOT NULL DEFAULT '',
                UNIQUE(class_id, day_of_week, lesson_number)
            );
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS substitutions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
                date TEXT NOT NULL,
                lesson_number INTEGER NOT NULL,
                new_subject TEXT NOT NULL DEFAULT '',
                new_teacher TEXT NOT NULL DEFAULT '',
                new_room TEXT NOT NULL DEFAULT '',
                is_cancelled INTEGER NOT NULL DEFAULT 0,
                notified_2h INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                UNIQUE(class_id, date, lesson_number)
            );
        """)

        # Начальное заполнение звонков
        cur = await db.execute("SELECT COUNT(*) FROM bell_schedule;")
        count = (await cur.fetchone())[0]
        if count == 0:
            await db.executemany(
                "INSERT INTO bell_schedule (lesson_number, start_time, end_time) VALUES (?, ?, ?);",
                DEFAULT_BELLS,
            )

        # Начальное заполнение классов
        cur = await db.execute("SELECT COUNT(*) FROM classes;")
        cls_count = (await cur.fetchone())[0]
        if cls_count == 0:
            await db.executemany(
                "INSERT INTO classes (name) VALUES (?);",
                [(c,) for c in DEFAULT_CLASSES],
            )

        await db.commit()


# --- Пользователи ---

async def get_user(telegram_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE telegram_id = ?;", (telegram_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def upsert_user(telegram_id: int, full_name: str) -> None:
    now_str = datetime.now(TIMEZONE).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO users (telegram_id, full_name, role, created_at)
            VALUES (?, ?, 'student', ?)
            ON CONFLICT(telegram_id) DO UPDATE SET full_name = excluded.full_name;
        """, (telegram_id, full_name, now_str))
        await db.commit()


async def set_user_class(telegram_id: int, class_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET class_id = ? WHERE telegram_id = ?;",
            (class_id, telegram_id),
        )
        await db.commit()


async def set_user_admin(telegram_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET role = 'admin' WHERE telegram_id = ?;",
            (telegram_id,),
        )
        await db.commit()


async def get_students_by_class(class_id: int) -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT telegram_id FROM users WHERE class_id = ?;",
            (class_id,),
        )
        rows = await cur.fetchall()
        return [r[0] for r in rows]


# --- Классы ---

async def get_all_classes() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM classes ORDER BY name;")
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def get_class_by_id(class_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM classes WHERE id = ?;", (class_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def get_or_create_class(name: str) -> int:
    clean_name = name.strip().upper()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT id FROM classes WHERE UPPER(name) = ?;", (clean_name,))
        row = await cur.fetchone()
        if row:
            return row[0]
        cur = await db.execute("INSERT INTO classes (name) VALUES (?);", (clean_name,))
        await db.commit()
        return cur.lastrowid


# --- Звонки ---

async def get_bell_schedule() -> dict[int, tuple[str, str]]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT lesson_number, start_time, end_time FROM bell_schedule;")
        rows = await cur.fetchall()
        return {r[0]: (r[1], r[2]) for r in rows}


# --- Основное расписание ---

async def get_schedule_for_day(class_id: int, day_of_week: int) -> dict[int, dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("""
            SELECT * FROM schedules
            WHERE class_id = ? AND day_of_week = ?
            ORDER BY lesson_number;
        """, (class_id, day_of_week))
        rows = await cur.fetchall()
        return {r["lesson_number"]: dict(r) for r in rows}


async def upsert_lesson(
    class_id: int,
    day_of_week: int,
    lesson_number: int,
    subject: str,
    teacher: str = "",
    room: str = "",
) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO schedules (class_id, day_of_week, lesson_number, subject, teacher, room)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(class_id, day_of_week, lesson_number)
            DO UPDATE SET
                subject = excluded.subject,
                teacher = excluded.teacher,
                room = excluded.room;
        """, (class_id, day_of_week, lesson_number, subject, teacher, room))
        await db.commit()


async def delete_lesson(class_id: int, day_of_week: int, lesson_number: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            DELETE FROM schedules
            WHERE class_id = ? AND day_of_week = ? AND lesson_number = ?;
        """, (class_id, day_of_week, lesson_number))
        await db.commit()


async def get_export_rows(class_id: int | None = None) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if class_id is not None:
            cur = await db.execute("""
                SELECT c.name AS class_name, s.day_of_week, s.lesson_number,
                       s.subject, s.teacher, s.room
                FROM schedules s
                JOIN classes c ON c.id = s.class_id
                WHERE s.class_id = ?
                ORDER BY c.name, s.day_of_week, s.lesson_number;
            """, (class_id,))
        else:
            cur = await db.execute("""
                SELECT c.name AS class_name, s.day_of_week, s.lesson_number,
                       s.subject, s.teacher, s.room
                FROM schedules s
                JOIN classes c ON c.id = s.class_id
                ORDER BY c.name, s.day_of_week, s.lesson_number;
            """)
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


# --- Замены ---

async def get_substitutions_for_date(class_id: int, date_iso: str) -> dict[int, dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("""
            SELECT * FROM substitutions
            WHERE class_id = ? AND date = ?
            ORDER BY lesson_number;
        """, (class_id, date_iso))
        rows = await cur.fetchall()
        return {r["lesson_number"]: dict(r) for r in rows}


async def upsert_substitution(
    class_id: int,
    date_iso: str,
    lesson_number: int,
    new_subject: str = "",
    new_teacher: str = "",
    new_room: str = "",
    is_cancelled: bool = False,
) -> None:
    now_str = datetime.now(TIMEZONE).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO substitutions (
                class_id, date, lesson_number,
                new_subject, new_teacher, new_room,
                is_cancelled, notified_2h, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            ON CONFLICT(class_id, date, lesson_number)
            DO UPDATE SET
                new_subject = excluded.new_subject,
                new_teacher = excluded.new_teacher,
                new_room = excluded.new_room,
                is_cancelled = excluded.is_cancelled,
                notified_2h = 0,
                created_at = excluded.created_at;
        """, (
            class_id, date_iso, lesson_number,
            new_subject, new_teacher, new_room,
            1 if is_cancelled else 0, now_str,
        ))
        await db.commit()


async def get_pending_2h_substitutions(dates: list[str]) -> list[dict]:
    placeholders = ",".join("?" for _ in dates)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(f"""
            SELECT s.*, c.name AS class_name
            FROM substitutions s
            JOIN classes c ON c.id = s.class_id
            WHERE s.notified_2h = 0 AND s.date IN ({placeholders});
        """, dates)
        rows = await cur.fetchall()
        return [dict(r) for r in rows]


async def mark_substitution_notified(sub_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE substitutions SET notified_2h = 1 WHERE id = ?;", (sub_id,))
        await db.commit()
