# 更新日誌 (Changelog)

## [v0.0.1] - 2026-12-01

### 新增 (Added)
* **專案基礎與啟動器 (`start.bat`, `main.ps1`)**
  * 建立單一入口啟動腳本，自動初始化隔離目錄並透過 `conhost.exe` 啟動主控台。
  * 實作 Win32 `SetConsoleCtrlHandler` 視窗關閉攔截與路徑精準比對，退出時自動安全清理本專案背景運行的 `llama-server.exe`。
* **終端機互動 UI 引擎 (`sys_ui.psm1`)**
  * 支援全形/半形字寬精準對齊、無閃爍局部重繪、方向鍵游標選取、分頁切換與快捷鍵直達。
* **共用斷線續傳下載引擎 (`sys_downloader.ps1`)**
  * 實作 HTTP Range 續傳與 `.part` 暫存驗證機制，支援大型檔案下載進度條與即時速率顯示。
* **Python 隔離環境管理 (`app_uv.ps1`)**
  * 整合 `uv` 自動安裝、自我更新與 `_runtime\.venv` 虛擬環境建置，支援一鍵開啟已掛載隔離變數的開發終端機。
* **`llama.cpp` 引擎管理 (`app_llama.ps1`)**
  * 支援自動抓取最新正式版 Release（CUDA 13 / CUDA 12 / Vulkan / CPU）與對應 `cudart` 函式庫，並採用暫存驗證後原子替換目錄。
  * 提供本機推論 API 測試伺服器的一鍵啟動與停止功能。
* **AI 模型與硬體配置中心 (`app_models.ps1`, `models_catalog.json`)**
  * 內建 Gemma 4 系列推薦模型目錄與五段式 VRAM 效能配置（純 CPU 至旗艦 24GB+）。
  * 支援自訂網址匯入（自動轉換 HuggingFace `/blob/` 連結並具備 404 自動偵測可用檔案容錯）、模型切換與快捷刪除。
* **設定檔驗證與開發輔助 (`sys_config.ps1`, `dev_code_dump.ps1`)**
  * 建立 `settings.json` 與 `models_catalog.json` 嚴格讀寫驗證機制，並提供專案原始碼快照匯出腳本。