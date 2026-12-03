# 更新日誌 (Changelog)

## [v0.2.0] - 2026-12-03

### 變更與重構 (Changed)
* **劇本隔離式資料夾封裝架構 (`data/scenarios/<scenario_id>/`)**
  * 將原本全局混放的 `data/characters/`、`data/scenes/` 與單一 `schemas.json` 重構為以劇本 ID 隔離的資料夾結構，每個劇本獨立擁有 `scene.json`、`schema_scene.json`、`schema_char.json`、專屬角色卡與選用的 `prompts.json` 覆寫檔。
  * 全局預設提示詞更名為 `data/default_prompts.json`，支援劇本層級的鍵值繼承與覆寫；NSFW 模式關閉時不再注入任何分級限制字眼，保持 System Prompt 純淨。
* **主視窗四欄式工作區佈局重構 (`_src/ui_app.py` & `ui_app_*.py`)**
  * 將主視窗預設尺寸升級為 `1280x800`（最小 `1080x680`），劃分為**左欄**（劇本狀況卡片、開始／存讀檔、NSFW／Debug 開關、三大功能彈窗入口）、**中欄**（純淨故事發展區與重骰／撤回快捷列）、**右欄**（玩家與 NPC 角色配置、大頭照顯示、開局下拉鎖定與未來狀態擴充預留區）及**下欄**（橫跨底部的推論引擎狀態與手動啟動／關閉開關）。
  * 當手動將 Debug 模式由 `ON` 切換為 `OFF` 且推論引擎尚未運行時，自動觸發背景熱機啟動 `llama-server`。
* **雙軌字型外觀系統 (`_src/ui_theme.py`)**
  * 將 `settings.json` 中的 `UIConfig` 拆分為「全局介面（`GlobalFontFamily` / `GlobalFontSize`）」與「故事發展區（`ChatFontFamily` / `ChatFontSize`）」兩組獨立字型與字級設定，並保留舊設定檔自動遷移相容性。

### 新增 (Added)
* **純標準庫 PNG 角色卡封裝引擎 (`_src/png_card.py`)**
  * 僅使用 Python 內建 `zlib`、`struct`、`base64`、`json` 實作 PNG `tEXt` chunk（鍵名 `chara`）讀寫與預設質感卡面生成，將角色設定與頭像圖片封裝為標準 `char_<id>.png`，同時向下相容讀取純 `.json` 角色卡。
* **「自訂工坊」四步獨立編輯器 (`_src/ui_workshop_*.py`)**
  * 新增工坊入口選單（`ui_workshop_menu.py`）與四個獨立視窗編輯器：
    1. `ui_workshop_fields.py`：針對當前劇本分別管理 `schema_scene.json` 與 `schema_char.json` 自訂欄位。
    2. `ui_workshop_scene.py`：管理劇本資料夾新增、複製、刪除與動態場景表單。
    3. `ui_workshop_char.py`：管理劇本專屬角色卡，支援匯入 PNG/JPG/BMP/GIF 大頭照並自動轉檔封裝為 `char_<id>.png`。
    4. `ui_workshop_prompts.py`：編輯劇本專屬 Prompt 模板，動態顯示該劇本所有 `{scene_*}`、`{npc_*}`、`{player_*}` 可用變數並支援一鍵還原繼承全局預設。
* **四大獨立輔助彈窗 (`_src/ui_dialogs_main.py`)**
  * 新增「劇本選擇器 (`ScenarioSelectorDialog`)」、「多筆存檔管理視窗 (`SaveManagerDialog`，支援當前劇本／全部劇本過濾與刪除)」、「唯讀角色詳細資訊視窗 (`CharacterDetailDialog`)」與「介面外觀雙軌預覽視窗 (`AppearanceDialog`)」。
* **環境設定硬體參數自訂與防呆機制 (`_src/ui_sys_models.py` & `_src/eng_server.py`)**
  * 於 `settings.json` 新增 `HardwareCustom` 區塊，支援一鍵套用預設範本後再自由微調 `ctx_size`（自動 256 倍數對齊）、`max_history_tokens`（強制 $\le$ `ctx_size - 1024`）、`gpu_layers`、`batch_size`、`ubatch_size`（強制 $\le$ `batch_size`）、`flash_attn` 與 `kv_cache_quant`，並於儲存後詢問重啟運行中的伺服器。

### 移除 (Removed)
* **移除對話輸入框 `/` 斜線指令攔截機制**
  * 移除 `/save`、`/retry`、`/undo`、`/name` 等文字指令解析，讓中欄輸入框回歸純粹的角色對話與動作輸入，所有控制功能統一由視覺化按鈕與獨立彈窗執行。
* **移除舊版四合一分頁編輯器 (`_src/ui_editor_dialog.py`、`_src/ui_editor_tabs.py`)**
  * 全面由劇本隔離式的「自訂工坊」四步獨立視窗取代。

## [v0.1.0] - 2026-12-03

### 變更與重構 (Changed)
* **專案正式更名為 LoreBox 並重整目錄結構**
  * 將原 `_bin/`、`_models/` 集中至 `bin/`（包含 `bin/python/`、`bin/llama/`、`bin/models/`）。
  * 將原 `_data/` 更名為 `data/`，並將設定檔 `settings.json` 與 `models_catalog.json` 移至專案根目錄。
