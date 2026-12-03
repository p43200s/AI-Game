import threading
from tkinter import messagebox, simpledialog
from typing import Callable
import customtkinter as ctk

from sys_config import (
    MODELS_DIR, DEFAULT_HARDWARE_CUSTOM,
    load_settings, save_settings, load_catalog,
)
from sys_net import resumable_download
from eng_server import is_server_running, stop_llama_server, ensure_llama_server_ready
from ui_theme import make_font

CUSTOM_TEMPLATE_LABEL = "自訂硬體配置（手動微調參數）"
KV_QUANT_OPTIONS = ["none", "q8_0", "q4_0"]


def _parse_profile_to_hw_custom(prof: dict) -> dict:
    """將 models_catalog.json 中的預設配置範本解析為標準 HardwareCustom 字典"""
    extra = [str(x) for x in prof.get("extra_args", [])]
    batch_size = 1024
    ubatch_size = 256
    flash_attn = False
    kv_cache_quant = "none"

    idx = 0
    while idx < len(extra):
        arg = extra[idx]
        if arg == "-b" and idx + 1 < len(extra):
            try:
                batch_size = int(extra[idx + 1])
            except ValueError:
                pass
            idx += 2
        elif arg == "-ub" and idx + 1 < len(extra):
            try:
                ubatch_size = int(extra[idx + 1])
            except ValueError:
                pass
            idx += 2
        elif arg == "-fa":
            if idx + 1 < len(extra) and extra[idx + 1].lower() in ("on", "true", "1"):
                flash_attn = True
                idx += 2
            else:
                flash_attn = True
                idx += 1
        elif arg in ("-ctk", "-ctv") and idx + 1 < len(extra):
            val = extra[idx + 1].strip().lower()
            if val in KV_QUANT_OPTIONS:
                kv_cache_quant = val
            idx += 2
        else:
            idx += 1

    return {
        "ctx_size": int(prof.get("ctx_size", 8192)),
        "max_history_tokens": int(prof.get("max_history_tokens", 4000)),
        "gpu_layers": int(prof.get("gpu_layers", 99)),
        "batch_size": batch_size,
        "ubatch_size": ubatch_size,
        "flash_attn": flash_attn,
        "kv_cache_quant": kv_cache_quant,
    }


