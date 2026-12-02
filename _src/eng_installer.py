import re
import json
import shutil
import zipfile
import threading
import urllib.request
from datetime import datetime
from typing import Callable

from sys_config import BIN_DIR, LLAMA_DIR, load_settings, save_settings
from sys_net import resumable_download
from eng_server import stop_llama_server


def download_and_install_llama(
    backend: str,
    on_progress: Callable[[int, int, float], None] | None = None,
    on_status: Callable[[str], None] | None = None,
    cancel_event: threading.Event | None = None
) -> tuple[bool, str]:
    def emit(msg: str) -> None:
        if on_status:
            on_status(msg)

    emit("正在向 GitHub 查詢最新的 llama.cpp 正式版本...")
    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=15",
            headers={"User-Agent": "AI-Game-Launcher/3.0"}
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            releases = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return False, f"查詢 GitHub Release 失敗：{e}"

    target_rel = None
    for rel in releases:
        if not rel.get("draft") and any(re.search(r"bin-win-.*-x64\.zip$", a["name"]) for a in rel.get("assets", [])):
            target_rel = rel
            break

    if not target_rel:
        return False, "找不到包含 Windows 預編譯執行檔的正式版本。"

    tag = target_rel["tag_name"]
    emit(f"鎖定最新版本：{tag}")

    patterns = {
        "CUDA13": r"bin-win-cuda-13\.[0-9]+-x64\.zip$",
        "CUDA12": r"bin-win-cuda-12\.[0-9]+-x64\.zip$",
        "Vulkan": r"bin-win-vulkan-x64\.zip$",
        "CPU":    r"bin-win-cpu-x64\.zip$",
    }
    main_asset = next(
        (a for a in target_rel["assets"] if re.search(patterns[backend], a["name"]) and not a["name"].startswith("cudart-")),
        None
    )
    if not main_asset:
        return False, f"在 {tag} 中找不到符合 {backend} 的主程式壓縮包。"

    cache_dir = BIN_DIR / "_cache"
    cache_dir.mkdir(exist_ok=True)
    main_zip = cache_dir / main_asset["name"]

    ok, msg = resumable_download(
        main_asset["browser_download_url"], main_zip, main_asset["name"],
        on_progress=on_progress, on_status=on_status, cancel_event=cancel_event
    )
    if not ok:
        return False, msg

    cuda_zip = None
    if backend in ("CUDA13", "CUDA12"):
        c_pat = (
            r"cudart-llama-bin-win-cuda-13\.[0-9]+-x64\.zip$"
            if backend == "CUDA13"
            else r"cudart-llama-bin-win-cuda-12\.[0-9]+-x64\.zip$"
        )
        c_asset = next((a for a in target_rel["assets"] if re.search(c_pat, a["name"])), None)
        if c_asset:
            cuda_zip = cache_dir / c_asset["name"]
            ok, msg = resumable_download(
                c_asset["browser_download_url"], cuda_zip, c_asset["name"],
                on_progress=on_progress, on_status=on_status, cancel_event=cancel_event
            )
            if not ok:
                return False, msg

    tmp_dir = cache_dir / "llama_extract_tmp"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True)

    try:
        emit("正在驗證並解壓縮檔案...")
        with zipfile.ZipFile(main_zip, "r") as zf:
            zf.extractall(tmp_dir)
        if cuda_zip and cuda_zip.exists():
            with zipfile.ZipFile(cuda_zip, "r") as zf:
                zf.extractall(tmp_dir)

        if not (tmp_dir / "llama-server.exe").exists():
            raise RuntimeError("解壓縮內容缺少 llama-server.exe")

        stop_llama_server()
        if LLAMA_DIR.exists():
            shutil.rmtree(LLAMA_DIR)
        shutil.move(str(tmp_dir), str(LLAMA_DIR))
        shutil.rmtree(cache_dir, ignore_errors=True)

        cfg = load_settings()
        cfg["LlamaCpp"]["CurrentVersion"] = tag
        cfg["LlamaCpp"]["Backend"] = backend
        cfg["LlamaCpp"]["LastUpdated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_settings(cfg)
        return True, f"llama.cpp ({tag} - {backend}) 安裝完成！"
    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return False, f"安裝失敗：{e}"