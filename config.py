import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PROXY_URL = os.getenv("PROXY_URL", "").strip()

DOWNLOADS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN topilmadi! Railway'da Variables bo'limiga BOT_TOKEN qo'shing "
        "yoki lokal ishga tushirishda muhit o'zgaruvchisi sifatida bering."
    )
