# 更新日誌 (Changelog)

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