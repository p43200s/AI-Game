import threading
from tkinter import messagebox, simpledialog
from typing import Callable
import customtkinter as ctk

from sys_config import MODELS_DIR, load_settings, save_settings, load_catalog
from sys_net import resumable_download
from eng_server import stop_llama_server
from ui_theme import make_font


class ModelsManagerTab:
    """系統管理分頁 2：AI 模型、硬體效能配置與思考模式"""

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
        dialog_window: ctk.CTkToplevel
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

        self.static_widgets: list[ctk.CTkBaseClass] = []
        self.dynamic_widgets: list[ctk.CTkBaseClass] = []
        self._profile_keys: list[str] = []
        self._profile_labels: list[str] = []

        self._build_ui()

    def _build_ui(self) -> None:
        self.parent.grid_columnconfigure(0, weight=1)
        self.parent.grid_rowconfigure(2, weight=1)

        # 1. 硬體配置與思考模式列
        top_ctrl = ctk.CTkFrame(self.parent)
        top_ctrl.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 4))
        top_ctrl.grid_columnconfigure(1, weight=1)

        self.lbl_prof = ctk.CTkLabel(top_ctrl, text="硬體效能配置：")
        self.lbl_prof.grid(row=0, column=0, padx=(8, 4), pady=6)

        self.profile_var = ctk.StringVar(value="")
        self.profile_menu = ctk.CTkOptionMenu(
            top_ctrl,
            variable=self.profile_var,
            values=["載入中..."],
            command=self._on_profile_changed
        )
        self.profile_menu.grid(row=0, column=1, sticky="ew", padx=4, pady=6)
        self.static_widgets.append(self.profile_menu)

        self.think_var = ctk.BooleanVar(value=False)
        self.chk_thinking = ctk.CTkCheckBox(
            top_ctrl,
            text="顯示思考過程 (Thinking)",
            variable=self.think_var,
            command=self._on_toggle_thinking
        )
        self.chk_thinking.grid(row=0, column=2, padx=(8, 8), pady=6)
        self.static_widgets.append(self.chk_thinking)

        # 2. 自訂網址下載按鈕列
        url_bar = ctk.CTkFrame(self.parent)
        url_bar.grid(row=1, column=0, sticky="ew", padx=6, pady=4)
        self.lbl_list_hint = ctk.CTkLabel(
            url_bar, text="模型清單（點擊「啟用」切換使用中模型，或「下載」取得檔案）："
        )
        self.lbl_list_hint.pack(side="left", padx=8, pady=6)

        self.btn_custom_url = ctk.CTkButton(
            url_bar, text="貼上自訂網址下載", width=150, command=self._on_download_custom_url
        )
        self.btn_custom_url.pack(side="right", padx=8, pady=6)
        self.static_widgets.append(self.btn_custom_url)

        # 3. 可捲動模型清單區
        self.models_scroll = ctk.CTkScrollableFrame(self.parent)
        self.models_scroll.grid(row=2, column=0, sticky="nsew", padx=6, pady=(4, 6))
        self.models_scroll.grid_columnconfigure(0, weight=1)

        self.apply_fonts()

    def get_all_action_widgets(self) -> list[ctk.CTkBaseClass]:
        self.dynamic_widgets = [w for w in self.dynamic_widgets if w.winfo_exists()]
        return self.static_widgets + self.dynamic_widgets

    def apply_fonts(self) -> None:
        font_std = make_font(0)
        font_small = make_font(-1)
        self.lbl_prof.configure(font=font_std)
        self.profile_menu.configure(font=font_std, dropdown_font=font_std)
        self.chk_thinking.configure(font=font_std)
        self.lbl_list_hint.configure(font=font_small)
        self.btn_custom_url.configure(font=font_std)
        self.rebuild_model_rows()

    def refresh(self) -> None:
        self._refresh_profile_and_thinking()
        self.rebuild_model_rows()

    def _refresh_profile_and_thinking(self) -> None:
        cfg = load_settings()
        catalog = load_catalog()
        profiles = catalog.get("HardwareProfiles", {})
        cur_key = cfg.get("ModelConfig", {}).get("HardwareProfile", "light")

        self._profile_keys = list(profiles.keys())
        self._profile_labels = [f"{profiles[k]['name']} - {profiles[k]['desc']}" for k in self._profile_keys]
        self.profile_menu.configure(values=self._profile_labels)

        if cur_key in self._profile_keys:
            idx = self._profile_keys.index(cur_key)
            self.profile_var.set(self._profile_labels[idx])

        disable_think = cfg.get("LlamaCpp", {}).get("DisableThinking", True)
        self.think_var.set(not disable_think)

    def rebuild_model_rows(self) -> None:
        for child in self.models_scroll.winfo_children():
            child.destroy()
        self.dynamic_widgets.clear()

        cfg = load_settings()
        catalog = load_catalog()
        active_id = cfg.get("ModelConfig", {}).get("ActiveModel", "")
        busy = self._is_busy()

        items = []
        known = set()
        for m in catalog.get("RecommendedModels", []):
            known.add(m["id"])
            exists = (MODELS_DIR / m["id"]).exists()
            items.append({
                "id": m["id"],
                "name": m["name"],
                "desc": m["desc"],
                "url": m["url"],
                "exists": exists,
                "active": exists and (active_id == m["id"])
            })

        for f in sorted(MODELS_DIR.glob("*.gguf")):
            if f.name not in known:
                gb = f.stat().st_size / (1024 ** 3)
                items.append({
                    "id": f.name,
                    "name": f.name,
                    "desc": f"本地自訂模型，約 {gb:.2f} GB",
                    "url": "",
                    "exists": True,
                    "active": (active_id == f.name)
                })

        font_title = make_font(0, bold=True)
        font_desc = make_font(-1)
        font_btn = make_font(0)

        for idx, m in enumerate(items):
            row = ctk.CTkFrame(self.models_scroll)
            row.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(0, weight=1)

            status_tag = " [使用中]" if m["active"] else (" [已下載]" if m["exists"] else "")
            lbl_name = ctk.CTkLabel(
                row, text=f"{m['name']}{status_tag}", anchor="w", justify="left", font=font_title
            )
            lbl_name.grid(row=0, column=0, sticky="w", padx=8, pady=(6, 0))

            lbl_desc = ctk.CTkLabel(
                row, text=m["desc"], anchor="w", justify="left", font=font_desc, text_color="gray75"
            )
            lbl_desc.grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))

            if m["exists"]:
                btn_act = ctk.CTkButton(
                    row,
                    text="使用中" if m["active"] else "啟用",
                    width=75,
                    font=font_btn,
                    state="disabled" if (m["active"] or busy) else "normal",
                    command=lambda mid=m["id"], mname=m["name"]: self._on_activate_model(mid, mname)
                )
                btn_act.grid(row=0, column=1, rowspan=2, padx=4, pady=6)
                if not m["active"]:
                    self.dynamic_widgets.append(btn_act)

                btn_del = ctk.CTkButton(
                    row,
                    text="刪除",
                    width=65,
                    font=font_btn,
                    state="disabled" if busy else "normal",
                    command=lambda mid=m["id"], mname=m["name"]: self._on_delete_model(mid, mname)
                )
                btn_del.grid(row=0, column=2, rowspan=2, padx=(2, 8), pady=6)
                self.dynamic_widgets.append(btn_del)
            else:
                btn_dl = ctk.CTkButton(
                    row,
                    text="下載",
                    width=85,
                    font=font_btn,
                    state="disabled" if busy else "normal",
                    command=lambda item=m: self._on_download_model(item)
                )
                btn_dl.grid(row=0, column=1, rowspan=2, columnspan=2, padx=(4, 8), pady=6)
                self.dynamic_widgets.append(btn_dl)

    def _on_profile_changed(self, selected_label: str) -> None:
        if self._is_busy() or selected_label not in self._profile_labels:
            return
        idx = self._profile_labels.index(selected_label)
        sel_key = self._profile_keys[idx]

        cfg = load_settings()
        catalog = load_catalog()
        prof = catalog["HardwareProfiles"][sel_key]

        cfg["ModelConfig"]["HardwareProfile"] = sel_key
        cfg["LlamaCpp"]["ContextSize"] = prof["ctx_size"]
        cfg["LlamaCpp"]["GpuLayers"] = prof["gpu_layers"]
        save_settings(cfg)

        self._set_status(f"已切換硬體配置為：{prof['name']}（重啟引擎後生效）")
        self._refresh_all()

    def _on_toggle_thinking(self) -> None:
        if self._is_busy():
            return
        show_think = self.think_var.get()
        cfg = load_settings()
        cfg["LlamaCpp"]["DisableThinking"] = not show_think
        cfg["GameConfig"]["ShowThinking"] = show_think
        save_settings(cfg)

        stop_llama_server()
        state_str = "開啟（顯示內心思考）" if show_think else "關閉（純角色對話）"
        self._set_status(f"已切換思考模式為：{state_str}，已重置背景引擎。")
        self._refresh_all()

    def _on_activate_model(self, model_id: str, model_name: str) -> None:
        if self._is_busy():
            return
        cfg = load_settings()
        cfg["ModelConfig"]["ActiveModel"] = model_id
        save_settings(cfg)
        stop_llama_server()
        self._set_status(f"已啟用模型：{model_name}")
        self._refresh_all()

    def _on_delete_model(self, model_id: str, model_name: str) -> None:
        if self._is_busy():
            return
        if not messagebox.askyesno("刪除確認", f"確定永久刪除模型「{model_name}」？", parent=self.dialog):
            return
        cfg = load_settings()
        if cfg.get("ModelConfig", {}).get("ActiveModel") == model_id:
            stop_llama_server()
            cfg["ModelConfig"]["ActiveModel"] = ""
            save_settings(cfg)

        (MODELS_DIR / model_id).unlink(missing_ok=True)
        self._set_status(f"已刪除模型：{model_name}")
        self._refresh_all()

    def _on_download_model(self, item: dict) -> None:
        if self._is_busy():
            return
        self.cancel_event.clear()
        self._reset_progress()
        self._set_busy(True, True)

        def worker() -> None:
            ok, msg = resumable_download(
                url=item["url"],
                dest_path=MODELS_DIR / item["id"],
                display_name=item["name"],
                on_progress=lambda d, t, s: self.dialog.after(0, lambda: self._update_progress(d, t, s)),
                on_status=lambda st: self.dialog.after(0, lambda m=st: self._set_status(m)),
                cancel_event=self.cancel_event
            )

            def done() -> None:
                if ok:
                    cfg = load_settings()
                    cfg["ModelConfig"]["ActiveModel"] = item["id"]
                    save_settings(cfg)
                self._set_status(msg)
                self._set_busy(False, False)
                self._refresh_all()
                if ok:
                    messagebox.showinfo("下載完成", msg, parent=self.dialog)
                else:
                    messagebox.showwarning("下載未完成", msg, parent=self.dialog)

            self.dialog.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_download_custom_url(self) -> None:
        if self._is_busy():
            return
        raw_url = simpledialog.askstring(
            "自訂模型下載", "請貼上 HuggingFace 或 .gguf 直連網址：", parent=self.dialog
        )
        if not raw_url or not raw_url.strip().startswith("http"):
            return

        clean_url = raw_url.strip().replace("/blob/", "/resolve/")
        fname = clean_url.split("/")[-1].split("?")[0]
        if not fname.endswith(".gguf"):
            fname = simpledialog.askstring(
                "指定檔名", "網址未包含 .gguf 副檔名，請輸入儲存檔名（例如 custom.gguf）：", parent=self.dialog
            )
            if not fname or not fname.strip():
                return
            fname = fname.strip()
            if not fname.endswith(".gguf"):
                fname += ".gguf"

        self._on_download_model({"id": fname, "name": fname, "url": clean_url})