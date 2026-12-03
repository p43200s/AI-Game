import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

# 確保可直接匯入同目錄平面化模組
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sys_config import load_settings, load_catalog
from data_templates import ensure_default_data
from ui_app import AIGameApp


def main() -> None:
    try:
        load_settings()
        load_catalog()
        ensure_default_data()
    except Exception as e:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("系統啟動失敗", str(e))
        sys.exit(1)

    app = AIGameApp()
    app.mainloop()


if __name__ == "__main__":
    main()