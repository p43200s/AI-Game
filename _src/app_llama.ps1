# ==============================================================================
# app_llama.ps1 - llama.cpp 獨立引擎隔離管理與專屬選單介面
# ==============================================================================

$ProjectRoot = (Get-Item $PSScriptRoot).Parent.FullName
$BinDir      = Join-Path $ProjectRoot "_bin"
$RuntimeDir  = Join-Path $ProjectRoot "_runtime"
$CacheDir    = Join-Path $RuntimeDir "cache"
$LlamaDir    = Join-Path $BinDir "llama"
$ModelsDir   = Join-Path $ProjectRoot "_models"
$LlamaServer = Join-Path $LlamaDir "llama-server.exe"

# 確保基礎資料夾存在
if (-not (Test-Path $ModelsDir)) { New-Item -ItemType Directory -Path $ModelsDir | Out-Null }
if (-not (Test-Path $CacheDir))  { New-Item -ItemType Directory -Path $CacheDir  | Out-Null }

# 精準取得屬於本專案路徑的 llama-server 行程，避免誤判或誤殺外部同名程式
function Get-ProjectLlamaProcess {
    return @(Get-Process -Name "llama-server" -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -and ([System.IO.Path]::GetFullPath($_.Path) -ieq [System.IO.Path]::GetFullPath($LlamaServer))
    })
}

function Get-LlamaStatus {
    $cfg     = (Get-ProjectConfig).Tools.LlamaCpp
    $ver     = $cfg.CurrentVersion
    $backend = $cfg.Backend

    if (Test-Path $LlamaServer) {
        $procs    = Get-ProjectLlamaProcess
        $runState = if ($procs.Count -gt 0) { "運行中 | API: http://127.0.0.1:$($cfg.Port)/v1" } else { "已就緒 (待機)" }
        return "llama.cpp: $ver ($backend) | 狀態: $runState"
    }
    return "狀態: 尚未安裝 llama.cpp"
}

