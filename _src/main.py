import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

# 確保可直接匯入同目錄平面化模組
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from sys_config import load_settings, save_settings, load_catalog
from data_templates import ensure_default_data
from ui_app import AIGameApp


def _bootstrap_environment() -> None:
    """啟動前驗證設定檔、模型目錄與預設劇本/PNG角色卡完整性"""
    cfg = load_settings()

    # 確保 Project.Version 標記同步為 v0.2.0
    proj = cfg.setdefault("Project", {})
    if proj.get("Version") != "0.2.0":
        proj["Name"] = proj.get("Name") or "LoreBox"
        proj["Version"] = "0.2.0"
        save_settings(cfg)

    load_catalog()
    ensure_default_data()


def main() -> None:
    try:
        _bootstrap_environment()
    except Exception as e:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("LoreBox 系統啟動失敗", f"初始化設定或預設資料時發生錯誤：\n\n{e}")
        root.destroy()
        sys.exit(1)

    app = AIGameApp()
    app.mainloop()


if __name__ == "__main__":
    main()