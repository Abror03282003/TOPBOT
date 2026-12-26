import os
import shutil
import asyncio
import logging

# 1. FFmpeg va FFprobe yo'llarini aniqlash va PATH ga qo'shish
ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg"
ffmpeg_dir = None

if os.path.exists(ffmpeg_bin):
    ffmpeg_dir = os.path.dirname(ffmpeg_bin)
else:
    try:
        import imageio_ffmpeg
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        ffmpeg_dir = os.path.dirname(ffmpeg_bin)
    except Exception:
        pass

if ffmpeg_dir:
    os.environ["PATH"] += os.pathsep + ffmpeg_dir

# 2. Pydub sozlamalariga FFmpeg va FFprobe ni to'g'ridan-to'g'ri biriktirish
try:
    from pydub import AudioSegment
    if ffmpeg_bin:
        AudioSegment.converter = ffmpeg_bin
        ffprobe_bin = os.path.join(ffmpeg_dir, "ffprobe") if ffmpeg_dir else "ffprobe"
        AudioSegment.ffprobe = ffprobe_bin if os.path.exists(ffprobe_bin) else ffmpeg_bin
except Exception:
    pass

# 3. Qolgan kutubxona va modullarni import qilish
from youtube_downloader import download_youtube_audio
from aiogram import Bot, Dispatcher
from aiohttp import web
from database import init_db
from handlers import start, download, admin, referral, shazam  # <-- shazam qo'shildi

BOT_TOKEN = os.environ.get("BOT_TOKEN")

# ESLATMA: YOUTUBE_COOKIES bu yerda EMAS, services/downloader.py'da
# o'qiladi va tekshiriladi (Netscape format validatsiyasi bilan).
# Bu yerda avval qo'shimcha, boshqa joyga cookies.txt yozadigan va
# hech qayerda ishlatilmaydigan chalkash kod bor edi — olib tashlandi.

async def start_web_server():
    # Render Web Service ochiq port talab qiladi
    app = web.Application()

    async def health(request):
        return web.Response(text="OK")

    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 10000))).start()


async def main():
    logging.basicConfig(level=logging.INFO)

    # Ma'lumotlar bazasini asinxron ishga tushirish
    await init_db()
    await start_web_server()

    # PO Token / JS Challenge provider'lar haqiqatda ishlayaptimi — buni
    # fon rejimida (botni bloklamasdan) tekshirib, loglarga chiqaramiz.

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()

    # Telegram serveridagi eski kutilayotgan konfliktlarni tozalash
    await bot.delete_webhook(drop_pending_updates=True)

    # Routerlarni ulash
    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(referral.router)
    dp.include_router(shazam.router)   # <-- Shazam routeri ulindi
    dp.include_router(download.router)

    logging.info("Bot muvaffaqiyatli ishga tushdi!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
