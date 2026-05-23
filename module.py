import glob
import os
import re
import subprocess
import time
from datetime import datetime
from urllib.parse import parse_qs, urlparse

import yt_dlp


def write_log(message, log_path):
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
    except Exception as e:
        print(f"Error writing log: {e}")


def compress_video(input_path, output_path, crf_value, log_path):
    try:
        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Input file tidak ditemukan: {input_path}")
        if os.path.getsize(input_path) == 0:
            raise Exception("Input file kosong atau rusak")

        cmd = [
            "ffmpeg", "-i", input_path,
            "-vcodec", "libx264", "-crf", str(crf_value),
            "-preset", "medium",
            "-movflags", "+faststart",
            "-avoid_negative_ts", "make_zero",
            "-y",
            output_path,
        ]
        write_log(f"Menjalankan ffmpeg: {' '.join(cmd)}", log_path)
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)

        if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
            raise Exception("Output file tidak dibuat atau kosong")

        write_log("Kompresi selesai sukses.", log_path)
        return True
    except subprocess.TimeoutExpired:
        write_log("Kompresi timeout (>5 menit)", log_path)
        return False
    except subprocess.CalledProcessError as e:
        error_msg = f"FFmpeg error: {e.stderr if e.stderr else str(e)}"
        write_log(f"Gagal kompresi: {error_msg}", log_path)
        return False
    except Exception as e:
        write_log(f"Gagal kompresi: {str(e)}", log_path)
        return False


def sanitize_filename(filename):
    filename = re.sub(r'[<>:"/\\|?*]', "_", filename)
    filename = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", filename)
    if len(filename) > 200:
        filename = filename[:200] + "..."
    return filename.strip()


def normalize_youtube_url(url: str) -> str:
    url = url.strip()
    if not url:
        return url

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    u = urlparse(url)
    host = (u.netloc or "").lower()
    path = u.path or ""
    qs = parse_qs(u.query or "")

    if "youtube.com" in host and path.startswith("/shorts/"):
        vid = path.split("/shorts/")[1].split("/")[0]
        path = "/watch"
        qs = {"v": [vid]}

    keep_keys = {"v", "list", "t"}
    clean_qs = []
    for key, vals in qs.items():
        if key in keep_keys and vals:
            for val in vals:
                clean_qs.append(f"{key}={val}")

    base = f"{u.scheme or 'https'}://{host}{path}"
    return base + ("?" + "&".join(clean_qs) if clean_qs else "")


def validate_urls(urls):
    valid_urls = []
    invalid_urls = []
    youtube_patterns = [
        r"(?:https?://)?(?:www\.)?youtube\.com/watch\?v=[\w-]+",
        r"(?:https?://)?(?:www\.)?youtube\.com/shorts/[\w-]+",
        r"(?:https?://)?(?:m\.)?youtube\.com/shorts/[\w-]+",
        r"(?:https?://)?youtu\.be/[\w-]+",
        r"(?:https?://)?(?:www\.)?youtube\.com/playlist\?list=[\w-]+",
        r"(?:https?://)?(?:m\.)?youtube\.com/watch\?v=[\w-]+",
    ]

    for url in urls:
        url = url.strip()
        if not url or url.startswith("#") or url.startswith("//"):
            continue
        if any(placeholder in url.lower() for placeholder in ["contoh:", "example", "paste urls"]):
            continue

        normalized_url = normalize_youtube_url(url)
        if not normalized_url.startswith(("http://", "https://")):
            normalized_url = "https://" + normalized_url

        is_valid = any(re.match(pattern, normalized_url, re.IGNORECASE) for pattern in youtube_patterns)
        if is_valid:
            valid_urls.append(normalized_url)
        else:
            invalid_urls.append(url)

    return valid_urls, invalid_urls


def clean_urls(content):
    raw_lines = [line.strip() for line in content.splitlines()]
    cleaned = []
    seen = set()
    for line in raw_lines:
        if not line or line.startswith("#"):
            continue
        normalized = normalize_youtube_url(line)
        if normalized and normalized not in seen:
            seen.add(normalized)
            cleaned.append(normalized)
    return cleaned, len(raw_lines)


