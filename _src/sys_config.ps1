# ==============================================================================
# sys_config.ps1 - 設定檔嚴格驗證與讀寫模組
# ==============================================================================

$ProjectRoot       = (Get-Item $PSScriptRoot).Parent.FullName
$ConfigDir         = Join-Path $ProjectRoot "_config"
$ConfigPath        = Join-Path $ConfigDir "settings.json"
$ModelsCatalogPath = Join-Path $ConfigDir "models_catalog.json"

function Get-ProjectConfig {
    if (-not (Test-Path -Path $ConfigPath -PathType Leaf)) {
        throw "找不到必要的設定檔：$ConfigPath`n請確認 _config\settings.json 是否存在且未遺失。"
    }

    try {
        $rawContent = Get-Content -Path $ConfigPath -Raw -Encoding UTF8
        if ([string]::IsNullOrWhiteSpace($rawContent)) {
            throw "設定檔內容為空。"
        }
        return ($rawContent | ConvertFrom-Json)
    }
    catch {
        throw "讀取或解析 settings.json 失敗（請檢查 JSON 語法是否正確）：`n$_"
    }
}

function Save-ProjectConfig {
    param (
        [Parameter(Mandatory = $true)]
        $Config
    )
    if (-not (Test-Path -Path $ConfigPath -PathType Leaf)) {
        throw "寫入失敗，找不到設定檔：$ConfigPath"
    }
    
    $json = $Config | ConvertTo-Json -Depth 5
    [System.IO.File]::WriteAllText($ConfigPath, $json, [System.Text.UTF8Encoding]::new($true))
}

function Get-ModelsCatalog {
    if (-not (Test-Path -Path $ModelsCatalogPath -PathType Leaf)) {
        throw "找不到模型清單設定檔：$ModelsCatalogPath`n請確認 _config\models_catalog.json 是否存在且未遺失。"
    }

    try {
        $rawContent = Get-Content -Path $ModelsCatalogPath -Raw -Encoding UTF8
        if ([string]::IsNullOrWhiteSpace($rawContent)) {
            throw "models_catalog.json 內容為空。"
        }
        $catalog = $rawContent | ConvertFrom-Json
        if (-not $catalog.HardwareProfiles -or -not $catalog.RecommendedModels) {
            throw "models_catalog.json 缺少必要的 HardwareProfiles 或 RecommendedModels 節點。"
        }
        return $catalog
    }
    catch {
        throw "讀取或解析 models_catalog.json 失敗（若您曾手動編輯，請檢查 JSON 逗號與括號語法）：`n$_"
    }
}