function Invoke-DownloadAndExtractLlama {
    param(
        [Parameter(Mandatory = $true)]
        [ValidateSet("CUDA13", "CUDA12", "Vulkan", "CPU")]
        [string]$BackendType
    )

    $tempExtractDir = Join-Path $CacheDir "llama_extract_tmp"
    $tempZip        = $null
    $tempCudaZip    = $null

    Write-UiMessage -Message "正在向 GitHub 查詢最新的 llama.cpp 正式發行版本..." -Type Info
    try {
        # 取得最近 15 筆 Releases，過濾出真正包含 Windows 預編譯檔 (bin-win-) 的最新正式版
        $apiUrl   = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=15"
        $headers  = @{ "User-Agent" = "AI-Game-Launcher" }
        $releases = Invoke-RestMethod -Uri $apiUrl -Headers $headers -TimeoutSec 15

        $release = $releases | Where-Object {
            -not $_.draft -and ($_.assets | Where-Object { $_.name -match "bin-win-.*-x64\.zip$" })
        } | Select-Object -First 1

        if (-not $release) {
            throw "在最近 15 筆 GitHub Releases 中找不到包含 Windows 執行檔的正式版本。"
        }

        $tagName = $release.tag_name
        Write-UiMessage -Message "已鎖定最新正式版本：$tagName" -Type Info

        # 根據玩家選擇的後端匹配對應的 Windows x64 主程式壓縮檔
        $mainPattern = switch ($BackendType) {
            "CUDA13" { "bin-win-cuda-13\.[0-9]+-x64\.zip$" }
            "CUDA12" { "bin-win-cuda-12\.[0-9]+-x64\.zip$" }
            "Vulkan" { "bin-win-vulkan-x64\.zip$" }
            "CPU"    { "bin-win-cpu-x64\.zip$" }
        }

        $mainAsset = $release.assets | Where-Object { $_.name -match $mainPattern -and $_.name -notmatch "^cudart-" } | Select-Object -First 1
        if (-not $mainAsset) {
            $availWin = ($release.assets | Where-Object { $_.name -match "win.*x64\.zip$" } | ForEach-Object { $_.name }) -join ", "
            throw "在版本 $tagName 中找不到符合 $BackendType 的壓縮包。該版本可用的 Windows 檔案有：[$availWin]"
        }

        $tempZip = Join-Path $CacheDir $mainAsset.name

        # 1. 下載主程式壓縮檔
        $dlOk = Invoke-ResumableDownload -Url $mainAsset.browser_download_url -DestinationPath $tempZip -DisplayName $mainAsset.name
        if (-not $dlOk) {
            Wait-UiPause
            return
        }

        # 2. 若選擇 CUDA13 或 CUDA12，額外匹配並下載對應版本的 NVIDIA CUDA Runtime DLLs (cudart)
        if ($BackendType -in @("CUDA13", "CUDA12")) {
            $cudartPattern = if ($BackendType -eq "CUDA13") {
                "cudart-llama-bin-win-cuda-13\.[0-9]+-x64\.zip$"
            } else {
                "cudart-llama-bin-win-cuda-12\.[0-9]+-x64\.zip$"
            }

            $cudartAsset = $release.assets | Where-Object { $_.name -match $cudartPattern } | Select-Object -First 1
            if ($cudartAsset) {
                $tempCudaZip = Join-Path $CacheDir $cudartAsset.name
                $cudaOk = Invoke-ResumableDownload -Url $cudartAsset.browser_download_url -DestinationPath $tempCudaZip -DisplayName $cudartAsset.name
                if (-not $cudaOk) {
                    Wait-UiPause
                    return
                }
            } else {
                Write-UiMessage -Message "提示：版本 $tagName 未提供獨立的 cudart 壓縮包（可能已內建於主程式中），將直接解壓主程式。" -Type Warning
            }
        }

        # 3. 安全解壓縮：先解壓至暫存區並驗證執行檔完整，避免中途失敗導致原有引擎遺失
        if (Test-Path $tempExtractDir) { Remove-Item -Path $tempExtractDir -Recurse -Force }
        New-Item -ItemType Directory -Path $tempExtractDir | Out-Null

        Write-UiMessage -Message "正在驗證並解壓縮主程式..." -Type Info
        Expand-Archive -Path $tempZip -DestinationPath $tempExtractDir -Force

        if ($null -ne $tempCudaZip -and (Test-Path $tempCudaZip)) {
            Write-UiMessage -Message "正在解壓縮 CUDA 執行期函式庫..." -Type Info
            Expand-Archive -Path $tempCudaZip -DestinationPath $tempExtractDir -Force
        }

        $verifiedExe = Join-Path $tempExtractDir "llama-server.exe"
        if (-not (Test-Path $verifiedExe)) {
            throw "解壓縮內容驗證失敗：找不到 llama-server.exe，已保留您原有的引擎版本。"
        }

        # 4. 確認新版本已完整就緒後，才關閉本專案運行中的舊行程並替換目錄
        $procs = Get-ProjectLlamaProcess
        if ($procs.Count -gt 0) {
            Write-UiMessage -Message "偵測到本專案的 llama-server 正在運行，先自動關閉以進行替換..." -Type Warning
            $procs | Stop-Process -Force
            Start-Sleep -Milliseconds 500
        }

        if (Test-Path $LlamaDir) { Remove-Item -Path $LlamaDir -Recurse -Force }
        Move-Item -Path $tempExtractDir -Destination $LlamaDir -Force

        # 清理下載快取壓縮包
        if ($tempZip -and (Test-Path $tempZip))         { Remove-Item -Path $tempZip -Force -ErrorAction SilentlyContinue }
        if ($tempCudaZip -and (Test-Path $tempCudaZip)) { Remove-Item -Path $tempCudaZip -Force -ErrorAction SilentlyContinue }

        # 更新 settings.json
        $config = Get-ProjectConfig
        $config.Tools.LlamaCpp.CurrentVersion = $tagName
        $config.Tools.LlamaCpp.Backend        = $BackendType
        $config.Tools.LlamaCpp.LastUpdated    = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
        Save-ProjectConfig -Config $config

        Write-UiMessage -Message "llama.cpp ($tagName - $BackendType) 已成功安裝！" -Type Success
    }
    catch {
        if (Test-Path $tempExtractDir) { Remove-Item -Path $tempExtractDir -Recurse -Force -ErrorAction SilentlyContinue }
        Write-UiMessage -Message "安裝處理失敗：$($_.Exception.Message)" -Type Error
    }
    Wait-UiPause
}

