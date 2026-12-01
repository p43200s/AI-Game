# ==============================================================================
# app_models.ps1 - AI 模型下載、自訂網址匯入、本地管理與硬體配置模組
# ==============================================================================

$ProjectRoot = (Get-Item $PSScriptRoot).Parent.FullName
$ModelsDir   = Join-Path $ProjectRoot "_models"

if (-not (Test-Path $ModelsDir)) { New-Item -ItemType Directory -Path $ModelsDir | Out-Null }

# ==============================================================================
# 1. 設定讀取與狀態輔助函式
# ==============================================================================
function Get-ModelConfigSection {
    $config = Get-ProjectConfig
    if (-not ($config.PSObject.Properties.Name -contains "ModelConfig")) {
        $defaultModelCfg = [PSCustomObject]@{
            ActiveModel     = ""
            HardwareProfile = "medium"
        }
        $config | Add-Member -MemberType NoteProperty -Name "ModelConfig" -Value $defaultModelCfg
        Save-ProjectConfig -Config $config
    }
    return $config.ModelConfig
}

function Get-ActiveHardwareProfile {
    $mCfg     = Get-ModelConfigSection
    $catalog  = Get-ModelsCatalog
    $profiles = $catalog.HardwareProfiles
    $key      = $mCfg.HardwareProfile

    if ($profiles.PSObject.Properties.Name -contains $key) {
        return $profiles.$key
    }

    # 若玩家在 settings.json 填寫的 key 已從 models_catalog.json 移除，自動退回第一個可用配置
    $firstProp = $profiles.PSObject.Properties | Select-Object -First 1
    if ($null -ne $firstProp) {
        return $firstProp.Value
    }
    throw "models_catalog.json 中沒有任何有效的 HardwareProfiles 設定。"
}

function Get-ModelManagerStatus {
    $mCfg       = Get-ModelConfigSection
    $profile    = Get-ActiveHardwareProfile
    $activeName = if ([string]::IsNullOrWhiteSpace($mCfg.ActiveModel)) {
        "尚未選擇"
    } elseif (Test-Path (Join-Path $ModelsDir $mCfg.ActiveModel)) {
        $mCfg.ActiveModel
    } else {
        "$($mCfg.ActiveModel) (檔案遺失)"
    }
    return "使用中模型: $activeName | 配置: $($profile.name)"
}

function Set-ActiveModelFile {
    param([string]$FileName)
    $null   = Get-ModelConfigSection
    $config = Get-ProjectConfig
    $config.ModelConfig.ActiveModel = $FileName
    Save-ProjectConfig -Config $config
}

function Resolve-HuggingFaceRepoGgufFiles {
    param([string]$Url)

    if ($Url -match '^https?://huggingface\.co/([^/]+/[^/]+)/') {
        $repoId = $Matches[1]
        $apiUrl = "https://huggingface.co/api/models/$repoId"
        try {
            $meta = Invoke-RestMethod -Uri $apiUrl -Headers @{ "User-Agent" = "AI-Game-Launcher" } -TimeoutSec 10
            $ggufList = @($meta.siblings | Where-Object { $_.rfilename -match '\.gguf$' } | ForEach-Object { $_.rfilename })
            return [PSCustomObject]@{
                RepoId = $repoId
                Files  = $ggufList
            }
        }
        catch {
            return $null
        }
    }
    return $null
}