* **側邊欄緊湊化佈局重構 (`_src/ui_app_sidebar.py`)**
  * 側邊欄寬度調整為 `280px`，整合「場景選擇」、「NPC 角色」、「主角身分」三合一劇本選單，並將對話操作按鈕重排為 2x2 緊湊網格。

### 新增 (Added)
* **完全資料驅動引擎（Templates / Schemas / Prompts）**
  * 新增 `_src/data_templates.py`：啟動時自動檢查並還原缺失的 `schemas.json`、`prompts.json`、預設角色卡（艾琳娜、北境獵人）與預設場景卡（灰港・迷霧提燈酒館）。
  * 新增 `_src/data_schema.py`：支援動態欄位結構、舊版卡片欄位自動遷移（`persona` → `personality`、`world_setting` → `background`）、非破壞性欄位隱藏，以及雙軌模板變數渲染（`{npc_fields_block}` 與 `{npc_<key>}`）。
* **主角與 NPC 共用角色卡機制**
  * 支援選擇任意角色卡作為主角代入設定，或維持「不套用角色卡（自訂名稱）」；開場白支援場景卡 `opening_override` 優先覆寫及 `{player}`、`{scene_name}` 佔位符替換。
* **四合一「劇本與規則編輯器」(`_src/ui_editor_dialog.py` & `_src/ui_editor_tabs.py`)**
  * 整合「角色卡編輯」、「場景卡編輯」、「欄位結構 Schema」與「Prompt 規則編輯」四大分頁，支援熱重載與一鍵還原預設範本。
* **NSFW 無限制模式與 Debug 預覽模式**
  * 側邊欄新增即時開關：開啟 `Debug 模式` 可完全跳過推論引擎，直接於對話區檢視完整組裝的 System Prompt、裁剪歷史、各區塊 Token 估算與可用變數清單。

## [v0.0.3] - 2026-12-02

### 新增 (Added)
* **推理模型（Gemma 4）思考模式控制與串流支援**
  * 新增 `DisableThinking` 與 `ShowThinking` 設定，啟動 `llama-server` 時支援傳入 `--reasoning-budget 0` 關閉思考預算以大幅提升對話回應速度，亦可在模型管理選單透過 `[T]` 鍵隨時切換顯示／隱藏內心思考過程（`reasoning_content` 串流解析）。
* **推薦模型庫擴充 (`_config/models_catalog.json`)**
  * 全面更新推薦模型清單至 **Gemma 4** 系列（涵蓋 E2B、E4B、12B 與 26B A4B MoE，並同時提供標準版與 Uncensored / Abliterated 無限制版本下載連結）。
* **互動防呆與本地模型自動掃描**
  * 在 `game_rp.py` 加入空回覆防呆機制：若 AI 推論失敗或未產生有效回覆，自動撤回當次玩家訊息，確保 `user` / `assistant` 對話結構不被破壞。
  * 模型管理介面支援自動掃描 `_models/` 目錄下未列於目錄的自訂 `.gguf` 檔案並計算檔案大小。

### 變更與重構 (Changed)
* **核心原始碼模組化重構 (`_src/`)**
  * 將原本集中於 `core.py`、`engine_manager.py`、`rp_game.py` 的邏輯拆分為 11 個職責單一的平面化模組：
    * **系統與網路**：`sys_config.py`（路徑與設定讀寫）、`sys_net.py`（HTTP Range 斷線續傳下載器）。
    * **引擎管理**：`eng_installer.py`（GitHub Release 自動查詢與 CUDA 13 / CUDA 12 / Vulkan / CPU 解壓安裝）、`eng_server.py`（伺服器健康檢查、啟動超時與 stderr 錯誤診斷）。
    * **遊戲與推論**：`llm_client.py`（Token 計算與 SSE 串流）、`game_rp.py`（角色扮演主迴圈）、`data_store.py`（角色卡與存檔 I/O）。
    * **介面呈現**：`ui_console.py`（中日文全形寬度對齊與 ANSI 色彩控制）、`ui_menu_game.py`、`ui_menu_sys.py`。
* **啟動器參數優化 (`start.bat`)**
  * 執行 Python 時加上 `-B` 參數（停用產生 `__pycache__` 位元組碼快取），保持 `_src/` 目錄整潔。

## [v0.0.2] - 2026-12-02

### 變更與重構 (Changed)
* **全面轉向純 Python 輕量化架構**
  * 移除所有 PowerShell (`.ps1`/`.psm1`) 模組與 `uv` 虛擬環境管理層，程式碼總量縮減約 60%。
  * `start.bat` 改為初次啟動自動部署 11MB 官方 Python Embeddable 隔離環境，不污染系統全域設定。
  * 僅使用 Python 標準庫（`urllib`、`json`、`subprocess`、`atexit`）實作 HTTP Range 斷線續傳下載器與 `llama-server` 行程生命週期管理。
* **4GB 記憶體硬體調優 (`models_catalog.json`)**
  * 新增 `ultra_low`（極致省流：4GB 系統 RAM / 無獨顯）硬體配置檔，預設啟用 `light`（4GB VRAM）配置。

### 新增 (Added)
* **角色扮演對話核心 (`_src/rp_game.py`)**
  * 支援連接本地 `/v1/chat/completions` 進行即時串流打字機輸出。
  * 串接 `/tokenize` 端點實作基於 `max_history_tokens` 的動態滑動記憶視窗。
  * 新增角色卡系統（內建範例角色 `elena.json`）、存讀檔功能及 `/save`、`/retry`、`/undo`、`/name`、`/quit` 遊戲指令。