class ModelsManagerTab:
    """環境設定分頁 2：AI 模型清單、預設範本與自訂硬體參數編輯器"""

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

        self.static_widgets: list[ctk.CTkBaseClass] = []
        self.dynamic_widgets: list[ctk.CTkBaseClass] = []
        self._profile_keys: list[str] = []
        self._profile_labels: list[str] = []

        self._build_ui()

    def _build_ui(self) -> None:
        self.parent.grid_columnconfigure(0, weight=1)
        self.parent.grid_rowconfigure(3, weight=1)

        # === 1. 預設硬體配置範本與思考模式列 ===
        top_ctrl = ctk.CTkFrame(self.parent)
        top_ctrl.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 4))
        top_ctrl.grid_columnconfigure(1, weight=1)

        self.lbl_prof = ctk.CTkLabel(top_ctrl, text="一鍵套用範本：")
        self.lbl_prof.grid(row=0, column=0, padx=(8, 4), pady=6)

        self.profile_var = ctk.StringVar(value=CUSTOM_TEMPLATE_LABEL)
        self.profile_menu = ctk.CTkOptionMenu(
            top_ctrl,
            variable=self.profile_var,
            values=[CUSTOM_TEMPLATE_LABEL],
            command=self._on_profile_template_selected,
        )
        self.profile_menu.grid(row=0, column=1, sticky="ew", padx=4, pady=6)
        self.static_widgets.append(self.profile_menu)

        self.think_var = ctk.BooleanVar(value=False)
        self.chk_thinking = ctk.CTkCheckBox(
            top_ctrl,
            text="顯示思考過程 (Thinking)",
            variable=self.think_var,
            command=self._on_toggle_thinking,
        )
        self.chk_thinking.grid(row=0, column=2, padx=(8, 8), pady=6)
        self.static_widgets.append(self.chk_thinking)

        # === 2. 自訂硬體參數編輯區 (HardwareCustom) ===
        hw_frame = ctk.CTkFrame(self.parent)
        hw_frame.grid(row=1, column=0, sticky="ew", padx=6, pady=4)
        hw_frame.grid_columnconfigure((1, 3, 5), weight=1)

        self.lbl_hw_title = ctk.CTkLabel(
            hw_frame,
            text="自訂硬體參數微調 (settings.json -> HardwareCustom)：",
            anchor="w",
        )
        self.lbl_hw_title.grid(row=0, column=0, columnspan=4, sticky="w", padx=8, pady=(6, 4))

        self.lbl_backend_hint = ctk.CTkLabel(
            hw_frame, text="", anchor="e", text_color="#F0B429"
        )
        self.lbl_backend_hint.grid(row=0, column=4, columnspan=2, sticky="e", padx=8, pady=(6, 4))

        # Row 1: ctx_size | max_history_tokens | gpu_layers
        self.lbl_ctx = ctk.CTkLabel(hw_frame, text="上下文容量 (-c)：", anchor="w")
        self.lbl_ctx.grid(row=1, column=0, sticky="w", padx=(8, 4), pady=4)
        self.ent_ctx = ctk.CTkEntry(hw_frame, placeholder_text="1024~65536")
        self.ent_ctx.grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=4)
        self.static_widgets.append(self.ent_ctx)

        self.lbl_hist = ctk.CTkLabel(hw_frame, text="對話記憶上限：", anchor="w")
        self.lbl_hist.grid(row=1, column=2, sticky="w", padx=(4, 4), pady=4)
        self.ent_hist = ctk.CTkEntry(hw_frame, placeholder_text="<= ctx - 1024")
        self.ent_hist.grid(row=1, column=3, sticky="ew", padx=(0, 8), pady=4)
        self.static_widgets.append(self.ent_hist)

        self.lbl_ngl = ctk.CTkLabel(hw_frame, text="GPU 負載層數 (-ngl)：", anchor="w")
        self.lbl_ngl.grid(row=1, column=4, sticky="w", padx=(4, 4), pady=4)
        self.ent_ngl = ctk.CTkEntry(hw_frame, placeholder_text="0~999")
        self.ent_ngl.grid(row=1, column=5, sticky="ew", padx=(0, 8), pady=4)
        self.static_widgets.append(self.ent_ngl)

        # Row 2: batch_size | ubatch_size | kv_cache_quant
        self.lbl_batch = ctk.CTkLabel(hw_frame, text="批次大小 (-b)：", anchor="w")
        self.lbl_batch.grid(row=2, column=0, sticky="w", padx=(8, 4), pady=4)
        self.ent_batch = ctk.CTkEntry(hw_frame, placeholder_text="64~4096")
        self.ent_batch.grid(row=2, column=1, sticky="ew", padx=(0, 8), pady=4)
        self.static_widgets.append(self.ent_batch)

        self.lbl_ubatch = ctk.CTkLabel(hw_frame, text="微批次大小 (-ub)：", anchor="w")
        self.lbl_ubatch.grid(row=2, column=2, sticky="w", padx=(4, 4), pady=4)
        self.ent_ubatch = ctk.CTkEntry(hw_frame, placeholder_text="32~2048")
        self.ent_ubatch.grid(row=2, column=3, sticky="ew", padx=(0, 8), pady=4)
        self.static_widgets.append(self.ent_ubatch)

        self.lbl_kv = ctk.CTkLabel(hw_frame, text="KV Cache 量化：", anchor="w")
        self.lbl_kv.grid(row=2, column=4, sticky="w", padx=(4, 4), pady=4)
        self.kv_var = ctk.StringVar(value="q8_0")
        self.menu_kv = ctk.CTkOptionMenu(
            hw_frame, variable=self.kv_var, values=KV_QUANT_OPTIONS
        )
        self.menu_kv.grid(row=2, column=5, sticky="ew", padx=(0, 8), pady=4)
        self.static_widgets.append(self.menu_kv)

        # Row 3: flash_attn + 套用並儲存按鈕
        self.fa_var = ctk.BooleanVar(value=True)
        self.chk_fa = ctk.CTkCheckBox(
            hw_frame,
            text="啟用 Flash Attention 加速 (-fa on)",
            variable=self.fa_var,
        )
        self.chk_fa.grid(row=3, column=0, columnspan=4, sticky="w", padx=8, pady=(4, 8))
        self.static_widgets.append(self.chk_fa)

        self.btn_save_hw = ctk.CTkButton(
            hw_frame,
            text="套用並儲存硬體設定",
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._on_save_hardware_custom,
        )
        self.btn_save_hw.grid(row=3, column=4, columnspan=2, sticky="ew", padx=8, pady=(4, 8))
        self.static_widgets.append(self.btn_save_hw)

        # === 3. 模型清單標題與自訂網址下載按鈕列 ===
        url_bar = ctk.CTkFrame(self.parent)
        url_bar.grid(row=2, column=0, sticky="ew", padx=6, pady=4)
        self.lbl_list_hint = ctk.CTkLabel(
            url_bar, text="模型清單（點擊「啟用」切換使用中模型，或「下載」取得檔案）："
        )
        self.lbl_list_hint.pack(side="left", padx=8, pady=6)

        self.btn_custom_url = ctk.CTkButton(
            url_bar, text="貼上自訂網址下載", width=150, command=self._on_download_custom_url
        )
        self.btn_custom_url.pack(side="right", padx=8, pady=6)
        self.static_widgets.append(self.btn_custom_url)

        # === 4. 可捲動模型清單區 ===
        self.models_scroll = ctk.CTkScrollableFrame(self.parent)
        self.models_scroll.grid(row=3, column=0, sticky="nsew", padx=6, pady=(4, 6))
        self.models_scroll.grid_columnconfigure(0, weight=1)

        self.apply_fonts()

    def get_all_action_widgets(self) -> list[ctk.CTkBaseClass]:
        self.dynamic_widgets = [w for w in self.dynamic_widgets if w.winfo_exists()]
        return self.static_widgets + self.dynamic_widgets

    def apply_fonts(self) -> None:
        font_sec = make_font(0, bold=True)
        font_std = make_font(0)
        font_small = make_font(-1)

        self.lbl_prof.configure(font=font_std)
        self.profile_menu.configure(font=font_std, dropdown_font=font_std)
        self.chk_thinking.configure(font=font_std)

        self.lbl_hw_title.configure(font=font_sec)
        self.lbl_backend_hint.configure(font=font_small)

        for lbl in (
            self.lbl_ctx, self.lbl_hist, self.lbl_ngl,
            self.lbl_batch, self.lbl_ubatch, self.lbl_kv,
        ):
            lbl.configure(font=font_small)

        for ent in (
            self.ent_ctx, self.ent_hist, self.ent_ngl,
            self.ent_batch, self.ent_ubatch,
        ):
            ent.configure(font=font_small)

        self.menu_kv.configure(font=font_small, dropdown_font=font_small)
        self.chk_fa.configure(font=font_small)
        self.btn_save_hw.configure(font=font_std)

        self.lbl_list_hint.configure(font=font_small)
        self.btn_custom_url.configure(font=font_std)
        self.rebuild_model_rows()

    def refresh(self) -> None:
        self._refresh_profile_and_hw_fields()
        self.rebuild_model_rows()

    def _load_hw_dict_into_widgets(self, hw: dict, backend: str) -> None:
        is_cpu = (backend == "CPU")

        for ent, val in (
            (self.ent_ctx, hw.get("ctx_size", 8192)),
            (self.ent_hist, hw.get("max_history_tokens", 4000)),
            (self.ent_batch, hw.get("batch_size", 1024)),
            (self.ent_ubatch, hw.get("ubatch_size", 256)),
        ):
            ent.configure(state="normal")
            ent.delete(0, "end")
            ent.insert(0, str(int(val)))

        self.ent_ngl.configure(state="normal")
        self.ent_ngl.delete(0, "end")
        self.ent_ngl.insert(0, "0" if is_cpu else str(int(hw.get("gpu_layers", 99))))

        kv = str(hw.get("kv_cache_quant", "none") or "none").strip().lower()
        self.kv_var.set(kv if kv in KV_QUANT_OPTIONS else "none")

        self.fa_var.set(False if is_cpu else bool(hw.get("flash_attn", True)))
        self.apply_backend_constraints()

    def apply_backend_constraints(self) -> None:
        """若當前推論後端為 CPU，自動鎖定 gpu_layers=0 與 flash_attn=False 並反灰"""
        if self._is_busy():
            return
        backend = load_settings().get("LlamaCpp", {}).get("Backend", "CUDA12")
        if backend == "CPU":
            self.lbl_backend_hint.configure(text="當前為 CPU 後端：已自動鎖定 GPU 層數與 FA")
            self.ent_ngl.configure(state="normal")
            self.ent_ngl.delete(0, "end")
            self.ent_ngl.insert(0, "0")
            self.ent_ngl.configure(state="disabled")

            self.fa_var.set(False)
            self.chk_fa.configure(state="disabled")
        else:
            self.lbl_backend_hint.configure(text=f"當前推論後端：{backend}")
            self.ent_ngl.configure(state="normal")
            self.chk_fa.configure(state="normal")

    def _refresh_profile_and_hw_fields(self) -> None:
        cfg = load_settings()
        catalog = load_catalog()
        profiles = catalog.get("HardwareProfiles", {})
        cur_key = cfg.get("ModelConfig", {}).get("HardwareProfile", "custom")
        backend = cfg.get("LlamaCpp", {}).get("Backend", "CUDA12")

        self._profile_keys = ["custom"] + list(profiles.keys())
        self._profile_labels = [CUSTOM_TEMPLATE_LABEL] + [
            f"{profiles[k]['name']} - {profiles[k]['desc']}" for k in profiles
        ]
        self.profile_menu.configure(values=self._profile_labels)

        if cur_key in self._profile_keys:
            idx = self._profile_keys.index(cur_key)
            self.profile_var.set(self._profile_labels[idx])
        else:
            self.profile_var.set(CUSTOM_TEMPLATE_LABEL)

        hw = cfg.get("HardwareCustom", DEFAULT_HARDWARE_CUSTOM)
        self._load_hw_dict_into_widgets(hw, backend)

        disable_think = cfg.get("LlamaCpp", {}).get("DisableThinking", True)
        self.think_var.set(not disable_think)

    def _on_profile_template_selected(self, selected_label: str) -> None:
        """選擇預設硬體範本時，自動填入下方自訂欄位並同步寫入 HardwareCustom"""
        if self._is_busy() or selected_label not in self._profile_labels:
            return
        idx = self._profile_labels.index(selected_label)
        sel_key = self._profile_keys[idx]

        cfg = load_settings()
        backend = cfg.get("LlamaCpp", {}).get("Backend", "CUDA12")

        if sel_key == "custom":
            cfg["ModelConfig"]["HardwareProfile"] = "custom"
            save_settings(cfg)
            self._set_status("已切換為「自訂硬體配置」模式，請在下方微調參數並儲存。")
            self._refresh_all()
            return

        catalog = load_catalog()
        prof = catalog["HardwareProfiles"][sel_key]
        parsed_hw = _parse_profile_to_hw_custom(prof)

        if backend == "CPU":
            parsed_hw["gpu_layers"] = 0
            parsed_hw["flash_attn"] = False

        # 確保範本套用亦滿足安全限制
        parsed_hw["max_history_tokens"] = min(
            parsed_hw["max_history_tokens"],
            max(256, parsed_hw["ctx_size"] - 1024),
        )
        parsed_hw["ubatch_size"] = min(parsed_hw["ubatch_size"], parsed_hw["batch_size"])

        cfg["ModelConfig"]["HardwareProfile"] = sel_key
        cfg["HardwareCustom"] = parsed_hw
        cfg["LlamaCpp"]["ContextSize"] = parsed_hw["ctx_size"]
        cfg["LlamaCpp"]["GpuLayers"] = parsed_hw["gpu_layers"]
        save_settings(cfg)

        self._load_hw_dict_into_widgets(parsed_hw, backend)
        self._set_status(f"已一鍵套用範本「{prof['name']}」並寫入 HardwareCustom。")
        self._refresh_all()
        self._prompt_restart_if_running()

    def _on_save_hardware_custom(self) -> None:
        """執行嚴格防呆驗證後儲存 HardwareCustom，若伺服器運行中則詢問是否重啟"""
        if self._is_busy():
            return

        cfg = load_settings()
        backend = cfg.get("LlamaCpp", {}).get("Backend", "CUDA12")
        is_cpu = (backend == "CPU")

        # 1. 解析整數欄位格式
        try:
            ctx_raw = int(self.ent_ctx.get().strip())
            hist_raw = int(self.ent_hist.get().strip())
            ngl_raw = 0 if is_cpu else int(self.ent_ngl.get().strip())
            batch_raw = int(self.ent_batch.get().strip())
            ubatch_raw = int(self.ent_ubatch.get().strip())
        except ValueError:
            messagebox.showerror(
                "格式錯誤",
                "上下文容量、記憶上限、GPU 層數、批次與微批次大小皆必須為純整數！",
                parent=self.dialog,
            )
            return

        notices: list[str] = []

        # 2. ctx_size: 1024 ~ 65536，非 256 倍數自動向下對齊
        if not (1024 <= ctx_raw <= 65536):
            messagebox.showwarning(
                "參數超出安全範圍",
                f"上下文總容量 (ctx_size) 必須介於 1024 ～ 65536 之間（目前輸入：{ctx_raw}）。",
                parent=self.dialog,
            )
            return
        ctx_aligned = (ctx_raw // 256) * 256
        if ctx_aligned != ctx_raw:
            notices.append(f"上下文容量 {ctx_raw} 非 256 倍數，已自動向下對齊為 {ctx_aligned}。")

        # 3. max_history_tokens: 正整數且強制 <= ctx_size - 1024
        max_allowed_hist = ctx_aligned - 1024
        if hist_raw <= 0:
            messagebox.showwarning(
                "參數不合法",
                "對話記憶預算 (max_history_tokens) 必須為正整數。",
                parent=self.dialog,
            )
            return
        if hist_raw > max_allowed_hist:
            messagebox.showwarning(
                "記憶上限超過安全保留區",
                f"對話記憶預算 ({hist_raw}) 不可大於「上下文總容量 - 1024」({max_allowed_hist})，\n"
                "請調低對話記憶上限或調高上下文總容量。",
                parent=self.dialog,
            )
            return

        # 4. gpu_layers: 0 ~ 999（CPU 強制 0）
        if is_cpu:
            ngl_final = 0
        else:
            if not (0 <= ngl_raw <= 999):
                messagebox.showwarning(
                    "參數超出安全範圍",
                    f"顯示卡負載層數 (gpu_layers) 必須介於 0 ～ 999 之間（目前輸入：{ngl_raw}）。",
                    parent=self.dialog,
                )
                return
            ngl_final = ngl_raw

        # 5. batch_size: 64 ~ 4096
        if not (64 <= batch_raw <= 4096):
            messagebox.showwarning(
                "參數超出安全範圍",
                f"批次處理大小 (batch_size) 必須介於 64 ～ 4096 之間（目前輸入：{batch_raw}）。",
                parent=self.dialog,
            )
            return

        # 6. ubatch_size: 32 ~ 2048 且強制 <= batch_size
        if not (32 <= ubatch_raw <= 2048):
            messagebox.showwarning(
                "參數超出安全範圍",
                f"微批次大小 (ubatch_size) 必須介於 32 ～ 2048 之間（目前輸入：{ubatch_raw}）。",
                parent=self.dialog,
            )
            return
        if ubatch_raw > batch_raw:
            messagebox.showwarning(
                "參數邏輯衝突",
                f"微批次大小 ubatch_size ({ubatch_raw}) 不可大於批次大小 batch_size ({batch_raw})。",
                parent=self.dialog,
            )
            return

        # 7. flash_attn & kv_cache_quant
        fa_final = False if is_cpu else bool(self.fa_var.get())
        kv_final = self.kv_var.get().strip().lower()
        if kv_final not in KV_QUANT_OPTIONS:
            messagebox.showwarning(
                "不合法的量化選項",
                f"KV Cache 量化僅允許：{', '.join(KV_QUANT_OPTIONS)}",
                parent=self.dialog,
            )
            return

        new_hw = {
            "ctx_size": ctx_aligned,
            "max_history_tokens": hist_raw,
            "gpu_layers": ngl_final,
            "batch_size": batch_raw,
            "ubatch_size": ubatch_raw,
            "flash_attn": fa_final,
            "kv_cache_quant": kv_final,
        }

        cfg["ModelConfig"]["HardwareProfile"] = "custom"
        cfg["HardwareCustom"] = new_hw
        cfg["LlamaCpp"]["ContextSize"] = ctx_aligned
        cfg["LlamaCpp"]["GpuLayers"] = ngl_final
        save_settings(cfg)

        if notices:
            messagebox.showinfo("已自動對齊並儲存", "\n".join(notices), parent=self.dialog)

        self._set_status("已成功套用並儲存自訂硬體參數 (HardwareCustom)。")
        self._refresh_all()
        self._prompt_restart_if_running()

    def _prompt_restart_if_running(self) -> None:
        """若推論伺服器正在背景運行，詢問並自動重啟使新硬體參數立即生效"""
        if not is_server_running():
            return
        ans = messagebox.askyesno(
            "重啟推論伺服器",
            "偵測到推論伺服器正在背景運行中。\n是否立即重啟伺服器以套用新的硬體配置參數？",
            parent=self.dialog,
        )
        if not ans:
            self._set_status("硬體參數已儲存（將於下次啟動推論伺服器時生效）。")
            return

        self._reset_progress()
        self._set_busy(True, False)
        stop_llama_server()
        self._set_status("正在使用新硬體參數重啟推論伺服器...")

        def worker() -> None:
            ok, msg = ensure_llama_server_ready(
                on_status=lambda st: self.dialog.after(0, lambda m=st: self._set_status(m))
            )

            def done() -> None:
                self._set_status(msg)
                self._set_busy(False, False)
                self._refresh_all()
                if ok:
                    messagebox.showinfo("重啟完成", msg, parent=self.dialog)
                else:
                    messagebox.showerror("重啟失敗", msg, parent=self.dialog)

            self.dialog.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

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
                "active": exists and (active_id == m["id"]),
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
                    "active": (active_id == f.name),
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
                    command=lambda mid=m["id"], mname=m["name"]: self._on_activate_model(mid, mname),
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
                    command=lambda mid=m["id"], mname=m["name"]: self._on_delete_model(mid, mname),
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
                    command=lambda item=m: self._on_download_model(item),
                )
                btn_dl.grid(row=0, column=1, rowspan=2, columnspan=2, padx=(4, 8), pady=6)
                self.dynamic_widgets.append(btn_dl)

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
                cancel_event=self.cancel_event,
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