# ==============================================================================
# 2. 下載模型與自訂網址匯入
# ==============================================================================
function Invoke-DownloadModelFromUrl {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Url,
        [Parameter(Mandatory = $true)]
        [string]$FileName,
        [string]$DisplayName = ""
    )

    if ([string]::IsNullOrWhiteSpace($DisplayName)) { $DisplayName = $FileName }
    $destPath = Join-Path $ModelsDir $FileName

    if (Test-Path $destPath) {
        $sizeGB = [Math]::Round((Get-Item $destPath).Length / 1GB, 2)
        Write-UiMessage -Message "模型檔案已存在：$FileName ($sizeGB GB)" -Type Warning
        $ans = (Read-Host "  是否將此模型設為目前使用中模型？(Y/N)").Trim().ToUpper()
        if ($ans -eq "Y") {
            Set-ActiveModelFile -FileName $FileName
            Write-UiMessage -Message "已切換使用中模型為：$FileName" -Type Success
        }
        Wait-UiPause
        return
    }

    $dlOk = Invoke-ResumableDownload -Url $Url -DestinationPath $destPath -DisplayName $DisplayName
    if ($dlOk) {
        Set-ActiveModelFile -FileName $FileName
        Write-UiMessage -Message "已自動將「$FileName」設為目前使用中模型！" -Type Success
        Wait-UiPause
        return
    }

    # 若下載失敗（例如 404 檔名變更），自動向 HuggingFace API 查詢該儲存庫現有的 GGUF 檔案
    $hfInfo = Resolve-HuggingFaceRepoGgufFiles -Url $Url
    if ($null -ne $hfInfo -and $hfInfo.Files.Count -gt 0) {
        Write-Host ""
        Write-UiMessage -Message "已自動從 HuggingFace ($($hfInfo.RepoId)) 偵測到以下可用的 .gguf 檔案：" -Type Info
        for ($i = 0; $i -lt $hfInfo.Files.Count; $i++) {
            Write-Host ("  [{0}] {1}" -f ($i + 1), $hfInfo.Files[$i]) -ForegroundColor Yellow
        }
        Write-Host "  [0] 取消下載" -ForegroundColor DarkGray

        $pick = (Read-Host "`n請輸入要改為下載的檔案編號").Trim()
        if ($pick -match '^\d+$') {
            $idx = [int]$pick - 1
            if ($idx -ge 0 -and $idx -lt $hfInfo.Files.Count) {
                $newFile = $hfInfo.Files[$idx]
                $newUrl  = "https://huggingface.co/$($hfInfo.RepoId)/resolve/main/$newFile"
                $newDest = Join-Path $ModelsDir ([System.IO.Path]::GetFileName($newFile))

                $retryOk = Invoke-ResumableDownload -Url $newUrl -DestinationPath $newDest -DisplayName $newFile
                if ($retryOk) {
                    $savedName = [System.IO.Path]::GetFileName($newFile)
                    Set-ActiveModelFile -FileName $savedName
                    Write-UiMessage -Message "已自動將「$savedName」設為目前使用中模型！" -Type Success
                }
            }
        }
    }

    Wait-UiPause
}

function Invoke-CustomUrlDownload {
    Clear-Host
    Write-UiHeader -Title "輸入網址下載自訂 GGUF 模型" -SubTitle "支援 HuggingFace 模型直連網址或任意支援 HTTP/HTTPS 的 .gguf 載點"
    Write-Host ""
    Write-Host "  範例網址：" -ForegroundColor Gray
    Write-Host "  https://huggingface.co/使用者/儲存庫/resolve/main/模型名稱.gguf" -ForegroundColor DarkGray
    Write-Host "  (提示：若貼上 HuggingFace 的 /blob/main/ 網頁連結，系統會自動轉換為下載直連)" -ForegroundColor DarkGray
    Write-Host ""
    Write-UiDivider -Style Light

    $rawUrl = (Read-Host "請貼上模型下載網址 (直接按 Enter 取消)").Trim()
    if ([string]::IsNullOrWhiteSpace($rawUrl)) {
        return
    }

    if ($rawUrl -notmatch '^https?://') {
        Write-UiMessage -Message "網址格式錯誤，必須以 http:// 或 https:// 開頭。" -Type Error
        Wait-UiPause
        return
    }

    $cleanUrl      = $rawUrl -replace '/blob/', '/resolve/'
    $uriObj        = [System.Uri]$cleanUrl
    $extractedName = [System.IO.Path]::GetFileName($uriObj.AbsolutePath)
    $extractedName = [System.Uri]::UnescapeDataString($extractedName)

    if ([string]::IsNullOrWhiteSpace($extractedName) -or -not $extractedName.EndsWith(".gguf", [System.StringComparison]::OrdinalIgnoreCase)) {
        Write-UiMessage -Message "無法從網址自動辨識 .gguf 檔名（偵測到：$extractedName）。" -Type Warning
        $customName = (Read-Host "請手動輸入儲存檔名 (例如 my-model.gguf)").Trim()
        if ([string]::IsNullOrWhiteSpace($customName)) {
            Write-UiMessage -Message "已取消下載。" -Type Info
            Wait-UiPause
            return
        }
        if (-not $customName.EndsWith(".gguf", [System.StringComparison]::OrdinalIgnoreCase)) {
            $customName += ".gguf"
        }
        $extractedName = $customName
    }

    $safeFileName = ($extractedName -replace '[\\/:*?"<>|]+', '_').Trim()

    Write-Host ""
    Write-Host "  目標網址：$cleanUrl" -ForegroundColor Cyan
    Write-Host "  儲存檔名：$safeFileName" -ForegroundColor Yellow
    $confirm = (Read-Host "確認開始下載？(Y/N)").Trim().ToUpper()
    if ($confirm -ne "Y") {
        return
    }

    Invoke-DownloadModelFromUrl -Url $cleanUrl -FileName $safeFileName -DisplayName $safeFileName
}