# --- 子選單：讓玩家自行選擇運算硬體版本（四欄式對齊） ---
function Open-LlamaInstallMenu {
    $cfg          = (Get-ProjectConfig).Tools.LlamaCpp
    $isInstalled  = Test-Path $LlamaServer
    $currBackend  = $cfg.Backend

    $backends = @(
        @{ Key = "1"; Type = "CUDA13"; Name = "NVIDIA 現代顯卡 (CUDA 13)"; Desc = "適合 RTX 20～50 系列 (RTX 50 首選)" },
        @{ Key = "2"; Type = "CUDA12"; Name = "NVIDIA 通用顯卡 (CUDA 12)"; Desc = "適合 GTX 10～RTX 40 系列 (驅動相容性最高)" },
        @{ Key = "3"; Type = "Vulkan"; Name = "AMD / Intel / 舊款顯卡 (Vulkan)"; Desc = "跨廠牌 GPU 硬體加速 (GTX 900 系列亦適用)" },
        @{ Key = "4"; Type = "CPU";    Name = "純處理器版本 (CPU)"; Desc = "無獨立顯示卡時使用，相容性最高" }
    )

    $installOptions = @()
    foreach ($b in $backends) {
        $isCurrent = ($isInstalled -and ($currBackend -eq $b.Type))
        $tagText   = if ($isCurrent) { "[目前]" } else { "" }

        $capturedType = $b.Type
        $installOptions += @{
            Key     = $b.Key
            Columns = @(
                @{ Text = $b.Name; Width = 33; Color = "White" }
                @{ Text = $b.Desc; Width = 44; Color = "DarkGray" }
                @{ Text = $tagText; Width = 8; Color = "Green" }
            )
            Action  = {
                Invoke-DownloadAndExtractLlama -BackendType $capturedType
                return "RETURN"
            }.GetNewClosure()
        }
    }

    $footer = @(
        @{ Key = "0"; Label = "取消並返回"; Action = { return "RETURN" } }
    )
    Show-UiMenu -Title "選擇 llama.cpp 硬體加速版本" -SubTitle "請依據您的顯示卡型號與驅動新舊選擇對應引擎" -Options $installOptions -FooterOptions $footer
}

