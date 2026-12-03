import threading
from typing import Callable
import customtkinter as ctk

from eng_server import get_engine_status, get_model_status
from ui_sys_engine import EngineManagerTab
from ui_sys_models import ModelsManagerTab
from ui_theme import register_font_listener, unregister_font_listener, make_font


class SystemManagerDialog(ctk.CTkToplevel):
    """環境設定獨立視窗（整合推論引擎安裝控制與 AI 模型／硬體參數管理雙分頁）"""

    def __init__(
        self,
        master: ctk.CTk,
        on_closed_callback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.on_closed_callback = on_closed_callback

        self._busy: bool = False
        self.cancel_event = threading.Event()

        self.title("環境設定 — 推論引擎與模型管理 (Environment Settings)")
        self.geometry("920x700")
        self.minsize(800, 600)

        self.transient(master)
        self.grab_set()

        self._build_ui()
        self._refresh_all()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # === 1. 頂部即時狀態總覽列 ===
        status_card = ctk.CTkFrame(self)
        status_card.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        status_card.grid_columnconfigure(0, weight=1)

        self.lbl_engine_info = ctk.CTkLabel(status_card, text="", anchor="w", text_color="#8AB4F8")
        self.lbl_engine_info.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 2))

        self.lbl_model_info = ctk.CTkLabel(status_card, text="", anchor="w", text_color="#81C784")
        self.lbl_model_info.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))

        # === 2. 中央雙分頁視圖 ===
        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=12, pady=4)

        tab_models = self.tabview.add("1. AI 模型與硬體參數設定")
        tab_engine = self.tabview.add("2. 推論引擎安裝與控制")

        self.models_tab = ModelsManagerTab(
            parent=tab_models,
            is_busy_fn=self._is_busy,
            set_busy_fn=self._set_busy,
            set_status_fn=self._set_status,
            update_progress_fn=self._update_progress,
            reset_progress_fn=self._reset_progress,
            cancel_event=self.cancel_event,
            refresh_all_fn=self._refresh_all,
            dialog_window=self,
        )

        self.engine_tab = EngineManagerTab(
            parent=tab_engine,
            is_busy_fn=self._is_busy,
            set_busy_fn=self._set_busy,
            set_status_fn=self._set_status,
            update_progress_fn=self._update_progress,
            reset_progress_fn=self._reset_progress,
            cancel_event=self.cancel_event,
            refresh_all_fn=self._refresh_all,
            dialog_window=self,
        )

        # === 3. 底部進度條、訊息與操作列 ===
        footer = ctk.CTkFrame(self)
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(6, 12))
        footer.grid_columnconfigure(0, weight=1)

        self.lbl_status = ctk.CTkLabel(footer, text="就緒。", anchor="w")
        self.lbl_status.grid(row=0, column=0, columnspan=3, sticky="ew", padx=10, pady=(8, 4))

        self.progress_bar = ctk.CTkProgressBar(footer)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=(10, 8), pady=(0, 10))
        self.progress_bar.set(0.0)

        self.btn_cancel_task = ctk.CTkButton(
            footer,
            text="取消下載",
            width=96,
            fg_color="#8B2E2E",
            hover_color="#6B2020",
            state="disabled",
            command=self._on_cancel_task,
        )
        self.btn_cancel_task.grid(row=1, column=1, padx=4, pady=(0, 10))

        self.btn_close = ctk.CTkButton(
            footer,
            text="關閉視窗",
            width=100,
            command=self._on_close,
        )
        self.btn_close.grid(row=1, column=2, padx=(4, 10), pady=(0, 10))

        self._apply_fonts()

    def _is_busy(self) -> bool:
        return self._busy

    def _set_busy(self, busy: bool, cancellable: bool = False) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"

        for w in self.engine_tab.action_widgets:
            if w.winfo_exists():
                w.configure(state=state)

        for w in self.models_tab.get_all_action_widgets():
            if w.winfo_exists():
                w.configure(state=state)

        self.btn_cancel_task.configure(state="normal" if (busy and cancellable) else "disabled")
        self.btn_close.configure(state="disabled" if busy else "normal")

        if not busy:
            self.models_tab.apply_backend_constraints()
            self.models_tab.rebuild_model_rows()

    def _set_status(self, message: str) -> None:
        if self.winfo_exists():
            self.lbl_status.configure(text=message)

    def _update_progress(self, downloaded: int, total: int, speed_mb: float) -> None:
        if not self.winfo_exists():
            return
        if total > 0:
            ratio = max(0.0, min(1.0, downloaded / total))
            self.progress_bar.set(ratio)
            dl_mb = downloaded / 1048576
            tot_mb = total / 1048576
            self.lbl_status.configure(
                text=f"下載進度：{ratio * 100:.1f}%  ({dl_mb:.1f} / {tot_mb:.1f} MB)  |  速度：{speed_mb:.2f} MB/s"
            )
        else:
            dl_mb = downloaded / 1048576
            self.lbl_status.configure(
                text=f"已下載：{dl_mb:.1f} MB  |  速度：{speed_mb:.2f} MB/s"
            )

    def _reset_progress(self) -> None:
        if self.winfo_exists():
            self.progress_bar.set(0.0)

    def _refresh_all(self) -> None:
        if not self.winfo_exists():
            return
        self.lbl_engine_info.configure(text=get_engine_status())
        self.lbl_model_info.configure(text=get_model_status())
        self.models_tab.refresh()

    def _on_cancel_task(self) -> None:
        self.cancel_event.set()
        self.btn_cancel_task.configure(state="disabled")
        self._set_status("正在取消任務，請稍候...")

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        font_std = make_font(0)
        font_small = make_font(-1)

        self.lbl_engine_info.configure(font=font_small)
        self.lbl_model_info.configure(font=font_small)
        self.lbl_status.configure(font=font_small)
        self.btn_cancel_task.configure(font=font_std)
        self.btn_close.configure(font=font_std)

        self.engine_tab.apply_fonts()
        self.models_tab.apply_fonts()

    def _on_close(self) -> None:
        if self._busy:
            return
        unregister_font_listener(self._apply_fonts)
        if self.on_closed_callback:
            self.on_closed_callback()
        self.destroy()