# ==============================================================================
# 3. 硬體效能配置選擇選單 (從 models_catalog.json 動態讀取)
# ==============================================================================
function Open-HardwareProfileMenu {
    try {
        $catalog = Get-ModelsCatalog
    }
    catch {
        Write-UiMessage -Message $_.Exception.Message -Type Error
        Wait-UiPause
        return
    }

    $mCfg    = Get-ModelConfigSection
    $options = @()
    $idx     = 1

    foreach ($prop in $catalog.HardwareProfiles.PSObject.Properties) {
        $key      = $prop.Name
        $prof     = $prop.Value
        $isActive = ($key -eq $mCfg.HardwareProfile)
        $prefix   = if ($isActive) { "★ [目前] " } else { "" }

        $capturedKey     = $key
        $capturedProfile = $prof
        $options += @{
            Key    = "$idx"
            Label  = "$prefix$($prof.name)"
            Desc   = $prof.desc
            Action = {
                $null   = Get-ModelConfigSection
                $config = Get-ProjectConfig
                $config.ModelConfig.HardwareProfile = $capturedKey
                $config.Tools.LlamaCpp.ContextSize  = $capturedProfile.ctx_size
                $config.Tools.LlamaCpp.GpuLayers    = $capturedProfile.gpu_layers
                Save-ProjectConfig -Config $config

                Write-UiMessage -Message "硬體配置已切換為：$($capturedProfile.name)" -Type Success
                Wait-UiPause
                return "RETURN"
            }.GetNewClosure()
        }
        $idx++
    }

    $footer = @(
        @{ Key = "0"; Label = "返回模型管理選單"; Action = { return "RETURN" } }
    )

    Show-UiMenu -Title "選擇硬體效能配置 (VRAM / Context)" -SubTitle "設定來源：_config\models_catalog.json" -Options $options -FooterOptions $footer
}

