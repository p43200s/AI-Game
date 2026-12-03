# LoreBox (v0.2.0 - 劇本隔離式資料驅動文字角色扮演沙盒引擎)

零全域依賴、全路徑隔離、劇本模組化封裝的本機文字角色扮演沙盒引擎（CustomTkinter 現代化四欄式桌面工作區）。

## 核心特色

* **劇本隔離式封裝架構 (`data/scenarios/<scenario_id>/`)**：每個劇本擁有獨立資料夾，將場景初始狀態（`scene.json`）、專屬欄位結構、角色卡與覆寫提示詞集中管理，徹底隔離奇幻、科幻、修仙等不同世界觀，便於備份與分享；全局通用預設提示詞則統一存放於 `data/default_prompts.json`。
* **雙檔分離 Schema 與 PNG 角色卡封裝**：
  * 將結構定義拆分為劇本專用 `schema_scene.json` 與角色專用 `schema_char.json`，建立新劇本時僅載入極簡通用骨架，其餘數值與屬性由創作者自由擴充。
  * 角色卡採用業界標準 PNG `tEXt` chunk（鍵名 `chara`，Base64 JSON）封裝為 `char_<id>.png`，僅靠 Python 標準庫即可將立繪大頭照與角色設定合而為一（同時相容讀取純 `.json`）。
* **主視窗四欄式工作區**：
  * **左欄（劇本與系統控制）**：動態顯示當前劇本狀態與「更換」選擇器、開始劇本、多筆存檔管理（`儲存進度` / `讀取進度`）、`NSFW` / `Debug` 即時開關，以及「介面外觀」、「自訂工坊」、「環境設定」三大獨立彈窗入口。
  * **中欄（純淨故事發展區）**：完全移除 `/` 斜線指令攔截，輸入框回歸純粹的角色對話與動作描寫，搭配視覺化「重骰」與「撤回」快捷操作按鈕。
  * **右欄（角色鎖定與預留擴充區）**：配置玩家角色卡（或純自訂名稱）與 NPC 互動對象，開局或讀檔後自動鎖定下拉選單確保人設一致；點擊頭像或名稱可開啟唯讀角色詳情視窗，下半部則預留未來掛載好感度、背包與事件進度面板。
  * **下欄（推論引擎手動控制列）**：橫跨底部即時顯示引擎版本、後端、運行狀態與當前模型，提供一鍵「啟動引擎 / 關閉引擎」手動開關，方便預先熱機或釋放顯存。
* **「自訂工坊」四步獨立創作編輯器**：拆分為四個獨立視窗模組，引導創作者依序完成「1. 欄位編輯器 → 2. 劇本編輯器 → 3. 角色編輯器（含 PNG/JPG 大頭照匯入） → 4. 提示詞編輯器（支援動態變數提示與繼承還原）」，儲存後即時熱重載至主視窗。
* **硬體參數自訂與嚴格防呆機制**：環境設定支援一鍵套用預設硬體配置範本，並允許自訂 `ctx_size`（自動 256 倍數對齊）、`max_history_tokens`（強制保留 1024 tokens 安全區）、`gpu_layers`、`batch_size` / `ubatch_size`、Flash Attention 與 KV Cache 量化（`none` / `q8_0` / `q4_0`），在 CPU 後端下自動鎖定 GPU 相關參數。
* **雙軌字型外觀與免安裝環境**：獨立調整「全局介面」與「故事發展區」字型與字級；基於嵌入式 Python（`bin/python/`）與 `llama.cpp` 斷線續傳下載器，開箱即用不污染系統環境。

## 目錄結構

