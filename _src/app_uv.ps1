# ==============================================================================
# app_uv.ps1 - uv 環境隔離管理與專屬選單介面
# ==============================================================================

$ProjectRoot = (Get-Item $PSScriptRoot).Parent.FullName
$BinDir      = Join-Path $ProjectRoot "_bin"
$RuntimeDir  = Join-Path $ProjectRoot "_runtime"
$CacheDir    = Join-Path $RuntimeDir "cache"
$VenvDir     = Join-Path $RuntimeDir ".venv"
$UvExe       = Join-Path $BinDir "uv.exe"

# 集中設定 uv 專案隔離環境變數，供本行程與子終端機共用
function Set-ProjectUvEnvironment {
    $env:UV_INSTALL_DIR         = $BinDir
    $env:UV_CACHE_DIR           = $CacheDir
    $env:UV_PYTHON_INSTALL_DIR  = Join-Path $RuntimeDir "python"
    $env:UV_TOOL_DIR            = Join-Path $RuntimeDir "tools"
    $env:UV_PROJECT_ENVIRONMENT = $VenvDir

    if ($env:PATH -notlike "$BinDir*") {
        $env:PATH = "$BinDir;$env:PATH"
    }
}

Set-ProjectUvEnvironment

function Sync-UvVersionToConfig {
    $config = Get-ProjectConfig
    $currentRecorded = $config.Tools.Uv.CurrentVersion
    $actualVer = "未安裝"

    if (Test-Path $UvExe) {
        $rawOut = (& $UvExe --version 2>$null)
        if ($rawOut -match 'uv\s+([0-9]+\.[0-9]+\.[0-9]+)') {
            $actualVer = $Matches[1]
        } else {
            $actualVer = ($rawOut -replace '^uv\s+', '').Trim()
        }
    }

    if ($currentRecorded -ne $actualVer) {
        $config.Tools.Uv.CurrentVersion = $actualVer
        $config.Tools.Uv.LastUpdated    = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
        Save-ProjectConfig -Config $config
    }
}

function Get-UvStatus {
    param([switch]$Short)
    $recordedVer = (Get-ProjectConfig).Tools.Uv.CurrentVersion
    $venvExists  = Test-Path $VenvDir
    $venvStatus  = if ($venvExists) { "已就緒" } else { "未建立" }

    if (Test-Path $UvExe) {
        if ($Short) {
            return "uv: v$recordedVer | .venv: $venvStatus"
        }
        return "uv: v$recordedVer | .venv: $venvStatus | 隔離區: _runtime"
    }
    return "狀態: 尚未安裝 uv"
}

function Install-ProjectUv {
    Write-UiMessage -Message "正在準備下載並安裝 uv 至 _bin ..." -Type Info
    if (-not (Test-Path $BinDir))   { New-Item -ItemType Directory -Path $BinDir   | Out-Null }
    if (-not (Test-Path $CacheDir)) { New-Item -ItemType Directory -Path $CacheDir | Out-Null }

    $tempExtractDir = Join-Path $CacheDir "uv_extract_tmp"
    try {
        $uvUrl   = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
        $tempZip = Join-Path $CacheDir "uv-x86_64-pc-windows-msvc.zip"

        $dlOk = Invoke-ResumableDownload -Url $uvUrl -DestinationPath $tempZip -DisplayName "uv (Windows x64)"
        if (-not $dlOk) {
            Wait-UiPause
            return
        }

        if (Test-Path $tempExtractDir) { Remove-Item -Path $tempExtractDir -Recurse -Force }
        New-Item -ItemType Directory -Path $tempExtractDir | Out-Null

        Write-UiMessage -Message "正在驗證並解壓縮 uv 執行檔..." -Type Info
        Expand-Archive -Path $tempZip -DestinationPath $tempExtractDir -Force

        $extractedExe = Join-Path $tempExtractDir "uv.exe"
        if (-not (Test-Path $extractedExe)) {
            throw "解壓縮內容驗證失敗：找不到 uv.exe。"
        }

        # 逐一搬移覆蓋至 _bin（保留 _bin 內的其他子資料夾如 _bin\llama）
        Get-ChildItem -Path $tempExtractDir -File | ForEach-Object {
            Move-Item -Path $_.FullName -Destination (Join-Path $BinDir $_.Name) -Force
        }

        Remove-Item -Path $tempExtractDir -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item -Path $tempZip -Force -ErrorAction SilentlyContinue

        Set-ProjectUvEnvironment
        Sync-UvVersionToConfig
        Write-UiMessage -Message "uv 已安裝並同步版本至 settings.json" -Type Success
    }
    catch {
        if (Test-Path $tempExtractDir) { Remove-Item -Path $tempExtractDir -Recurse -Force -ErrorAction SilentlyContinue }
        Write-UiMessage -Message "安裝處理失敗：$($_.Exception.Message)" -Type Error
    }
    Wait-UiPause
}

