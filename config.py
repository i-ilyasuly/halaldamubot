import os

# Телеграм
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")

# Гугл Жобасы
PROJECT_ID = os.environ.get("PROJECT_ID", "momyn-t1")
REGION = os.environ.get("REGION", "us-central1")

GEOCODING_API_KEY = os.environ.get("GEOCODING_API_KEY", "")

# Түнгі жаңарту паролі
CRON_SECRET = os.environ.get("CRON_SECRET", "")

# Gemini AI кілті
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# Cloud Storage (Суреттер сақталатын шелек)
BUCKET_NAME = os.environ.get("BUCKET_NAME", "momyn-vision-assets")
SUSPICIOUS_FOLDER = os.environ.get("SUSPICIOUS_FOLDER", "audit_suspicious/")

try:
    ADMIN_TELEGRAM_ID = int(os.environ.get("ADMIN_TELEGRAM_ID", "123456789"))
except ValueError:
    ADMIN_TELEGRAM_ID = 123456789

try:
    SYMBAT_ID = int(os.environ.get("SYMBAT_ID", "1042456426"))
except ValueError:
    SYMBAT_ID = 1042456426

# ── ТОПТАРДЫ БАСҚАРУ ЖӘНЕ ШЕКТЕУ БАПТАУЛАРЫ ─────────────────────────
# Рұқсат етілген топтардың ID тізімі (мысалы: -1001234567890,-1009876543210)
ALLOWED_GROUPS_RAW = os.environ.get("ALLOWED_GROUPS", "")
ALLOWED_GROUPS = []
for x in ALLOWED_GROUPS_RAW.split(","):
    x = x.strip()
    if x:
        try:
            ALLOWED_GROUPS.append(int(x))
        except ValueError:
            pass

# Боттың ресми Telegram username-і (mentions өңдеу үшін)
BOT_USERNAME = os.environ.get("BOT_USERNAME", "halaldamu_bot")

# Боттардың рұқсат етілген логиндері (тест және негізгі бот)
ALLOWED_BOT_USERNAMES = ["halaldamu_bot", "momynaibot"]

_BOT_USERNAME_CACHE = None


def get_bot_username():
    global _BOT_USERNAME_CACHE
    if _BOT_USERNAME_CACHE is not None:
        return _BOT_USERNAME_CACHE

    # Егер орта айнымалысы өзгертілген болса, соны қолданамыз
    env_username = os.environ.get("BOT_USERNAME", "")
    if env_username and env_username != "halaldamu_bot":
        _BOT_USERNAME_CACHE = env_username
        return _BOT_USERNAME_CACHE

    # Telegram API-ден getMe арқылы динамикалық түрде алу әрекеті
    if BOT_TOKEN:
        try:
            import requests
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/getMe"
            resp = requests.get(url, timeout=5).json()
            if resp.get("ok"):
                _BOT_USERNAME_CACHE = resp["result"]["username"]
                print(f"[get_bot_username] Telegram API-ден бот аты анықталды: @{_BOT_USERNAME_CACHE}")
                return _BOT_USERNAME_CACHE
        except Exception as e:
            print(f"[get_bot_username] Бот атын анықтау қатесі: {e}")

    _BOT_USERNAME_CACHE = BOT_USERNAME
    return _BOT_USERNAME_CACHE
