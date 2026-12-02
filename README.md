# AI Game (v0.0.4 - 輕量化純 Python GUI 架構)

零全域依賴、全路徑隔離、專為 4GB 起跳硬體優化的本機角色扮演 AI 遊戲啟動器（CustomTkinter 現代化桌面介面）。

## 核心特色

* **輕量隔離免安裝環境**：基於 Python 標準庫與嵌入式直譯器（`_bin/python/`），首次啟動自動部署並安裝 `customtkinter`，以 `-B` 參數啟動避免產生 `__pycache__`。
* **多後端引擎一鍵部署**：內建 GitHub Release 自動查詢與 HTTP Range 斷線續傳下載器，支援一鍵安裝及切換 `llama.cpp`（CUDA 13 / CUDA 12 / Vulkan / CPU）。
* **4GB 硬體友善設計**：內建 6 階硬體配置（從「極致省流 4GB RAM 無獨顯」到「旗艦 24GB+ VRAM」），自動套用 Context 長度、GPU 層數與 Q8 KV Cache 量化參數，並依 Token 預算動態裁剪對話記憶。
* **完整 Gemma 4 模型與思考控制**：內建 Gemma 4 全系列一鍵下載，支援開關模型思考預算（`--reasoning-budget 0`）與即時串流顯示內心思考過程（`ShowThinking`）。
* **即時字型與字級縮放**：左側側邊欄支援即時切換顯示字型與字體大小（`10pt ~ 26pt`），所有視窗同步套用並自動寫入 `settings.json`。

## 目錄結構

```text
AI_Game
├── _bin/                 # 隔離執行檔區（python/ 嵌入式直譯器、llama/ 推論引擎）
├── _config/              # 專案設定檔（settings.json）與硬體/模型目錄（models_catalog.json）
├── _data/                # 角色卡（characters/）與玩家存檔（saves/）
├── _models/              # 本地 .gguf 模型存放區（支援自動掃描自訂模型）
├── _src/                 # 平面化模組原始碼
│   ├── main.py           # 主程式進入點與設定檢查
│   ├── sys_config.py     # 路徑定義、設定檔與硬體配置讀寫
│   ├── sys_net.py        # HTTP Range 斷線續傳下載器
│   ├── eng_installer.py  # llama.cpp 自動查詢與解壓安裝器
│   ├── eng_server.py     # llama-server 行程生命週期與健康檢查
│   ├── llm_client.py     # Token 精準計算與 SSE 串流推論客戶端
│   ├── data_store.py     # 角色卡載入與對話進度存讀檔
│   ├── ui_theme.py       # 全局字型、字級縮放與 UI 樣式廣播中心
│   ├── ui_app.py         # 主視窗總控（遊戲狀態與非同步推論協調）
│   ├── ui_app_sidebar.py # 主視窗左側側邊欄（角色、指令、字型控制）
│   ├── ui_app_chat.py    # 主視窗右側互動區（狀態列、對話框、輸入列）
│   ├── ui_sys_dialog.py  # 系統與模型管理視窗容器（共用進度條與鎖定）
│   ├── ui_sys_engine.py  # 系統管理分頁 1：llama.cpp 引擎與伺服器控制
│   └── ui_sys_models.py  # 系統管理分頁 2：AI 模型清單與硬體配置
├── CHANGELOG.md          # 版本更新日誌
├── README.md             # 專案說明與架構設計基準
└── start.bat             # 單一啟動入口
```

## 架構與開發設計基準 (Architecture & Coding Standards)

未來進行功能擴充、除錯或重構時，請遵循以下設計基準：

1. **平面化單層目錄與前綴命名 (`_src/`)**：
    - `_src/` 維持單層結構，不建立巢狀 Python Package 子目錄，確保模組間可直接平面匯入並兼容 `start.bat` 的 `-B` 無快取啟動模式。 
    - 依職責採用固定前綴命名：`sys_*`（系統與網路底層）、`eng_*`（推論引擎與行程管理）、`llm_*`（模型推論與 Token 計算）、`data_*`（角色與存檔 I/O）、`ui_theme.py`（樣式與字型中心）、`ui_app*`（主視窗元件）、`ui_sys*`（系統管理彈窗元件）。
2. **單一職責與容器／元件分離**：
    - 視窗容器（`ui_app.py`、`ui_sys_dialog.py`）僅負責組裝子面板、管理跨面板狀態與執行緒協調，不直接堆疊大量底層元件排版細節。
    - 每個視覺區塊獨立為元件或分頁類別（如 `AppSidebar`、`AppChatArea`、`EngineManagerTab`、`ModelsManagerTab`），透過 callback 函式與外層溝通，降低耦合度以利單獨除錯。
3. **非同步執行緒與 UI 執行緒隔離**：
    - 所有網路下載（`resumable_download`）、引擎安裝、伺服器啟動等待與 LLM SSE 串流皆必須在 `threading.Thread(..., daemon=True)` 背景執行緒執行，禁止阻塞 Tkinter 主迴圈。
    - 背景執行緒更新畫面或彈出對話框時，一律透過 `widget.after(0, ...)` 排程回主執行緒執行，並搭配 `is_busy` 狀態鎖定互斥操作按鈕。
4. **集中式字型與狀態持久化**：
    - 所有 UI 元件字型必須透過 `ui_theme.make_font(offset, bold)` 取得，並實作 `apply_fonts()` 方法訂閱字型變更通知，確保調整 `UIConfig`（`FontFamily` / `FontSize`）時全介面即時同步生效。
    - 所有可變狀態（硬體配置、模型選擇、玩家名稱、字型設定）統一透過 `sys_config.load_settings()` 與 `save_settings()` 讀寫 `_config/settings.json`。

## 遊戲內可用指令

|指令|功能說明|
|---|---|
|`/save`|手動儲存目前對話進度至 `_data/saves/`|
|`/retry`|清除 AI 上一句回覆並重新生成|
|`/undo`|撤回上一輪對話（包含你的發言與 AI 回覆）|
|`/name 新名字`|即時變更玩家稱呼並寫入設定檔|