function Update-ProjectUv {
    if (-not (Test-Path $UvExe)) {
        Write-UiMessage -Message "尚未安裝 uv，請先執行安裝。" -Type Warning
        Wait-UiPause
        return
    }

    $oldVer = (Get-ProjectConfig).Tools.Uv.CurrentVersion
    Write-UiMessage -Message "正在更新 uv (目前版本: v$oldVer)..." -Type Info

    try {
        & $UvExe self update
        if ($LASTEXITCODE -ne 0) {
            throw "uv self update 回傳非零狀態碼 ($LASTEXITCODE)，請檢查網路連線或改用「安裝 / 重新安裝 uv」。"
        }

        Sync-UvVersionToConfig
        $newVer = (Get-ProjectConfig).Tools.Uv.CurrentVersion
        Write-UiMessage -Message "版本對照：v$oldVer  --->  v$newVer" -Type Success
    }
    catch {
        Write-UiMessage -Message "更新失敗：$($_.Exception.Message)" -Type Error
    }
    Wait-UiPause
}

function Initialize-UvRuntime {
    if (-not (Test-Path $UvExe)) {
        Write-UiMessage -Message "尚未安裝 uv，請先執行安裝。" -Type Warning
        Wait-UiPause
        return
    }

    $venvArgs = @("venv", $VenvDir)
    if (Test-Path $VenvDir) {
        Write-UiMessage -Message "偵測到 _runtime\.venv 已存在。" -Type Warning
        $confirm = (Read-Host "  是否清空並重新建立虛擬環境？(Y/N)").Trim().ToUpper()
        if ($confirm -ne "Y") {
            Write-UiMessage -Message "已取消重建。" -Type Info
            Wait-UiPause
            return
        }
        $venvArgs += "--clear"
    }

    try {
        Write-UiMessage -Message "正在 _runtime 建立獨立虛擬環境 (.venv)..." -Type Info
        & $UvExe @venvArgs
        if ($LASTEXITCODE -ne 0) {
            throw "建立虛擬環境失敗 (ExitCode: $LASTEXITCODE)。"
        }
        Write-UiMessage -Message "虛擬環境已建立於 _runtime\.venv" -Type Success
    }
    catch {
        Write-UiMessage -Message $_.Exception.Message -Type Error
    }
    Wait-UiPause
}

function Open-IsolatedShell {
    if (-not (Test-Path $UvExe)) {
        Write-UiMessage -Message "尚未安裝 uv，請先執行安裝。" -Type Warning
        Wait-UiPause
        return
    }

    Write-UiMessage -Message "正在開啟已隔離環境變數的開發終端機..." -Type Info
    $pyDir   = Join-Path $RuntimeDir "python"
    $toolDir = Join-Path $RuntimeDir "tools"

    $initCmd = @"
`$env:UV_INSTALL_DIR = '$BinDir'
`$env:UV_CACHE_DIR = '$CacheDir'
`$env:UV_PYTHON_INSTALL_DIR = '$pyDir'
`$env:UV_TOOL_DIR = '$toolDir'
`$env:UV_PROJECT_ENVIRONMENT = '$VenvDir'
if (`$env:PATH -notlike '$BinDir*') { `$env:PATH = '$BinDir;' + `$env:PATH }
Set-Location '$ProjectRoot'
Write-Host '=== AI Game 隔離開發環境 (uv 與 .venv 已掛載至 _runtime) ===' -ForegroundColor Cyan
"@
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $initCmd
}

# --- 模組專屬選單入口 ---
function Open-UvManageMenu {
    $uvOptions = @(
        @{
            Key     = "1"
            Columns = @(
                @{ Text = "安裝 / 重新安裝 uv"; Width = 30; Color = "White" }
                @{ Text = "下載最新正式版並安全部署至 _bin"; Width = 54; Color = "DarkGray" }
            )
            Action  = { Install-ProjectUv }
        },
        @{
            Key     = "2"
            Columns = @(
                @{ Text = "更新 uv 版本"; Width = 30; Color = "White" }
                @{ Text = "執行自我更新並同步版本紀錄至 settings.json"; Width = 54; Color = "DarkGray" }
            )
            Action  = { Update-ProjectUv }
        },
        @{
            Key     = "3"
            Columns = @(
                @{ Text = "初始化隔離虛擬環境"; Width = 30; Color = "White" }
                @{ Text = "於 _runtime\.venv 建立或重建獨立 Python 環境"; Width = 54; Color = "DarkGray" }
            )
            Action  = { Initialize-UvRuntime }
        },
        @{
            Key     = "4"
            Columns = @(
                @{ Text = "開啟隔離開發終端機"; Width = 30; Color = "White" }
                @{ Text = "啟動已掛載 _bin 與 _runtime 變數的 PowerShell"; Width = 54; Color = "DarkGray" }
            )
            Action  = { Open-IsolatedShell }
        }
    )
    $footer = @(
        @{ Key = "0"; Label = "返回上一層"; Action = { return "RETURN" } }
    )
    Show-UiMenu -Title "uv 環境管理" -DynamicSubTitle { @(Get-UvStatus) } -Options $uvOptions -FooterOptions $footer
}