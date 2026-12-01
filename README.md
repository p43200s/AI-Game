# AI Game

零全域依賴、全路徑隔離的本機 AI 推論與環境啟動器。透過單一腳本即可在 Windows 環境中自動部署 Python 隔離環境、硬體加速推論引擎與大型語言模型（GGUF）。

## 核心特色

* **完全隔離架構**：所有執行檔、套件快取、虛擬環境與模型皆鎖定於專案目錄內，不污染系統全域環境。
* **多硬體推論支援**：整合 `llama.cpp`，支援 CUDA 13、CUDA 12、Vulkan 與純 CPU 運算，並內建五段式 VRAM 效能配置。
* **一站式模型管理**：內建精選模型目錄與 HTTP 斷線續傳下載器，支援自訂 HuggingFace 連結匯入與一鍵啟用/刪除。
* **終端機互動選單**：支援方向鍵選取、分頁瀏覽、快捷鍵操作，並具備視窗關閉自動清理背景行程的安全機制。

## 目錄結構

```text
AI_GAME
├── _bin/           # 獨立執行檔部署區（uv.exe、llama.cpp）
├── _config/        # 專案設定檔（settings.json）與模型硬體目錄（models_catalog.json）
├── _models/        # 本地 .gguf 模型存放區
├── _runtime/       # 隔離執行期環境（.venv、Python、快取與工具）
├── _src/           # 核心 PowerShell 模組與介面邏輯
└── start.bat       # 專案主啟動入口
```

## 快速開始

1. 雙擊執行根目錄下的 **`start.bat`** 開啟主控台選單。
2. 進入 **`[ O ] 選項`** 進行初始環境建置：
   * **uv 管理**：下載 `uv` 並初始化 `_runtime\.venv` 隔離環境。
   * **llama.cpp 管理**：依據顯示卡選擇對應版本（CUDA 13 / CUDA 12 / Vulkan / CPU）自動下載部署。
   * **AI 模型管理**：選擇硬體效能配置，並下載或匯入 `.gguf` 模型。
3. 完成後，即可於 `llama.cpp 管理` 中啟動本地 OpenAI 相容推論伺服器（預設端點：`http://127.0.0.1:8080/v1`）。

## 開發者工具

若需匯出專案結構與核心原始碼快照以供檢視或備份，可執行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File _src\dev_code_dump.ps1
```