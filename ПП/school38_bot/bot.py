import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import BOT_TOKEN, TIMEZONE
from database.db import init_db
from handlers import admin, student
from services.notifier import check_upcoming_substitutions


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    await init_db()

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    # Подключаем роутеры (admin первым, чтобы его команды/состояния обрабатывались в приоритете)
    dp.include_router(admin.router)
    dp.include_router(student.router)

    # Запуск фонового планировщика проверки замен за 2 часа до урока
    scheduler = AsyncIOScheduler(timezone=TIMEZONE)
    scheduler.add_job(
        check_upcoming_substitutions,
        trigger="interval",
        minutes=1,
        args=[bot],
    )
    scheduler.start()

    logging.info("Бот Школы №38 запущен...")
    try:
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
