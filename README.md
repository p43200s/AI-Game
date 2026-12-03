# LoreBox (v0.1.0 - 輕量化資料驅動文字角色扮演沙盒引擎)

零全域依賴、全路徑隔離、完全資料驅動（Data-Driven）的本機文字角色扮演沙盒引擎（CustomTkinter 現代化桌面介面）。

## 核心特色

* **輕量隔離免安裝環境**：基於 Python 標準庫與嵌入式直譯器（`bin/python/`），首次啟動自動部署並安裝 `customtkinter`，以 `-B` 參數啟動避免產生 `__pycache__`。
* **完全資料驅動（Templates / Schemas / Prompts）**：角色卡、場景卡欄位結構與系統 Prompt 模板全數外置於 `data/` JSON 檔案中，支援熱重載、舊版卡片自動遷移及缺失自動還原。
* **四合一劇本與規則編輯器**：內建視覺化編輯介面，可即時增刪改角色卡、場景卡、自訂動態欄位（Schema）與互動規則模板，並附帶防呆還原機制。
* **主角與 NPC 共用角色卡**：支援套用任意角色卡作為主角身分，或切換為純自訂名稱模式；支援場景專屬開場白覆寫（`opening_override`）。
* **NSFW 模式與 Debug 預覽模式**：側邊欄提供一鍵切換開關；開啟 Debug 模式後無需載入模型即可直接檢視組裝後的完整 System Prompt、各區塊 Token 估算與可用變數清單。
* **4GB 硬體友善與 Gemma 4 支援**：內建 6 階硬體效能配置與斷線續傳模型下載器，支援控制思考預算（`--reasoning-budget 0`）與動態滑動記憶視窗。

## 目錄結構

```text
LoreBox/
├── bin/                    # 隔離執行檔與模型區（python/、llama/、models/）
├── data/                   # 遊戲資料區
│   ├── characters/         # 角色卡 JSON 存放區（NPC 與主角共用）
│   ├── scenes/             # 場景卡 JSON 存放區
│   ├── saves/              # 對話存檔 JSON 存放區
│   ├── schemas.json        # 角色與場景動態欄位結構定義
│   └── prompts.json        # 系統 Prompt 模板與互動規則定義
├── _src/                   # 平面化單層原始碼目錄
│   ├── main.py             # 主程式進入點與預設範本初始化
│   ├── sys_config.py       # 路徑常數、settings.json 與 models_catalog.json 讀寫
│   ├── sys_net.py          # HTTP Range 斷線續傳下載器
│   ├── eng_installer.py    # llama.cpp 自動查詢與解壓安裝器
│   ├── eng_server.py       # llama-server 行程生命週期與健康檢查
│   ├── data_templates.py   # 內建預設範本（schemas、prompts、預設角色與場景）
│   ├── data_schema.py      # 動態 Schema 解析、舊欄位遷移與雙軌變數渲染引擎
│   ├── data_store.py       # 角色卡、場景卡與存檔 I/O 管理
│   ├── llm_client.py       # 動態 Prompt 組裝、Token 計算與 SSE 串流客戶端
│   ├── ui_theme.py         # 全局字型、字級縮放與 UI 樣式廣播中心
│   ├── ui_app.py           # 主視窗總控（劇本狀態、Debug 預覽與非同步推論協調）
│   ├── ui_app_sidebar.py   # 主視窗左側側邊欄（劇本配置、模式開關、2x2 控制網格）
│   ├── ui_app_chat.py      # 主視窗右側互動區（狀態列、對話框、輸入列）
│   ├── ui_editor_dialog.py # 四合一「劇本與規則編輯器」視窗容器
│   ├── ui_editor_tabs.py   # 劇本與規則編輯器四大分頁實作
│   ├── ui_sys_dialog.py    # 系統與模型管理視窗容器
│   ├── ui_sys_engine.py    # 系統管理分頁 1：llama.cpp 引擎與伺服器控制
│   └── ui_sys_models.py    # 系統管理分頁 2：AI 模型清單與硬體配置
├── models_catalog.json     # 硬體效能配置與推薦模型目錄
├── settings.json           # 全局系統與遊戲設定檔
├── CHANGELOG.md            # 版本更新日誌
├── README.md               # 專案說明與架構設計基準
└── start.bat               # 單一啟動入口
```

## 遊戲內可用指令

| 指令 | 功能說明 |
| --- | --- |
| /save | 手動儲存目前對話進度至 data/saves/ |
| /retry | 清除 AI 上一句回覆並重新生成（Debug 模式下則重新輸出預覽） |
| /undo | 撤回上一輪對話（包含你的發言與 AI 回覆） |
| /name 新名字 | 在未套用主角角色卡時，即時變更玩家稱呼並寫入設定檔 |