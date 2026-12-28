import os
import shutil
import asyncio
import logging
from ytmusicapi import YTMusic
from yt_dlp import YoutubeDL

try:
    import imageio_ffmpeg
except Exception:
    imageio_ffmpeg = None

DOWNLOAD_DIR = os.path.abspath("downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

PROXY_URL = os.getenv("PROXY_URL", "").strip()
ytmusic = YTMusic()


def _resolve_ffmpeg_location() -> str | None:
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    if imageio_ffmpeg is not None:
        try:
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception as e:
            logging.warning(f"imageio_ffmpeg lookup failed: {e}")
    return None


def _prepare_cookiefile() -> str | None:
    secret_cookies = "/etc/secrets/cookies.txt"
    tmp_cookies = "/tmp/cookies.txt"
    if os.path.exists(secret_cookies) and os.path.getsize(secret_cookies) > 0:
        try:
            shutil.copyfile(secret_cookies, tmp_cookies)
            return tmp_cookies
        except Exception as e:
            logging.warning(f"Cookie copy failed: {e}")
    return None


def _base_ydl_opts(output_template: str, use_proxy: bool = True, use_cookies: bool = True) -> dict:
    opts = {
        "outtmpl": output_template,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "nocheckcertificate": True,
        "retries": 3,
        "fragment_retries": 3,
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
    }

    ffmpeg_loc = _resolve_ffmpeg_location()
    if ffmpeg_loc:
        opts["ffmpeg_location"] = ffmpeg_loc

    if use_proxy and PROXY_URL:
        opts["proxy"] = PROXY_URL

    if use_cookies:
        cookie_path = _prepare_cookiefile()
        if cookie_path:
            opts["cookiefile"] = cookie_path

    return opts


def _find_downloaded_audio(base_path: str) -> str | None:
    for ext in (".mp3", ".m4a", ".webm", ".opus", ".ogg", ".wav"):
        candidate = base_path + ext
        if os.path.exists(candidate) and os.path.getsize(candidate) > 0:
            return candidate
    return None


async def search_tracks(query: str, limit: int = 20) -> list[dict]:
    search_query = query.strip()
    if not search_query:
        return []

    def _ytmusic_search():
        try:
            results = ytmusic.search(search_query, filter="songs", limit=limit)
            tracks = []
            for item in results:
                v_id = item.get("videoId")
                if v_id:
                    artists = ", ".join([a["name"] for a in item.get("artists", []) if "name" in a])
                    tracks.append({
                        "id": v_id,
                        "title": item.get("title", "Unknown Track"),
                        "duration": item.get("duration", "0:00"),
                        "uploader": artists or "YouTube Music",
                    })
            return tracks
        except Exception as e:
            logging.error(f"YTMusic search error: {e}")
            return []

    return await asyncio.to_thread(_ytmusic_search)


async def download_audio_by_id(
    video_id_or_url: str, track_title: str = None, *args, **kwargs
) -> tuple[str | None, str, str | None]:
    youtube_id = str(video_id_or_url).strip()
    if "v=" in youtube_id:
        youtube_id = youtube_id.split("v=")[1].split("&")[0]
    elif "youtu.be/" in youtube_id:
        youtube_id = youtube_id.split("youtu.be/")[1].split("?")[0]

    video_url = f"https://www.youtube.com/watch?v={youtube_id}"
    base_output = os.path.join(DOWNLOAD_DIR, youtube_id)
    output_template = f"{base_output}.%(ext)s"
    expected_mp3_path = f"{base_output}.mp3"

    if os.path.exists(expected_mp3_path) and os.path.getsize(expected_mp3_path) > 0:
        return expected_mp3_path, track_title or "Audio Track", None

    attempts = [
        (True, True, "bestaudio[ext=m4a]/bestaudio/best"),
        (True, False, "bestaudio/best"),
        (False, True, "bestaudio/best"),
        (False, False, "best"),
    ]

    def _yt_dlp_download():
        title = track_title or "Audio Track"
        last_error = None

        for use_proxy, use_cookies, fmt in attempts:
            if use_proxy and not PROXY_URL:
                continue

            ydl_opts = _base_ydl_opts(
                output_template=output_template,
                use_proxy=use_proxy,
                use_cookies=use_cookies,
            )
            ydl_opts["format"] = fmt
            if _resolve_ffmpeg_location():
                ydl_opts["postprocessors"] = [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }]

            try:
                with YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(video_url, download=True)
                    title = info.get("title") or title
                found = _find_downloaded_audio(base_output)
                if found:
                    return found, title, None
            except Exception as e:
                last_error = str(e)
                logging.error(
                    f"yt-dlp download error (proxy={use_proxy}, cookies={use_cookies}, fmt={fmt}): {e}"
                )

        return None, title, last_error

    file_path, title, err = await asyncio.to_thread(_yt_dlp_download)
    if file_path and os.path.exists(file_path):
        return file_path, title, None

    return None, title, err


async def download_media(url: str) -> dict:
    output_template = os.path.join(DOWNLOAD_DIR, "%(id)s.%(ext)s")
    attempts = [
        (True, True, "best[ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best"),
        (True, False, "best[ext=mp4]/best"),
        (False, True, "best[ext=mp4]/best"),
    ]

    def _download():
        last_error = None
        for use_proxy, use_cookies, fmt in attempts:
            if use_proxy and not PROXY_URL:
                continue

            ydl_opts = _base_ydl_opts(
                output_template=output_template,
                use_proxy=use_proxy,
                use_cookies=use_cookies,
            )
            ydl_opts.update({
                "format": fmt,
                "merge_output_format": "mp4",
            })

            try:
                with YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                    filename = ydl.prepare_filename(info)
                    if not os.path.exists(filename):
                        mp4_path = os.path.splitext(filename)[0] + ".mp4"
                        if os.path.exists(mp4_path):
                            filename = mp4_path
                    if os.path.exists(filename) and os.path.getsize(filename) > 0:
                        return {
                            "file_path": filename,
                            "title": info.get("title", "Video"),
                            "id": info.get("id"),
                            "error": None,
                        }
            except Exception as e:
                last_error = str(e)
                logging.error(
                    f"download_media error (proxy={use_proxy}, cookies={use_cookies}): {e}"
                )

        return {"file_path": None, "title": "Video", "id": None, "error": last_error}

    return await asyncio.to_thread(_download)