# ==============================================================================
# 4. AI 模型管理主入口選單 (整合清單、方向鍵選取、按 D 刪除)
# ==============================================================================
function Open-ModelsManageMenu {
    while ($true) {
        try {
            $catalog = Get-ModelsCatalog
        }
        catch {
            Write-UiMessage -Message $_.Exception.Message -Type Error
            Wait-UiPause
            return
        }

        $mCfg        = Get-ModelConfigSection
        $unifiedList = @()
        $knownIds    = @{}

        # 1. 載入 models_catalog.json 推薦模型
        foreach ($item in $catalog.RecommendedModels) {
            $knownIds[$item.id] = $true
            $filePath = Join-Path $ModelsDir $item.id
            $exists   = Test-Path $filePath
            $isActive = ($exists -and ($mCfg.ActiveModel -eq $item.id))

            $unifiedList += [PSCustomObject]@{
                Id       = $item.id
                Name     = $item.name
                Desc     = $item.desc
                Url      = $item.url
                Exists   = $exists
                IsActive = $isActive
            }
        }

        # 2. 自動偵測玩家透過自訂網址下載或手動放入 _models 的其他 .gguf
        $localFiles = @(Get-ChildItem -Path $ModelsDir -Filter "*.gguf" -File -ErrorAction SilentlyContinue | Sort-Object Name)
        foreach ($lf in $localFiles) {
            if (-not $knownIds.ContainsKey($lf.Name)) {
                $sizeGB   = [Math]::Round($lf.Length / 1GB, 2)
                $isActive = ($mCfg.ActiveModel -eq $lf.Name)
                $unifiedList += [PSCustomObject]@{
                    Id       = $lf.Name
                    Name     = $lf.Name
                    Desc     = "本地自訂模型，約 $sizeGB GB"
                    Url      = ""
                    Exists   = $true
                    IsActive = $isActive
                }
            }
        }

        # 3. 建立四欄對齊選單項目（名稱 | 規格 | [已下載] | [已啟用]）
        $options = @()
        for ($i = 0; $i -lt $unifiedList.Count; $i++) {
            $m   = $unifiedList[$i]
            $num = $i + 1

            $dlText     = if ($m.Exists)   { "[已下載]" } else { "" }
            $activeText = if ($m.IsActive) { "[已啟用]" } else { "" }

            $capturedModel = $m
            $options += @{
                Key     = "$num"
                Columns = @(
                    @{ Text = $capturedModel.Name; Width = 34; Color = "White" }
                    @{ Text = $capturedModel.Desc; Width = 29; Color = "DarkGray" }
                    @{ Text = $dlText;             Width = 8;  Color = "Cyan" }
                    @{ Text = $activeText;         Width = 8;  Color = "Green" }
                )
                Action  = {
                    if ($capturedModel.Exists) {
                        Set-ActiveModelFile -FileName $capturedModel.Id
                        Write-UiMessage -Message "已切換使用中模型為：$($capturedModel.Name)" -Type Success
                        Start-Sleep -Milliseconds 600
                    } else {
                        Invoke-DownloadModelFromUrl -Url $capturedModel.Url -FileName $capturedModel.Id -DisplayName $capturedModel.Name
                    }
                    return "RETURN"
                }.GetNewClosure()
            }
        }

        # 4. 處理按 D 或 Delete 刪除目前高亮選取的模型
        $handleModelKeyAction = {
            param(
                [System.ConsoleKeyInfo]$KeyInfo,
                [int]$SelectedIdx
            )

            $isDeleteKey = ($KeyInfo.Key -eq [System.ConsoleKey]::D) -or ($KeyInfo.Key -eq [System.ConsoleKey]::Delete)
            if ($isDeleteKey -and $SelectedIdx -ge 0 -and $SelectedIdx -lt $unifiedList.Count) {
                $target = $unifiedList[$SelectedIdx]
                if (-not $target.Exists) {
                    Write-UiMessage -Message "模型「$($target.Name)」尚未下載，無法刪除。" -Type Warning
                    Start-Sleep -Milliseconds 900
                    return "REFRESH"
                }

                $targetPath = Join-Path $ModelsDir $target.Id
                $sizeGB     = [Math]::Round((Get-Item $targetPath).Length / 1GB, 2)
                Write-Host ""
                $confirm = (Read-Host "  確定要永久刪除「$($target.Name)」($sizeGB GB) 嗎？(輸入 Y 確認)").Trim().ToUpper()
                if ($confirm -eq "Y") {
                    Remove-Item -Path $targetPath -Force
                    if ($mCfg.ActiveModel -eq $target.Id) {
                        Set-ActiveModelFile -FileName ""
                    }
                    Write-UiMessage -Message "已刪除模型：$($target.Name)" -Type Success
                    Start-Sleep -Milliseconds 700
                }
                return "REFRESH"
            }
            return $null
        }.GetNewClosure()

        $script:LeaveModelsMenu = $false
        $footer = @(
            @{ Key = "";  DisplayKey = "Enter"; Label = "沒有檔案時自動下載，已下載則啟用"; Action = {} },
            @{ Key = "";  DisplayKey = "D";     Label = "刪除目前游標停留處的模型"; Action = {} },
            @{ Key = "C"; Label = "設定硬體效能配置"; Desc = "依據顯卡 VRAM 調整 Context 與 KV Cache"; Action = { Open-HardwareProfileMenu; return "RETURN" } },
            @{ Key = "T"; Label = "輸入網址下載自訂模型"; Desc = "貼上 HuggingFace 或 GGUF 直連網址"; Action = { Invoke-CustomUrlDownload; return "RETURN" } },
            @{ Key = "E"; Label = "編輯模型與硬體配置檔"; Desc = "開啟 _config\models_catalog.json"; Action = { Invoke-Item $ModelsCatalogPath; return "RETURN" } },
            @{ Key = "O"; Label = "開啟模型存放資料夾"; Desc = "開啟 _models 資料夾"; Action = { Invoke-Item $ModelsDir; return "RETURN" } },
            @{ Key = "0"; Label = "返回上一層"; Action = { $script:LeaveModelsMenu = $true; return "RETURN" } }
        )

        Show-UiMenu -Title "AI 模型管理中心" `
                    -SubTitle @(Get-ModelManagerStatus) `
                    -Options $options `
                    -FooterOptions $footer `
                    -CustomKeyHandler $handleModelKeyAction `
                    -PageSize 10

        if ($script:LeaveModelsMenu) { break }
    }
}