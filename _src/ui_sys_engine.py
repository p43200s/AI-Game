import threading
from tkinter import messagebox
from typing import Callable
import customtkinter as ctk

from eng_server import ensure_llama_server_ready, stop_llama_server
from eng_installer import download_and_install_llama
from ui_theme import make_font


class EngineManagerTab:
    """環境設定分頁 1：llama.cpp 引擎安裝與伺服器控制"""

    def __init__(
        self,
        parent: ctk.CTkFrame,
        is_busy_fn: Callable[[], bool],
        set_busy_fn: Callable[[bool, bool], None],
        set_status_fn: Callable[[str], None],
        update_progress_fn: Callable[[int, int, float], None],
        reset_progress_fn: Callable[[], None],
        cancel_event: threading.Event,
        refresh_all_fn: Callable[[], None],
        dialog_window: ctk.CTkToplevel,
    ) -> None:
        self.parent = parent
        self._is_busy = is_busy_fn
        self._set_busy = set_busy_fn
        self._set_status = set_status_fn
        self._update_progress = update_progress_fn
        self._reset_progress = reset_progress_fn
        self.cancel_event = cancel_event
        self._refresh_all = refresh_all_fn
        self.dialog = dialog_window

        self.action_widgets: list[ctk.CTkBaseClass] = []
        self._labels: list[ctk.CTkLabel] = []
        self._buttons: list[ctk.CTkButton] = []

        self._build_ui()

    def _build_ui(self) -> None:
        self.parent.grid_columnconfigure(0, weight=1)

        lbl_intro = ctk.CTkLabel(
            self.parent,
            text="安裝或切換推論後端（自動從 GitHub 抓取最新正式版）：",
            anchor="w",
        )
        lbl_intro.pack(fill="x", padx=10, pady=(10, 6))
        self._labels.append(lbl_intro)

        backends = [
            ("CUDA13", "安裝 / 切換 CUDA 13（NVIDIA RTX 20~50 系列）"),
            ("CUDA12", "安裝 / 切換 CUDA 12（NVIDIA GTX 10~RTX 40 通用首選）"),
            ("Vulkan", "安裝 / 切換 Vulkan（AMD / Intel / 舊款顯卡加速）"),
            ("CPU",    "安裝 / 切換 CPU（無獨立顯示卡 / 純記憶體模式）"),
        ]
        for code, label in backends:
            btn = ctk.CTkButton(
                self.parent,
                text=label,
                anchor="w",
                command=lambda b=code: self._on_install_engine(b),
            )
            btn.pack(fill="x", padx=10, pady=4)
            self.action_widgets.append(btn)
            self._buttons.append(btn)

        lbl_srv = ctk.CTkLabel(self.parent, text="伺服器行程控制：", anchor="w")
        lbl_srv.pack(fill="x", padx=10, pady=(16, 6))
        self._labels.append(lbl_srv)

        ctrl_frame = ctk.CTkFrame(self.parent)
        ctrl_frame.pack(fill="x", padx=10, pady=4)

        btn_test = ctk.CTkButton(
            ctrl_frame, text="測試啟動推論伺服器", command=self._on_test_server
        )
        btn_test.pack(side="left", padx=(8, 6), pady=8)
        self.action_widgets.append(btn_test)
        self._buttons.append(btn_test)

        btn_stop = ctk.CTkButton(
            ctrl_frame, text="停止背景推論伺服器", command=self._on_stop_server
        )
        btn_stop.pack(side="left", padx=6, pady=8)
        self.action_widgets.append(btn_stop)
        self._buttons.append(btn_stop)

        self.apply_fonts()

    def apply_fonts(self) -> None:
        font_std = make_font(0)
        for lbl in self._labels:
            lbl.configure(font=font_std)
        for btn in self._buttons:
            btn.configure(font=font_std)

    def _on_install_engine(self, backend: str) -> None:
        if self._is_busy():
            return
        self.cancel_event.clear()
        self._reset_progress()
        self._set_busy(True, True)

        def worker() -> None:
            ok, msg = download_and_install_llama(
                backend=backend,
                on_progress=lambda d, t, s: self.dialog.after(0, lambda: self._update_progress(d, t, s)),
                on_status=lambda st: self.dialog.after(0, lambda m=st: self._set_status(m)),
                cancel_event=self.cancel_event,
            )

            def done() -> None:
                self._set_status(msg)
                self._set_busy(False, False)
                self._refresh_all()
                if ok:
                    messagebox.showinfo("安裝完成", msg, parent=self.dialog)
                else:
                    messagebox.showwarning("安裝未完成", msg, parent=self.dialog)

            self.dialog.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_test_server(self) -> None:
        if self._is_busy():
            return
        self._reset_progress()
        self._set_busy(True, False)

        def worker() -> None:
            ok, msg = ensure_llama_server_ready(
                on_status=lambda st: self.dialog.after(0, lambda m=st: self._set_status(m))
            )

            def done() -> None:
                self._set_status(msg)
                self._set_busy(False, False)
                self._refresh_all()
                if ok:
                    messagebox.showinfo("引擎就緒", msg, parent=self.dialog)
                else:
                    messagebox.showerror("啟動失敗", msg, parent=self.dialog)

            self.dialog.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_stop_server(self) -> None:
        if self._is_busy():
            return
        _, msg = stop_llama_server()
        self._set_status(msg)
        self._refresh_all()