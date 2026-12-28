import os
import shutil
import asyncio
import logging
from ytmusicapi import YTMusic
from yt_dlp import YoutubeDL

DOWNLOAD_DIR = os.path.abspath("downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

PROXY_URL = os.getenv("PROXY_URL", "").strip()
ytmusic = YTMusic()


def _base_ydl_opts(output_template: str) -> dict:
    opts = {
        "outtmpl": output_template,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "nocheckcertificate": True,
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
    }

    if PROXY_URL:
        opts["proxy"] = PROXY_URL

    secret_cookies = "/etc/secrets/cookies.txt"
    tmp_cookies = "/tmp/cookies.txt"
    if os.path.exists(secret_cookies):
        try:
            shutil.copyfile(secret_cookies, tmp_cookies)
            opts["cookiefile"] = tmp_cookies
        except Exception as e:
            logging.warning(f"Cookie copy failed: {e}")

    return opts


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
    youtube_id = str(video_id_or_url)
    if "v=" in youtube_id:
        youtube_id = youtube_id.split("v=")[1].split("&")[0]

    video_url = f"https://www.youtube.com/watch?v={youtube_id}"
    output_template = os.path.join(DOWNLOAD_DIR, f"{youtube_id}.%(ext)s")
    expected_mp3_path = os.path.join(DOWNLOAD_DIR, f"{youtube_id}.mp3")

    if os.path.exists(expected_mp3_path):
        return expected_mp3_path, track_title or "Audio Track", None

    ydl_opts = _base_ydl_opts(output_template)
    ydl_opts.update({
        "format": "bestaudio/best",
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
    })

    def _yt_dlp_download():
        try:
            with YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=True)
                title = info.get("title", track_title or "Audio Track")
                return expected_mp3_path, title
        except Exception as e:
            logging.error(f"yt-dlp download error: {e}")
            return None, track_title or "Audio Track"

    file_path, title = await asyncio.to_thread(_yt_dlp_download)
    if file_path and os.path.exists(file_path):
        return file_path, title, None

    return None, title, None


async def download_media(url: str) -> dict:
    output_template = os.path.join(DOWNLOAD_DIR, "%(id)s.%(ext)s")
    ydl_opts = _base_ydl_opts(output_template)
    ydl_opts.update({
        "format": "best[ext=mp4]/best",
        "merge_output_format": "mp4",
    })

    def _download():
        try:
            with YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                filename = ydl.prepare_filename(info)
                if not os.path.exists(filename):
                    mp4_path = os.path.splitext(filename)[0] + ".mp4"
                    if os.path.exists(mp4_path):
                        filename = mp4_path
                return {
                    "file_path": filename if os.path.exists(filename) else None,
                    "title": info.get("title", "Video"),
                    "id": info.get("id"),
                }
        except Exception as e:
            logging.error(f"download_media error: {e}")
            return {"file_path": None, "title": "Video", "id": None}

    return await asyncio.to_thread(_download)