function Start-LlamaTestServer {
    if (-not (Test-Path $LlamaServer)) {
        Write-UiMessage -Message "尚未安裝 llama.cpp，請先執行下載安裝。" -Type Warning
        Wait-UiPause
        return
    }

    $runningProcs = Get-ProjectLlamaProcess
    if ($runningProcs.Count -gt 0) {
        Write-UiMessage -Message "本專案的 llama-server 已經在運行中 (PID: $($runningProcs[0].Id))。" -Type Warning
        Wait-UiPause
        return
    }

    $mCfg   = Get-ModelConfigSection
    $models = @(Get-ChildItem -Path $ModelsDir -Filter "*.gguf" -ErrorAction SilentlyContinue)
    if ($models.Count -eq 0) {
        Write-UiMessage -Message "在 _models 資料夾中找不到任何 .gguf 模型檔案！" -Type Warning
        Write-Host "  請前往「選項 -> AI 模型管理」下載模型，或手動將 .gguf 放入：$ModelsDir" -ForegroundColor Gray
        Wait-UiPause
        return
    }

    # 優先使用玩家指定的 ActiveModel；若尚未指定或檔案已被移除，則自動選取第一個並更新設定
    $targetModel = $null
    if (-not [string]::IsNullOrWhiteSpace($mCfg.ActiveModel)) {
        $candidatePath = Join-Path $ModelsDir $mCfg.ActiveModel
        if (Test-Path $candidatePath) {
            $targetModel = Get-Item $candidatePath
        }
    }
    if ($null -eq $targetModel) {
        $targetModel = $models[0]
        Set-ActiveModelFile -FileName $targetModel.Name
    }

    $config  = Get-ProjectConfig
    $cfg     = $config.Tools.LlamaCpp
    $profile = Get-ActiveHardwareProfile
    $ngl     = if ($cfg.Backend -eq "CPU") { 0 } else { $profile.gpu_layers }

    # 確保 settings.json 與實際啟動的硬體配置參數保持同步
    if ($cfg.ContextSize -ne $profile.ctx_size -or $cfg.GpuLayers -ne $ngl) {
        $config.Tools.LlamaCpp.ContextSize = $profile.ctx_size
        $config.Tools.LlamaCpp.GpuLayers   = $ngl
        Save-ProjectConfig -Config $config
    }

    Write-UiMessage -Message "正在啟動本地推論伺服器..." -Type Info
    Write-Host "  載入模型 : $($targetModel.Name)" -ForegroundColor Yellow
    Write-Host "  硬體配置 : $($profile.name) (Context: $($profile.ctx_size), GPU Layers: $ngl)" -ForegroundColor Cyan
    Write-Host "  API 端點 : http://127.0.0.1:$($cfg.Port)/v1" -ForegroundColor Green

    $argsList = @(
        "-m", "`"$($targetModel.FullName)`"",
        "--host", "127.0.0.1",
        "--port", $cfg.Port,
        "-c", $profile.ctx_size,
        "-ngl", $ngl
    )

    if ($profile.extra_args -and $profile.extra_args.Count -gt 0) {
        $argsList += $profile.extra_args
    }

    Start-Process -FilePath $LlamaServer -ArgumentList $argsList
    Write-UiMessage -Message "伺服器已在獨立視窗啟動！" -Type Success
    Wait-UiPause
}

function Stop-LlamaServer {
    $procs = Get-ProjectLlamaProcess
    if ($procs.Count -gt 0) {
        $procs | Stop-Process -Force
        Write-UiMessage -Message "已關閉本專案背景運行的 llama-server。" -Type Success
    } else {
        Write-UiMessage -Message "目前沒有正在運行的本專案 llama-server。" -Type Info
    }
    Wait-UiPause
}

# --- 模組專屬選單入口 ---
function Open-LlamaManageMenu {
    $llamaOptions = @(
        @{
            Key     = "1"
            Columns = @(
                @{ Text = "下載 / 切換 llama.cpp 版本"; Width = 32; Color = "White" }
                @{ Text = "選擇 CUDA 13 / CUDA 12 / Vulkan / CPU"; Width = 52; Color = "DarkGray" }
            )
            Action  = { Open-LlamaInstallMenu }
        },
        @{
            Key     = "2"
            Columns = @(
                @{ Text = "啟動推論伺服器 (測試)"; Width = 32; Color = "White" }
                @{ Text = "載入目前啟用的 GGUF 模型與硬體配置"; Width = 52; Color = "DarkGray" }
            )
            Action  = { Start-LlamaTestServer }
        },
        @{
            Key     = "3"
            Columns = @(
                @{ Text = "停止推論伺服器"; Width = 32; Color = "White" }
                @{ Text = "關閉本專案 llama-server 並釋放 VRAM"; Width = 52; Color = "DarkGray" }
            )
            Action  = { Stop-LlamaServer }
        }
    )
    $footer = @(
        @{ Key = "0"; Label = "返回上一層"; Action = { return "RETURN" } }
    )
    Show-UiMenu -Title "llama.cpp 引擎管理" -DynamicSubTitle { @(Get-LlamaStatus) } -Options $llamaOptions -FooterOptions $footer
}