def save_failed_urls(failed_urls, batch_folder):
    if not failed_urls:
        return None

    failed_file = os.path.join(batch_folder, "failed_urls.txt")
    try:
        with open(failed_file, "w", encoding="utf-8") as f:
            f.write("# URLs yang gagal diunduh\n")
            f.write(f"# Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            for item in failed_urls:
                f.write(f"{item['url']}\t# Error: {item['error']}\n")
        return failed_file
    except Exception as e:
        print(f"Error saving failed URLs: {e}")
        return None


def save_invalid_urls(invalid_urls, batch_folder, log_path):
    if not invalid_urls:
        return None

    invalid_file = os.path.join(batch_folder, "invalid_urls.txt")
    try:
        with open(invalid_file, "w", encoding="utf-8") as f:
            f.write("# URL tidak valid yang diabaikan\n\n")
            for url in invalid_urls:
                f.write(f"{url}\n")
        return invalid_file
    except Exception as e:
        write_log(f"Error saving invalid URLs: {e}", log_path)
        return None


def build_format_chain(max_height: int) -> list[str]:
    chains = [
        f"bv*[height<={max_height}][vcodec~=avc1]+ba[acodec~=mp4a]/b[height<={max_height}][vcodec~=avc1]",
        f"bv*[height<={max_height}]+ba/b[height<={max_height}]",
        "bv*[vcodec~=avc1]+ba[acodec~=mp4a]/b[vcodec~=avc1]",
        "bv*+ba/best",
    ]
    return [chain.replace(" ", "") for chain in chains]


def log_available_formats(info_dict, log_path):
    try:
        fmts = info_dict.get("formats") or []
        lines = []
        for fmt in fmts:
            itag = fmt.get("format_id")
            note = fmt.get("format_note") or ""
            height = fmt.get("height")
            fps = fmt.get("fps")
            vcodec = fmt.get("vcodec")
            acodec = fmt.get("acodec")
            ext = fmt.get("ext")
            fps_text = f" @{fps}fps" if fps else ""
            lines.append(f"itag={itag} {ext} {height}p{fps_text} v={vcodec} a={acodec} note={note}")
        if lines:
            write_log("Available formats:\n  " + "\n  ".join(lines), log_path)
    except Exception:
        pass


def create_batch(output_folder, resolution, crf, valid_urls, invalid_urls):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    is_single_download = len(valid_urls) == 1
    batch_folder = output_folder if is_single_download else os.path.join(output_folder, f"bulk_download_{timestamp}")
    os.makedirs(batch_folder, exist_ok=True)
    log_filename = f"log_download_single_{timestamp}.txt" if is_single_download else "log_download_bulk.txt"
    log_path = os.path.join(batch_folder, log_filename)

    save_invalid_urls(invalid_urls, batch_folder, log_path)
    mode_label = "single download" if is_single_download else "bulk download"
    write_log(f"Memulai proses {mode_label} untuk {len(valid_urls)} video", log_path)
    write_log(f"Folder output: {batch_folder}", log_path)
    write_log(f"Settings: Resolution={resolution}p, CRF={crf}", log_path)
    if invalid_urls:
        write_log(f"URL tidak valid diabaikan: {len(invalid_urls)}", log_path)

    return batch_folder, log_path


def download_batch(valid_urls, invalid_urls, output_folder, resolution, crf, progress_callback, status_callback, cancel_check):
    batch_folder, log_path = create_batch(output_folder, resolution, crf, valid_urls, invalid_urls)
    is_single_download = len(valid_urls) == 1
    successful_downloads = 0
    failed_downloads = 0
    failed_urls = []
    cancelled = False

    status_callback(f"Memulai download {len(valid_urls)} video ke folder:\n{batch_folder}\n\n")

    for i, clip_url in enumerate(valid_urls, 1):
        if cancel_check():
            cancelled = True
            break

        try:
            status_callback(f"[{i}/{len(valid_urls)}] Mengunduh: {clip_url[:60]}...\n")
            progress_callback(i - 1, len(valid_urls), f"- Downloading {i}")
            write_log(f"Memulai unduhan {i}/{len(valid_urls)}: {clip_url}", log_path)

            downloaded_file = download_single_video(clip_url, i, len(valid_urls), batch_folder, resolution, log_path)
            file_size_mb = os.path.getsize(downloaded_file) / (1024 * 1024)
            if file_size_mb < 0.01:
                raise Exception("File yang diunduh terlalu kecil atau rusak")

            compression_threshold_mb = 5
            should_compress = file_size_mb > compression_threshold_mb

            if should_compress:
                status_callback(f"[{i}/{len(valid_urls)}] Mengompres ({file_size_mb:.1f}MB)...\n")
                progress_callback(i - 0.5, len(valid_urls), f"- Compressing {i}")

                base_name = os.path.splitext(os.path.basename(downloaded_file))[0]
                safe_name = sanitize_filename(base_name)
                compressed_path = os.path.join(batch_folder, f"{safe_name}_compressed.mp4")
                success = compress_video(downloaded_file, compressed_path, crf, log_path)

                if success and os.path.exists(compressed_path):
                    try:
                        os.remove(downloaded_file)
                        compressed_size_mb = os.path.getsize(compressed_path) / (1024 * 1024)
                        successful_downloads += 1
                        status_callback(
                            f"OK [{i}/{len(valid_urls)}] Berhasil - {file_size_mb:.1f}MB -> {compressed_size_mb:.1f}MB\n"
                        )
                        write_log(
                            f"Sukses unduhan dan kompresi {i}/{len(valid_urls)}: {clip_url} "
                            f"({file_size_mb:.1f}MB -> {compressed_size_mb:.1f}MB)",
                            log_path,
                        )
                    except OSError as e:
                        successful_downloads += 1
                        status_callback(f"WARN [{i}/{len(valid_urls)}] Berhasil (tidak dapat menghapus original)\n")
                        write_log(f"Sukses unduhan dan kompresi {i}/{len(valid_urls)}, gagal hapus original: {e}", log_path)
                else:
                    successful_downloads += 1
                    status_callback(f"WARN [{i}/{len(valid_urls)}] Berhasil (kompresi gagal, file asli dipertahankan)\n")
                    write_log(f"Sukses unduhan, gagal kompresi {i}/{len(valid_urls)}: {clip_url}", log_path)
            else:
                successful_downloads += 1
                status_callback(f"OK [{i}/{len(valid_urls)}] Berhasil ({file_size_mb:.1f}MB - tidak dikompres)\n")
                write_log(f"Sukses unduhan {i}/{len(valid_urls)} (skip kompresi): {clip_url}", log_path)

        except Exception as e:
            failed_downloads += 1
            error_details = str(e)[:100]
            failed_urls.append({"url": clip_url, "error": str(e), "index": i})
            status_callback(f"ERR [{i}/{len(valid_urls)}] Gagal: {error_details}\n")
            write_log(f"Gagal unduhan {i}/{len(valid_urls)}: {clip_url} - {str(e)}", log_path)

        progress_callback(i, len(valid_urls), "")
        throttle_downloads(len(valid_urls))

    failed_file = save_failed_urls(failed_urls, batch_folder) if failed_urls else None
    if failed_file:
        write_log(f"URLs gagal disimpan ke: {failed_file}", log_path)

    if cancelled:
        result_msg = (
            "Download dibatalkan!\n"
            f"Berhasil: {successful_downloads}\n"
            f"Gagal: {failed_downloads}\n"
            f"Dibatalkan pada: {successful_downloads + failed_downloads}/{len(valid_urls)}"
        )
        progress_callback(successful_downloads + failed_downloads, len(valid_urls), "- Dibatalkan!")
    else:
        done_label = "Download selesai!" if is_single_download else "Bulk download selesai!"
        result_msg = (
            f"{done_label}\n"
            f"Berhasil: {successful_downloads}\n"
            f"Gagal: {failed_downloads}\n"
            f"Total: {len(valid_urls)}"
        )
        progress_callback(len(valid_urls), len(valid_urls), "- Selesai!")

    if failed_urls:
        result_msg += f"\n\nURL gagal disimpan di:\n{failed_file if failed_file else 'Gagal menyimpan daftar URL gagal'}"

    status_callback(f"\n{result_msg}\n")
    write_log(result_msg, log_path)

    return {
        "cancelled": cancelled,
        "successful_downloads": successful_downloads,
        "failed_downloads": failed_downloads,
        "failed_urls": failed_urls,
        "failed_file": failed_file,
        "batch_folder": batch_folder,
        "log_path": log_path,
        "result_msg": result_msg,
    }


def download_single_video(clip_url, index, total, batch_folder, resolution, log_path):
    output_template = os.path.join(batch_folder, f"%(title)s_{index:04d}.%(ext)s")
    format_strategies = build_format_chain(int(resolution))

    ydl_common_opts = {
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
        "extract_flat": False,
        "writesubtitles": False,
        "writeautomaticsub": False,
        "socket_timeout": 60,
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": 3,
        "source_address": "0.0.0.0",
        "format_sort": ["res:1080", "codec:h264", "acodec:aac", "vext:mp4", "aext:m4a", "br", "filesize"],
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "web"],
                "player_skip": ["configs"],
            }
        },
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119 Safari/537.36",
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        },
        "merge_output_format": "mp4",
        "postprocessor_args": {"ffmpeg": ["-avoid_negative_ts", "make_zero"]},
    }

    download_success = False
    error_msg = ""
    max_attempts = len(format_strategies)

    for attempt, fmt_sel in enumerate(format_strategies, start=1):
        try:
            ydl_opts = dict(ydl_common_opts)
            ydl_opts["format"] = fmt_sel
            write_log(f"Attempt {attempt}/{max_attempts} format: {fmt_sel}", log_path)

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                try:
                    info = ydl.extract_info(clip_url, download=False)
                    if info:
                        availability = info.get("availability") or "unknown"
                        title = info.get("title", "Unknown")[:80]
                        write_log(f"Info: '{title}', availability={availability}", log_path)
                        log_available_formats(info, log_path)
                except Exception as ex_info:
                    write_log(f"Info extraction warning: {ex_info}", log_path)

                ydl.download([clip_url])

            download_success = True
            write_log(f"Download OK with format: {fmt_sel}", log_path)
            break
        except yt_dlp.DownloadError as e:
            error_msg = str(e)
            write_log(f"Attempt {attempt} failed (DownloadError): {error_msg}", log_path)
            if any(word in error_msg.lower() for word in ["private", "deleted", "unavailable", "removed", "copyright"]):
                write_log(f"Tidak di-retry (reason: {error_msg})", log_path)
                break
        except Exception as e:
            error_msg = str(e)
            write_log(f"Attempt {attempt} failed (Exception): {error_msg}", log_path)

        if attempt < max_attempts:
            wait_time = 2 * attempt
            write_log(f"Menunggu {wait_time}s sebelum mencoba format berikutnya...", log_path)
            time.sleep(wait_time)

    if not download_success:
        raise Exception(error_msg or "Gagal memilih format yang tersedia")

    return find_downloaded_file(batch_folder, index)


def find_downloaded_file(batch_folder, index):
    possible_extensions = ["mp4", "mkv", "webm", "avi", "mov"]
    video_files = []
    for ext in possible_extensions:
        pattern = os.path.join(batch_folder, f"*_{index:04d}.{ext}")
        video_files.extend(glob.glob(pattern))

    if not video_files:
        all_files = glob.glob(os.path.join(batch_folder, "*"))
        video_files = [
            path for path in all_files
            if path.endswith((".mp4", ".mkv", ".webm", ".avi", ".mov"))
            and os.path.getctime(path) > time.time() - 120
        ]

    if not video_files:
        raise Exception("Video tidak ditemukan setelah diunduh")

    return max(video_files, key=os.path.getctime)


def throttle_downloads(total_urls):
    if total_urls > 500:
        time.sleep(3)
    elif total_urls > 100:
        time.sleep(2)
    else:
        time.sleep(1)