```text
LoreBox/
├── bin/                        # 隔離執行檔與模型區（python/、llama/、models/）
├── data/                       # 遊戲與創作資料區
│   ├── scenarios/              # 劇本隔離封裝總目錄
│   │   └── <scenario_id>/      # 單一劇本資料夾（預設範例：gray_harbor）
│   │       ├── scene.json          # 劇本場景資訊與動態狀態初始值
│   │       ├── schema_scene.json   # 該劇本專用的「劇本/場景欄位結構」
│   │       ├── schema_char.json    # 該劇本專用的「角色欄位結構」
│   │       ├── char_<id>.png       # 劇本專屬角色卡（PNG 內嵌 chara metadata）
│   │       └── prompts.json        # （選用）劇本專屬覆寫 Prompt，缺失時繼承全局預設
│   ├── saves/                  # 多筆對話存檔區（<scenario_id>__<YYYYMMDD_HHMMSS>.json）
│   └── default_prompts.json    # 全局預設 Prompt 模板與核心互動規則
├── _src/                       # 平面化單層原始碼目錄
│   ├── main.py                 # 主程式進入點、設定驗證與預設劇本初始化
│   ├── sys_config.py           # 路徑常數、settings.json（含 HardwareCustom）與目錄讀寫
│   ├── sys_net.py              # HTTP Range 斷線續傳下載器
│   ├── eng_installer.py        # llama.cpp 自動查詢與解壓安裝器
│   ├── eng_server.py           # llama-server 行程生命週期、CLI 組裝與健康檢查
│   ├── png_card.py             # 純標準庫 PNG tEXt ('chara') 角色卡讀寫與預設卡面生成
│   ├── data_templates.py       # 內建極簡預設 Schema、全局 Prompt 與灰港範例劇本生成
│   ├── data_schema.py          # 劇本雙檔 Schema 讀取、繼承式 Prompt 與雙軌變數渲染
│   ├── data_store.py           # 劇本資料夾、PNG/JSON 角色卡與多筆存檔 CRUD 管理
│   ├── llm_client.py           # 動態 Prompt 組裝、Token 計算與 SSE 串流客戶端
│   ├── ui_theme.py             # 雙軌字型（global / chat）、字級縮放與廣播中心
│   ├── ui_app.py               # 主視窗總控（四欄式佈局協調、開局鎖定與非同步推論）
│   ├── ui_app_sidebar.py       # 主視窗左欄（劇本狀況卡片、進度控制、模式開關與功能入口）
│   ├── ui_app_chat.py          # 主視窗中欄（純淨故事發展區、重骰/撤回列與對話輸入列）
│   ├── ui_app_rightbar.py      # 主視窗右欄（玩家/NPC 角色配置、開局鎖定與預留擴充區）
│   ├── ui_app_bottombar.py     # 主視窗下欄（推論引擎與模型狀態列、啟動/關閉引擎按鈕）
│   ├── ui_dialogs_main.py      # 四大輔助彈窗（劇本選擇器、存檔管理、角色詳情、介面外觀）
│   ├── ui_workshop_menu.py     # 自訂工坊入口選單（目標劇本切換與四步工作流導覽）
│   ├── ui_workshop_fields.py   # 自訂工坊步驟 1：欄位編輯器（schema_scene / schema_char）
│   ├── ui_workshop_scene.py    # 自訂工坊步驟 2：劇本編輯器（scenarios 資料夾與動態表單）
│   ├── ui_workshop_char.py     # 自訂工坊步驟 3：角色編輯器（動態表單與 PNG 大頭照封裝）
│   ├── ui_workshop_prompts.py  # 自訂工坊步驟 4：提示詞編輯器（劇本覆寫與變數參考）
│   ├── ui_sys_dialog.py        # 環境設定視窗容器
│   ├── ui_sys_engine.py        # 環境設定分頁 1：llama.cpp 引擎安裝與伺服器控制
│   └── ui_sys_models.py        # 環境設定分頁 2：AI 模型清單與自訂硬體參數編輯器
├── models_catalog.json         # 硬體效能配置範本與推薦模型目錄
├── settings.json               # 全局系統、自訂硬體（HardwareCustom）與雙軌字型設定檔
├── CHANGELOG.md                # 版本更新日誌
├── README.md                   # 專案說明與架構文件
└── start.bat                   # 單一啟動入口