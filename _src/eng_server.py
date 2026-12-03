import os
import time
import atexit
import subprocess
import urllib.request
from typing import Callable

from sys_config import (
    LLAMA_SERVER, MODELS_DIR, DEFAULT_HARDWARE_CUSTOM,
    load_settings, save_settings, load_catalog,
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


def _resolve_hw_display_label(cfg: dict) -> str:
    """組合目前 HardwareCustom 與預設範本對應狀態的簡潔描述"""
    hw = cfg.get("HardwareCustom", DEFAULT_HARDWARE_CUSTOM)
    backend = cfg.get("LlamaCpp", {}).get("Backend", "CUDA12")
    ctx = int(hw.get("ctx_size", 8192))
    ngl = 0 if backend == "CPU" else int(hw.get("gpu_layers", 99))
    kv = str(hw.get("kv_cache_quant", "q8_0") or "none")
    fa_str = "FA" if (hw.get("flash_attn", True) and backend != "CPU") else "NoFA"

    prof_key = cfg.get("ModelConfig", {}).get("HardwareProfile", "custom")
    profiles = load_catalog().get("HardwareProfiles", {})
    if prof_key in profiles:
        prof_name = profiles[prof_key].get("name", prof_key).split(" ")[0]
        tag = f"範本:{prof_name}"
    else:
        tag = "自訂配置"

    return f"{tag} (ctx:{ctx}, ngl:{ngl}, kv:{kv}, {fa_str})"


def get_model_status() -> str:
    cfg = load_settings()
    active = cfg.get("ModelConfig", {}).get("ActiveModel", "")
    if not active:
        m_str = "尚未選擇"
    elif (MODELS_DIR / active).exists():
        m_str = active
    else:
        m_str = f"{active} (檔案遺失)"
    hw_str = _resolve_hw_display_label(cfg)
    return f"模型: {m_str} | {hw_str}"


def ensure_llama_server_ready(on_status: Callable[[str], None] | None = None) -> tuple[bool, str]:
    """確保推論伺服器已啟動且健康就緒（直接讀取 settings.json -> HardwareCustom 組裝 CLI 參數）"""
    global _SERVER_PROC

    def emit(msg: str) -> None:
        if on_status:
            on_status(msg)

    if not LLAMA_SERVER.exists():
        return False, "尚未安裝 llama.cpp 引擎，請先開啟「環境設定」進行安裝。"

    cfg = load_settings()
    llama_cfg = cfg.get("LlamaCpp", {})
    port = int(llama_cfg.get("Port", 8080))

    if is_server_running():
        return True, "推論伺服器已在運行中。"

    models = sorted(MODELS_DIR.glob("*.gguf"))
    if not models:
        return False, "找不到任何 .gguf 模型，請先至「環境設定」下載或放入模型。"

    active_name = cfg.get("ModelConfig", {}).get("ActiveModel", "")
    target_model = MODELS_DIR / active_name if active_name else None
    if not target_model or not target_model.exists():
        target_model = models[0]
        cfg["ModelConfig"]["ActiveModel"] = target_model.name
        save_settings(cfg)

    hw = cfg.get("HardwareCustom", DEFAULT_HARDWARE_CUSTOM)
    backend = llama_cfg.get("Backend", "CUDA12")

    ctx_size = int(hw.get("ctx_size", 8192))
    ngl = 0 if backend == "CPU" else int(hw.get("gpu_layers", 99))
    batch_size = int(hw.get("batch_size", 1024))
    ubatch_size = int(hw.get("ubatch_size", 256))
    flash_attn = bool(hw.get("flash_attn", True)) and (backend != "CPU")
    kv_cache_quant = str(hw.get("kv_cache_quant", "none") or "none").strip()

    # 同步寫回 LlamaCpp 運行快照欄位供外部參考
    cfg["LlamaCpp"]["ContextSize"] = ctx_size
    cfg["LlamaCpp"]["GpuLayers"] = ngl
    save_settings(cfg)

    cmd = [
        str(LLAMA_SERVER),
        "-m", str(target_model),
        "--host", "127.0.0.1",
        "--port", str(port),
        "-c", str(ctx_size),
        "-ngl", str(ngl),
        "-b", str(batch_size),
        "-ub", str(ubatch_size),
    ]

    if flash_attn:
        cmd.extend(["-fa", "on"])

    if kv_cache_quant in ("q8_0", "q4_0"):
        cmd.extend(["-ctk", kv_cache_quant, "-ctv", kv_cache_quant])

    if llama_cfg.get("DisableThinking", True):
        cmd.extend(["--reasoning-budget", "0"])

    emit(f"正在載入模型 ({target_model.name})...")
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    _SERVER_PROC = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=creation_flags,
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