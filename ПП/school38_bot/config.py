import os
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_KEY = os.getenv("ADMIN_KEY", "admin123")
DB_PATH = os.getenv("DB_PATH", "school38.db")
TIMEZONE = ZoneInfo(os.getenv("TIMEZONE", "Europe/Moscow"))

if not BOT_TOKEN:
    raise ValueError("Не задан BOT_TOKEN в файле .env")