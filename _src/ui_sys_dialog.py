import threading
from tkinter import messagebox
from typing import Callable
import customtkinter as ctk

from eng_server import get_engine_status, get_model_status
from ui_theme import make_font, register_font_listener, unregister_font_listener
from ui_sys_engine import EngineManagerTab
from ui_sys_models import ModelsManagerTab


class SystemManagerDialog(ctk.CTkToplevel):
    """系統與模型管理視窗容器（整合引擎與模型兩大分頁與共用進度條）"""

    def __init__(self, master: ctk.CTk, on_closed_callback: Callable[[], None] | None = None) -> None:
        super().__init__(master)
        self.on_closed_callback = on_closed_callback

        self.title("系統與模型管理")
        self.geometry("780x640")
        self.minsize(700, 560)

        self.transient(master)
        self.grab_set()

        self.is_busy: bool = False
        self.cancel_event = threading.Event()

        self._build_layout()
        self._apply_fonts()
        register_font_listener(self._apply_fonts)

        self._refresh_all()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # === 頂部狀態摘要區 ===
        top_frame = ctk.CTkFrame(self)
        top_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        self.lbl_engine_status = ctk.CTkLabel(top_frame, text="", anchor="w")
        self.lbl_engine_status.pack(fill="x", padx=10, pady=(6, 2))
        self.lbl_model_status = ctk.CTkLabel(top_frame, text="", anchor="w")
        self.lbl_model_status.pack(fill="x", padx=10, pady=(2, 6))

        # === 中央分頁區 ===
        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=10, pady=4)
        tab_engine_frame = self.tabview.add("推論引擎 (llama.cpp)")
        tab_models_frame = self.tabview.add("AI 模型與硬體配置")

        self.engine_tab = EngineManagerTab(
            parent=tab_engine_frame,
            is_busy_fn=lambda: self.is_busy,
            set_busy_fn=self._set_task_busy,
            set_status_fn=self._set_task_status,
            update_progress_fn=self._update_progress_ui,
            reset_progress_fn=lambda: self.progress_bar.set(0),
            cancel_event=self.cancel_event,
            refresh_all_fn=self._refresh_all,
            dialog_window=self
        )

        self.models_tab = ModelsManagerTab(
            parent=tab_models_frame,
            is_busy_fn=lambda: self.is_busy,
            set_busy_fn=self._set_task_busy,
            set_status_fn=self._set_task_status,
            update_progress_fn=self._update_progress_ui,
            reset_progress_fn=lambda: self.progress_bar.set(0),
            cancel_event=self.cancel_event,
            refresh_all_fn=self._refresh_all,
            dialog_window=self
        )

        # === 底部下載 / 任務進度區 ===
        bottom_frame = ctk.CTkFrame(self)
        bottom_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=(4, 10))
        bottom_frame.grid_columnconfigure(0, weight=1)

        self.lbl_task_status = ctk.CTkLabel(bottom_frame, text="就緒", anchor="w")
        self.lbl_task_status.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=(6, 2))

        self.progress_bar = ctk.CTkProgressBar(bottom_frame)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=(10, 6), pady=(2, 8))
        self.progress_bar.set(0)

        self.btn_cancel_task = ctk.CTkButton(
            bottom_frame, text="取消任務", width=95, state="disabled", command=self._on_cancel_task
        )
        self.btn_cancel_task.grid(row=1, column=1, padx=(0, 10), pady=(2, 8))

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        font_std = make_font(0)
        font_small = make_font(-1)
        self.lbl_engine_status.configure(font=font_std)
        self.lbl_model_status.configure(font=font_std)
        self.lbl_task_status.configure(font=font_small)
        self.btn_cancel_task.configure(font=font_std)
        self.engine_tab.apply_fonts()
        self.models_tab.apply_fonts()

    def _refresh_all(self) -> None:
        self.lbl_engine_status.configure(text=get_engine_status())
        self.lbl_model_status.configure(text=get_model_status())
        self.models_tab.refresh()

    def _set_task_status(self, text: str) -> None:
        self.lbl_task_status.configure(text=text)

    def _set_task_busy(self, busy: bool, allow_cancel: bool = False) -> None:
        self.is_busy = busy
        state = "disabled" if busy else "normal"
        all_widgets = self.engine_tab.action_widgets + self.models_tab.get_all_action_widgets()
        for w in all_widgets:
            if w.winfo_exists():
                w.configure(state=state)
        self.btn_cancel_task.configure(state="normal" if (busy and allow_cancel) else "disabled")
        if not busy:
            self.models_tab.rebuild_model_rows()

    def _update_progress_ui(self, downloaded: int, total: int, speed: float) -> None:
        dl_mb = downloaded / 1048576
        if total > 0:
            tot_mb = total / 1048576
            ratio = min(1.0, max(0.0, downloaded / total))
            self.progress_bar.set(ratio)
            self.lbl_task_status.configure(
                text=f"下載進度：{ratio * 100:.1f}% ({dl_mb:.1f} / {tot_mb:.1f} MB) | 速度：{speed:.2f} MB/s"
            )
        else:
            self.lbl_task_status.configure(text=f"已下載：{dl_mb:.1f} MB | 速度：{speed:.2f} MB/s")

    def _on_cancel_task(self) -> None:
        self.cancel_event.set()
        self.lbl_task_status.configure(text="正在取消任務...")
        self.btn_cancel_task.configure(state="disabled")

    def _on_close(self) -> None:
        if self.is_busy:
            messagebox.showwarning("任務進行中", "請先等待任務完成或點擊「取消任務」後再關閉視窗。", parent=self)
            return
        unregister_font_listener(self._apply_fonts)
        if self.on_closed_callback:
            self.on_closed_callback()
        self.destroy()