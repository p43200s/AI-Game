from typing import Callable
import customtkinter as ctk

from ui_theme import register_font_listener, unregister_font_listener
from ui_editor_tabs import EntityEditorTab, SchemaEditorTab, PromptRulesEditorTab


class ScriptEditorDialog(ctk.CTkToplevel):
    """劇本與規則四合一編輯器彈窗容器"""

    def __init__(
        self,
        master: ctk.CTk,
        on_closed_callback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.on_closed_callback = on_closed_callback

        self.title("劇本與規則編輯器 (LoreBox Studio)")
        self.geometry("960x700")
        self.minsize(840, 600)

        self.transient(master)
        self.grab_set()

        self._build_layout()
        register_font_listener(self._apply_fonts)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        t_char = self.tabview.add("1. 角色卡編輯")
        t_scene = self.tabview.add("2. 場景卡編輯")
        t_schema = self.tabview.add("3. 欄位結構 Schema")
        t_prompt = self.tabview.add("4. Prompt 規則編輯")

        self.char_tab = EntityEditorTab(t_char, entity_type="character", dialog_window=self)
        self.scene_tab = EntityEditorTab(t_scene, entity_type="scene", dialog_window=self)
        self.schema_tab = SchemaEditorTab(
            t_schema,
            dialog_window=self,
            on_schema_changed=self._on_schema_updated,
        )
        self.prompt_tab = PromptRulesEditorTab(t_prompt, dialog_window=self)

    def _on_schema_updated(self) -> None:
        """當欄位結構變更時，即時同步刷新角色表單、場景表單與 Prompt 可用變數清單"""
        self.char_tab.reload_all()
        self.scene_tab.reload_all()
        self.prompt_tab.refresh_variable_list()

    def _apply_fonts(self) -> None:
        if not self.winfo_exists():
            return
        self.char_tab.apply_fonts()
        self.scene_tab.apply_fonts()
        self.schema_tab.apply_fonts()
        self.prompt_tab.apply_fonts()

    def _on_close(self) -> None:
        unregister_font_listener(self._apply_fonts)
        if self.on_closed_callback:
            self.on_closed_callback()
        self.destroy()