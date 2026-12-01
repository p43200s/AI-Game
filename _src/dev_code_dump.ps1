# ==============================================================================
# dev_code_dump.ps1 - 獨立執行：匯出專案目錄樹與核心原始碼
# 執行方式: powershell -NoProfile -ExecutionPolicy Bypass -File _src\dev_code_dump.ps1
# ==============================================================================

param(
    [string]$RootDir = (Get-Item $PSScriptRoot).Parent.FullName
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# 獨立載入設定檔模組
. (Join-Path $PSScriptRoot "sys_config.ps1")

function Invoke-CodeDump {
    try {
        $config      = Get-ProjectConfig
        $safeAppName = ($config.Project.Name -replace '[\\/:*?"<>|\s]+', '').Trim()
        if ([string]::IsNullOrWhiteSpace($safeAppName)) { $safeAppName = "Project" }
        $verTag      = ($config.Project.Version -replace '^v', '').Trim()

        $outputFile  = "${safeAppName}_v${verTag}_dump.txt"
        $outputPath  = Join-Path $RootDir $outputFile

        # 排除隔離環境、快取、二進位檔與版本控制目錄
        $excludedDirs = @("_bin", "_runtime", "_models", ".venv", "venv", "__pycache__", ".git", ".idea", ".vscode")

        # 允許納入的副檔名（已預留 Python 專案常見檔案）
        $allowedExtensions = @(".bat", ".ps1", ".psm1", ".json", ".py", ".toml", ".md", ".yaml", ".yml")

        $targetFiles = Get-ChildItem -Path $RootDir -Recurse -File | Where-Object {
            $file = $_
            $relPath = $file.FullName.Substring($RootDir.Length + 1)
            $pathParts = $relPath.Split([System.IO.Path]::DirectorySeparatorChar)

            foreach ($part in $pathParts) {
                if ($excludedDirs -contains $part) { return $false }
            }

            if ($file.Name -imatch '_dump\.txt$') { return $false }

            if ($file.Extension -ieq ".txt") {
                return ($file.Name -ieq "requirements.txt")
            }

            return ($allowedExtensions -contains $file.Extension.ToLower())
        } | Sort-Object FullName

        $tee  = "$([char]0x251C)$([char]0x2500)$([char]0x2500) "
        $last = "$([char]0x2514)$([char]0x2500)$([char]0x2500) "
        $pipe = "$([char]0x2502)   "

        function Get-TreeLines {
            param([string]$CurrentPath, [string]$Prefix = "")

            $items = Get-ChildItem -Path $CurrentPath | Where-Object {
                $currItem = $_
                if ($currItem.PSIsContainer) {
                    if ($excludedDirs -contains $currItem.Name) { return $false }
                    $dirPrefix = $currItem.FullName + [System.IO.Path]::DirectorySeparatorChar
                    return ($targetFiles | Where-Object { $_.FullName.StartsWith($dirPrefix) }).Count -gt 0
                } else {
                    return $targetFiles.FullName -contains $currItem.FullName
                }
            } | Sort-Object { -not $_.PSIsContainer }, Name

            for ($i = 0; $i -lt $items.Count; $i++) {
                $item      = $items[$i]
                $isLast    = ($i -eq ($items.Count - 1))
                $connector = if ($isLast) { $last } else { $tee }

                "$Prefix$connector$($item.Name)"

                if ($item.PSIsContainer) {
                    $nextPrefix = $Prefix + $(if ($isLast) { "    " } else { $pipe })
                    Get-TreeLines -CurrentPath $item.FullName -Prefix $nextPrefix
                }
            }
        }

        $exportTime = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
        $outputLines = @(
            "=== PROJECT METADATA ==="
            "Project Name : $($config.Project.Name)"
            "Version      : v$verTag"
            "Exported At  : $exportTime"
            "Total Files  : $($targetFiles.Count)"
            ""
            "=== PROJECT DIRECTORY TREE ==="
            (Split-Path $RootDir -Leaf)
            Get-TreeLines -CurrentPath $RootDir
            ""
            "=== SOURCE CODE DUMP ==="
            foreach ($file in $targetFiles) {
                $relPath = $file.FullName.Substring($RootDir.Length + 1)
                "=== FILE: $relPath ==="
                Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8
                ""
            }
        )

        [System.IO.File]::WriteAllLines($outputPath, $outputLines, (New-Object System.Text.UTF8Encoding $false))
        Write-Host "`n[成功] 已匯出 $($targetFiles.Count) 個檔案至：$outputPath" -ForegroundColor Green
    }
    catch {
        Write-Host "`n[錯誤] 匯出失敗：$($_.Exception.Message)" -ForegroundColor Red
    }
}

# 直接執行入口
Invoke-CodeDump