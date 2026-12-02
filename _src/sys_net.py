import time
import threading
import urllib.request
import urllib.error
from pathlib import Path
from typing import Callable


def resumable_download(
    url: str,
    dest_path: Path,
    display_name: str = "",
    on_progress: Callable[[int, int, float], None] | None = None,
    on_status: Callable[[str], None] | None = None,
    cancel_event: threading.Event | None = None
) -> tuple[bool, str]:
    """支援斷線續傳的下載器，回傳 (是否成功, 狀態訊息)"""
    if not display_name:
        display_name = dest_path.name

    def emit(msg: str) -> None:
        if on_status:
            on_status(msg)

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = Path(str(dest_path) + ".part")
    existing = part_path.stat().st_size if part_path.exists() else 0

    req = urllib.request.Request(url, headers={"User-Agent": "AI-Game-Launcher/3.0"})
    if existing > 0:
        req.add_header("Range", f"bytes={existing}-")
        emit(f"從 {existing / 1048576:.2f} MB 處續傳：{display_name}")
    else:
        emit(f"開始下載：{display_name}")

    try:
        resp = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code == 416 and part_path.exists():
            if dest_path.exists():
                dest_path.unlink()
            part_path.rename(dest_path)
            return True, f"檔案已完整存在：{display_name}"
        return False, f"下載失敗 (HTTP {e.code} {e.reason})"
    except Exception as e:
        return False, f"連線錯誤：{e}"

    status = getattr(resp, "status", 200)
    is_resuming = (status == 206)
    if existing > 0 and not is_resuming:
        emit("伺服器不支援續傳，重新下載...")
        existing = 0

    content_len = resp.headers.get("Content-Length")
    total_bytes = (existing + int(content_len)) if content_len else -1
    mode = "ab" if (is_resuming and existing > 0) else "wb"

    downloaded = existing
    last_time = time.time()
    last_bytes = downloaded

    try:
        with resp, open(part_path, mode) as f:
            while True:
                if cancel_event and cancel_event.is_set():
                    return False, "使用者已取消下載（已保留 .part 續傳檔）"

                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)

                now = time.time()
                if now - last_time >= 0.2:
                    speed = ((downloaded - last_bytes) / 1048576) / max(0.001, now - last_time)
                    if on_progress:
                        on_progress(downloaded, total_bytes, speed)
                    last_time = now
                    last_bytes = downloaded

        if on_progress:
            on_progress(downloaded, total_bytes, 0.0)

        if total_bytes > 0 and downloaded < total_bytes:
            return False, f"連線中斷 ({downloaded}/{total_bytes} bytes)，下次可續傳。"

        if dest_path.exists():
            dest_path.unlink()
        part_path.rename(dest_path)
        return True, f"下載完成：{display_name}"
    except Exception as e:
        return False, f"傳輸中斷：{e}（已保留 .part 進度檔）"