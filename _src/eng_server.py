import os
import time
import atexit
import subprocess
import urllib.request
from typing import Callable

from sys_config import (
    LLAMA_SERVER, MODELS_DIR,
    load_settings, save_settings, load_catalog, get_active_profile
)

_SERVER_PROC: subprocess.Popen | None = None


def is_server_running() -> bool:
    global _SERVER_PROC
    if _SERVER_PROC is not None and _SERVER_PROC.poll() is None:
        return True
    cfg = load_settings()
    port = cfg.get("LlamaCpp", {}).get("Port", 8080)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.5) as r:
            return r.status == 200
    except Exception:
        return False


def stop_llama_server() -> tuple[bool, str]:
    global _SERVER_PROC
    if _SERVER_PROC is not None:
        if _SERVER_PROC.poll() is None:
            _SERVER_PROC.terminate()
            try:
                _SERVER_PROC.wait(timeout=3)
            except subprocess.TimeoutExpired:
                _SERVER_PROC.kill()
        _SERVER_PROC = None
        return True, "已關閉背景運行的 llama-server 並釋放記憶體。"
    return False, "目前沒有由本程式啟動的 llama-server 行程。"


atexit.register(stop_llama_server)


def get_engine_status() -> str:
    cfg = load_settings().get("LlamaCpp", {})
    ver = cfg.get("CurrentVersion", "未安裝")
    backend = cfg.get("Backend", "CUDA12")
    port = cfg.get("Port", 8080)
    if LLAMA_SERVER.exists():
        state = f"運行中 (Port {port})" if is_server_running() else "已就緒 (待機)"
        return f"引擎: {ver} ({backend}) | {state}"
    return "引擎: 尚未安裝"


def get_model_status() -> str:
    cfg = load_settings()
    catalog = load_catalog()
    _, prof = get_active_profile(cfg, catalog)
    active = cfg.get("ModelConfig", {}).get("ActiveModel", "")
    if not active:
        m_str = "尚未選擇"
    elif (MODELS_DIR / active).exists():
        m_str = active
    else:
        m_str = f"{active} (檔案遺失)"
    return f"模型: {m_str} | 配置: {prof['name']}"


def ensure_llama_server_ready(on_status: Callable[[str], None] | None = None) -> tuple[bool, str]:
    """確保推論伺服器已啟動且健康就緒（適合在背景執行緒呼叫）"""
    global _SERVER_PROC

    def emit(msg: str) -> None:
        if on_status:
            on_status(msg)

    if not LLAMA_SERVER.exists():
        return False, "尚未安裝 llama.cpp 引擎，請先開啟「系統與模型管理」進行安裝。"

    cfg = load_settings()
    llama_cfg = cfg.get("LlamaCpp", {})
    port = llama_cfg.get("Port", 8080)

    if is_server_running():
        return True, "推論伺服器已在運行中。"

    models = sorted(MODELS_DIR.glob("*.gguf"))
    if not models:
        return False, "找不到任何 .gguf 模型，請先至「系統與模型管理」下載模型。"

    active_name = cfg.get("ModelConfig", {}).get("ActiveModel", "")
    target_model = MODELS_DIR / active_name if active_name else None
    if not target_model or not target_model.exists():
        target_model = models[0]
        cfg["ModelConfig"]["ActiveModel"] = target_model.name
        save_settings(cfg)

    catalog = load_catalog()
    _, prof = get_active_profile(cfg, catalog)
    backend = llama_cfg.get("Backend", "CUDA12")
    ngl = 0 if backend == "CPU" else prof["gpu_layers"]

    cfg["LlamaCpp"]["ContextSize"] = prof["ctx_size"]
    cfg["LlamaCpp"]["GpuLayers"] = ngl
    save_settings(cfg)

    cmd = [
        str(LLAMA_SERVER),
        "-m", str(target_model),
        "--host", "127.0.0.1",
        "--port", str(port),
        "-c", str(prof["ctx_size"]),
        "-ngl", str(ngl),
    ] + [str(a) for a in prof.get("extra_args", [])]

    if llama_cfg.get("DisableThinking", True):
        cmd.extend(["--reasoning-budget", "0"])

    emit(f"正在載入模型 ({target_model.name})...")
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    _SERVER_PROC = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=creation_flags
    )

    health_url = f"http://127.0.0.1:{port}/health"
    for i in range(120):
        if _SERVER_PROC.poll() is not None:
            err_out = ""
            if _SERVER_PROC.stderr:
                err_out = _SERVER_PROC.stderr.read().decode("utf-8", errors="ignore").strip()[-300:]
            _SERVER_PROC = None
            return False, f"llama-server 意外終止（可能是記憶體不足或後端不相容）：{err_out}"
        try:
            with urllib.request.urlopen(health_url, timeout=0.5) as r:
                if r.status == 200:
                    return True, "模型載入完成，推論伺服器已就緒！"
        except Exception:
            pass
        emit(f"正在將模型載入記憶體... ({i * 0.5:.1f}s)")
        time.sleep(0.5)

    return False, "等待模型載入超時。"