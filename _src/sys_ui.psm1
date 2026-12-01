# ==============================================================================
# sys_ui.psm1 - 統一終端機介面樣式、全域主題與方向鍵雙模分頁選單引擎
# ==============================================================================

$script:UI_Theme = @{
    ProjectName = "System"
    Version     = "0.0.0"
    Width       = 100
    BorderChar  = "="
    DividerChar = "-"
    Primary     = "Cyan"
    Secondary   = "DarkGray"
    Highlight   = "Yellow"
    Text        = "White"
    Success     = "Green"
    Warning     = "Yellow"
    Error       = "Red"
}

function Initialize-UiTheme {
    param(
        [string]$ProjectName,
        [string]$Version,
        [int]$Width = 0
    )
    if ($ProjectName) { $script:UI_Theme.ProjectName = $ProjectName }
    if ($Version)     { $script:UI_Theme.Version     = $Version }
    if ($Width -gt 0) {
        $script:UI_Theme.Width = $Width
    }
    elseif (-not $script:UI_Theme.Width -or $script:UI_Theme.Width -le 0) {
        $script:UI_Theme.Width = 100
    }
}

function Get-StringDisplayWidth {
    param([string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return 0 }
    $width = 0
    foreach ($char in $Text.ToCharArray()) {
        $code = [int]$char
        if (($code -ge 0x1100 -and $code -le 0x115F) -or
            ($code -ge 0x2E80 -and $code -le 0x9FFF) -or
            ($code -ge 0xAC00 -and $code -le 0xD7AF) -or
            ($code -ge 0xF900 -and $code -le 0xFAFF) -or
            ($code -ge 0xFF00 -and $code -le 0xFF60) -or
            ($code -ge 0xFFE0 -and $code -le 0xFFE6)) {
            $width += 2
        } else {
            $width += 1
        }
    }
    return $width
}

function Limit-StringDisplayWidth {
    param(
        [string]$Text,
        [int]$MaxWidth
    )
    if ([string]::IsNullOrEmpty($Text) -or $MaxWidth -le 0) { return "" }
    if ((Get-StringDisplayWidth -Text $Text) -le $MaxWidth) { return $Text }
    if ($MaxWidth -le 3) { return "." * $MaxWidth }

    $targetW = $MaxWidth - 3
    $accW    = 0
    $sb      = [System.Text.StringBuilder]::new()

    foreach ($char in $Text.ToCharArray()) {
        $charW = Get-StringDisplayWidth -Text $char
        if (($accW + $charW) -gt $targetW) { break }
        [void]$sb.Append($char)
        $accW += $charW
    }
    return "$($sb.ToString())..."
}

function Format-UiColumn {
    param(
        [string]$Text,
        [int]$Width,
        [ValidateSet("Left", "Right")]
        [string]$Align = "Left"
    )
    $currentWidth = Get-StringDisplayWidth -Text $Text
    $padCount = [Math]::Max(0, $Width - $currentWidth)
    $padding = " " * $padCount
    if ($Align -eq "Right") { return "$padding$Text" }
    return "$Text$padding"
}

function Write-UiDivider {
    param(
        [ValidateSet("Heavy", "Light")]
        [string]$Style = "Light",
        [string]$Color = ""
    )
    $w    = [int]$script:UI_Theme.Width
    $char = if ($Style -eq "Heavy") { $script:UI_Theme.BorderChar } else { $script:UI_Theme.DividerChar }
    $fg   = if ($Color) { $Color } else { if ($Style -eq "Heavy") { $script:UI_Theme.Primary } else { $script:UI_Theme.Secondary } }
    Write-Host ($char * $w) -ForegroundColor $fg
}

function Write-UiHeader {
    param(
        [string]$Title = "",
        [string]$RightTag = "",
        [string[]]$SubTitle = @()
    )
    $w = [int]$script:UI_Theme.Width
    Write-UiDivider -Style Heavy
    
    # 頂部統一顯示專案名稱與版本
    $brandLeft  = $script:UI_Theme.ProjectName
    $brandRight = "v$($script:UI_Theme.Version)"
    $bRightW    = Get-StringDisplayWidth -Text $brandRight
    $bLeftW     = $w - $bRightW - 4
    Write-Host ("  {0}{1}" -f (Format-UiColumn $brandLeft $bLeftW "Left"), (Format-UiColumn $brandRight $bRightW "Right")) -ForegroundColor $script:UI_Theme.Primary
    
    Write-UiDivider -Style Light

    # 當前頁面標題與右側分頁資訊
    if ($Title) {
        if ($RightTag) {
            $rightW   = Get-StringDisplayWidth -Text $RightTag
            $leftW    = $w - $rightW - 4
            $leftCol  = Format-UiColumn -Text $Title -Width $leftW -Align Left
            $rightCol = Format-UiColumn -Text $RightTag -Width $rightW -Align Right
            Write-Host "  $leftCol$rightCol" -ForegroundColor $script:UI_Theme.Text
        } else {
            Write-Host "  $Title" -ForegroundColor $script:UI_Theme.Text
        }
    }

    if ($null -ne $SubTitle -and $SubTitle.Count -gt 0) {
        foreach ($line in $SubTitle) {
            if (-not [string]::IsNullOrWhiteSpace($line)) {
                Write-Host "  $line" -ForegroundColor $script:UI_Theme.Secondary
            }
        }
    }
    Write-UiDivider -Style Heavy
}

function Write-UiMessage {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Message,
        [ValidateSet("Info", "Success", "Warning", "Error")]
        [string]$Type = "Info"
    )
    $colorMap = @{
        Info    = $script:UI_Theme.Primary
        Success = $script:UI_Theme.Success
        Warning = $script:UI_Theme.Warning
        Error   = $script:UI_Theme.Error
    }
    $tagMap = @{
        Info    = "[資訊]"
        Success = "[成功]"
        Warning = "[警告]"
        Error   = "[錯誤]"
    }
    Write-Host ""
    Write-Host ("{0} {1}" -f $tagMap[$Type], $Message) -ForegroundColor $colorMap[$Type]
}

# --- 內部輔助：繪製單一選單列（支援選取反白與無閃爍局部重繪） ---
function Write-UiMenuRow {
    param(
        [hashtable]$Option,
        [int]$MaxKeyColW,
        [int]$Width,
        [bool]$IsSelected,
        [int]$CursorY = -1
    )

    if ($CursorY -ge 0) {
        try {
            [Console]::SetCursorPosition(0, $CursorY)
        } catch {}
    }

    $pointer = if ($IsSelected) { "▶ " } else { "  " }
    $keyStr  = if ($null -ne $Option -and $Option.Key) { ([string]$Option.Key).ToUpper() } else { "" }
    $rawKey  = "[ {0} ]" -f $keyStr
    $keyPad  = " " * [Math]::Max(0, $MaxKeyColW - (Get-StringDisplayWidth -Text $rawKey))

    if ($IsSelected) {
        $bg = "DarkCyan"
        Write-Host "$pointer$rawKey$keyPad " -NoNewline -ForegroundColor "Yellow" -BackgroundColor $bg
        $usedW = 2 + $MaxKeyColW + 1

        if ($Option.Columns) {
            for ($c = 0; $c -lt $Option.Columns.Count; $c++) {
                $col     = $Option.Columns[$c]
                $clipped = Limit-StringDisplayWidth -Text $col.Text -MaxWidth $col.Width
                $padded  = Format-UiColumn -Text $clipped -Width $col.Width -Align Left
                $fgCol   = if ($col.Color -and $col.Color -ne "DarkGray") { $col.Color } else { "White" }

                Write-Host $padded -NoNewline -ForegroundColor $fgCol -BackgroundColor $bg
                $usedW += $col.Width
                if ($c -lt ($Option.Columns.Count - 1)) {
                    Write-Host " | " -NoNewline -ForegroundColor "Gray" -BackgroundColor $bg
                    $usedW += 3
                }
            }
        }
        elseif ($Option.Desc) {
            $descW    = Get-StringDisplayWidth -Text $Option.Desc
            $labelW   = [Math]::Max(10, $Width - $usedW - $descW - 2)
            $clipped  = Limit-StringDisplayWidth -Text $Option.Label -MaxWidth $labelW
            $labelCol = Format-UiColumn -Text $clipped -Width $labelW -Align Left
            Write-Host $labelCol -NoNewline -ForegroundColor "White" -BackgroundColor $bg
            Write-Host $Option.Desc -NoNewline -ForegroundColor "Gray" -BackgroundColor $bg
            $usedW += $labelW + $descW
        }
        else {
            $labelW   = [Math]::Max(10, $Width - $usedW - 2)
            $clipped  = Limit-StringDisplayWidth -Text $Option.Label -MaxWidth $labelW
            $labelCol = Format-UiColumn -Text $clipped -Width $labelW -Align Left
            Write-Host $labelCol -NoNewline -ForegroundColor "White" -BackgroundColor $bg
            $usedW += $labelW
        }

        $tailPad = " " * [Math]::Max(0, $Width - $usedW)
        Write-Host $tailPad -BackgroundColor $bg
    }
    else {
        Write-Host "$pointer$rawKey$keyPad " -NoNewline -ForegroundColor $script:UI_Theme.Highlight
        $usedW = 2 + $MaxKeyColW + 1

        if ($Option.Columns) {
            for ($c = 0; $c -lt $Option.Columns.Count; $c++) {
                $col      = $Option.Columns[$c]
                $clipped  = Limit-StringDisplayWidth -Text $col.Text -MaxWidth $col.Width
                $padded   = Format-UiColumn -Text $clipped -Width $col.Width -Align Left
                $colColor = if ($col.Color) { $col.Color } else { $script:UI_Theme.Text }

                Write-Host $padded -NoNewline -ForegroundColor $colColor
                $usedW += $col.Width
                if ($c -lt ($Option.Columns.Count - 1)) {
                    Write-Host " | " -NoNewline -ForegroundColor $script:UI_Theme.Secondary
                    $usedW += 3
                }
            }
        }
        elseif ($Option.Desc) {
            $descW    = Get-StringDisplayWidth -Text $Option.Desc
            $labelW   = [Math]::Max(10, $Width - $usedW - $descW - 2)
            $clipped  = Limit-StringDisplayWidth -Text $Option.Label -MaxWidth $labelW
            $labelCol = Format-UiColumn -Text $clipped -Width $labelW -Align Left
            Write-Host $labelCol -NoNewline -ForegroundColor $script:UI_Theme.Text
            Write-Host $Option.Desc -NoNewline -ForegroundColor $script:UI_Theme.Secondary
            $usedW += $labelW + $descW
        }
        else {
            $labelW   = [Math]::Max(10, $Width - $usedW - 2)
            $clipped  = Limit-StringDisplayWidth -Text $Option.Label -MaxWidth $labelW
            $labelCol = Format-UiColumn -Text $clipped -Width $labelW -Align Left
            Write-Host $labelCol -NoNewline -ForegroundColor $script:UI_Theme.Text
            $usedW += $labelW
        }

        $tailPad = " " * [Math]::Max(0, $Width - $usedW)
        Write-Host $tailPad
    }
}

function Show-UiMenu {
    param (
        [string]$Title = "",
        [Parameter(Mandatory = $true)]
        $Options,
        $FooterOptions = @(),
        [string[]]$SubTitle = @(),
        [scriptblock]$DynamicSubTitle = $null,
        [scriptblock]$CustomKeyHandler = $null,
        [int]$PageSize = 10
    )

    $w = [int]$script:UI_Theme.Width

    # 徹底防止單一 Hashtable 被拆成 4 個屬性：只收集具備 Label 或 Columns 的有效選項
    $optionList = [System.Collections.Generic.List[hashtable]]::new()
    if ($Options -is [System.Collections.IDictionary]) {
        $optionList.Add($Options)
    } elseif ($null -ne $Options) {
        foreach ($item in $Options) {
            if ($item -is [System.Collections.IDictionary]) {
                $optionList.Add($item)
            }
        }
    }

    $footerList = [System.Collections.Generic.List[hashtable]]::new()
    if ($FooterOptions -is [System.Collections.IDictionary]) {
        $footerList.Add($FooterOptions)
    } elseif ($null -ne $FooterOptions) {
        foreach ($item in $FooterOptions) {
            if ($item -is [System.Collections.IDictionary]) {
                $footerList.Add($item)
            }
        }
    }

    $currentPage   = 0
    $selectedIndex = 0
    $totalItems    = $optionList.Count
    $totalPages    = [Math]::Max(1, [Math]::Ceiling($totalItems / $PageSize))

    while ($true) {
        Clear-Host
        $pageTag        = if ($totalPages -gt 1) { "第 $($currentPage + 1) / $totalPages 頁" } else { "" }
        $activeSubTitle = if ($null -ne $DynamicSubTitle) { & $DynamicSubTitle } else { $SubTitle }

        Write-UiHeader -Title $Title -RightTag $pageTag -SubTitle $activeSubTitle
        Write-Host ""

        $startIndex = $currentPage * $PageSize
        $count      = [Math]::Min($PageSize, $totalItems - $startIndex)
        $pageItems  = [System.Collections.Generic.List[hashtable]]::new()
        if ($count -gt 0) {
            $pageItems.AddRange($optionList.GetRange($startIndex, $count))
        }

        # 建立可被方向鍵選取的項目清單（包含主選項 + 底部有效快捷鍵）
        $selectableEntries = @()

        $maxKeyColW = 5
        foreach ($opt in $pageItems) {
            if ($opt.Key) {
                $kW = Get-StringDisplayWidth -Text ("[ {0} ]" -f $opt.Key.ToUpper())
                if ($kW -gt $maxKeyColW) { $maxKeyColW = $kW }
            }
        }

        $menuStartY = -1
        try { $menuStartY = [Console]::CursorTop } catch {}

        for ($i = 0; $i -lt $pageItems.Count; $i++) {
            $rowY = if ($menuStartY -ge 0) { $menuStartY + $i } else { -1 }
            $selectableEntries += [PSCustomObject]@{
                Option     = $pageItems[$i]
                CursorY    = $rowY
                MaxKeyColW = $maxKeyColW
                IsPageItem = $true
                PageOffset = $i
            }
            Write-UiMenuRow -Option $pageItems[$i] -MaxKeyColW $maxKeyColW -Width $w -IsSelected $false
        }

        $navOptions = @()
        if ($totalPages -gt 1) {
            Write-Host ""
            Write-UiDivider -Style Light
            if ($currentPage -gt 0) {
                $navOptions += @{ Key = "P"; DisplayKey = "[ ← / P ]"; Label = "上一頁"; Action = { return "PAGE_PREV" } }
            }
            if ($currentPage -lt ($totalPages - 1)) {
                $navOptions += @{ Key = "N"; DisplayKey = "[ → / N ]"; Label = "下一頁"; Action = { return "PAGE_NEXT" } }
            }
            foreach ($nav in $navOptions) {
                Write-Host ("  {0} {1}" -f $nav.DisplayKey, $nav.Label) -ForegroundColor $script:UI_Theme.Primary
            }
        }

        if ($footerList.Count -gt 0) {
            Write-Host ""
            Write-UiDivider -Style Light
            foreach ($fOpt in $footerList) {
                # 沒有 Key 的純說明列（例如 Enter、D 提示）不納入方向鍵選取
                if ([string]::IsNullOrWhiteSpace($fOpt.Key)) {
                    $fKeyText = if ($fOpt.DisplayKey) { $fOpt.DisplayKey } else { "" }
                    Write-Host ("  {0,-6} " -f $fKeyText) -NoNewline -ForegroundColor $script:UI_Theme.Highlight
                    Write-Host $fOpt.Label -ForegroundColor $script:UI_Theme.Secondary
                } else {
                    $fRowY = -1
                    try { $fRowY = [Console]::CursorTop } catch {}
                    $selectableEntries += [PSCustomObject]@{
                        Option     = $fOpt
                        CursorY    = $fRowY
                        MaxKeyColW = 5
                        IsPageItem = $false
                        PageOffset = -1
                    }
                    Write-UiMenuRow -Option $fOpt -MaxKeyColW 5 -Width $w -IsSelected $false
                }
            }
        }

        Write-Host ""
        Write-UiDivider -Style Heavy
        Write-Host "  操作提示：↑↓ 移動選取 | Enter 確認 | Esc 返回 | 或直接按對應快捷鍵" -ForegroundColor $script:UI_Theme.Secondary
        $bottomY = -1
        try { $bottomY = [Console]::CursorTop } catch {}

        # 修正索引範圍並繪製初始高亮列
        if ($selectedIndex -ge $selectableEntries.Count) {
            $selectedIndex = [Math]::Max(0, $selectableEntries.Count - 1)
        }
        if ($selectableEntries.Count -gt 0) {
            $initEntry = $selectableEntries[$selectedIndex]
            Write-UiMenuRow -Option $initEntry.Option -MaxKeyColW $initEntry.MaxKeyColW -Width $w -IsSelected $true -CursorY $initEntry.CursorY
        }

        try { [Console]::CursorVisible = $false } catch {}
        try {
            while ($true) {
                $keyInfo   = [System.Console]::ReadKey($true)
                $vKey      = $keyInfo.Key
                $charUpper = ([string]$keyInfo.KeyChar).ToUpper()

                # 1. 上下方向鍵：在所有可選項目（含底部 E / 0 / C / T）間移動
                if ($vKey -eq [System.ConsoleKey]::UpArrow -and $selectableEntries.Count -gt 0) {
                    $prevIdx = $selectedIndex
                    $selectedIndex = if ($selectedIndex -gt 0) { $selectedIndex - 1 } else { $selectableEntries.Count - 1 }
                    if ($prevIdx -ne $selectedIndex) {
                        $oldE = $selectableEntries[$prevIdx]
                        $newE = $selectableEntries[$selectedIndex]
                        Write-UiMenuRow -Option $oldE.Option -MaxKeyColW $oldE.MaxKeyColW -Width $w -IsSelected $false -CursorY $oldE.CursorY
                        Write-UiMenuRow -Option $newE.Option -MaxKeyColW $newE.MaxKeyColW -Width $w -IsSelected $true -CursorY $newE.CursorY
                    }
                    continue
                }
                if ($vKey -eq [System.ConsoleKey]::DownArrow -and $selectableEntries.Count -gt 0) {
                    $prevIdx = $selectedIndex
                    $selectedIndex = if ($selectedIndex -lt ($selectableEntries.Count - 1)) { $selectedIndex + 1 } else { 0 }
                    if ($prevIdx -ne $selectedIndex) {
                        $oldE = $selectableEntries[$prevIdx]
                        $newE = $selectableEntries[$selectedIndex]
                        Write-UiMenuRow -Option $oldE.Option -MaxKeyColW $oldE.MaxKeyColW -Width $w -IsSelected $false -CursorY $oldE.CursorY
                        Write-UiMenuRow -Option $newE.Option -MaxKeyColW $newE.MaxKeyColW -Width $w -IsSelected $true -CursorY $newE.CursorY
                    }
                    continue
                }

                # 2. 左右方向鍵：切換分頁
                if ($vKey -eq [System.ConsoleKey]::LeftArrow -and $currentPage -gt 0) {
                    $currentPage--
                    $selectedIndex = 0
                    break
                }
                if ($vKey -eq [System.ConsoleKey]::RightArrow -and $currentPage -lt ($totalPages - 1)) {
                    $currentPage++
                    $selectedIndex = 0
                    break
                }

                # 3. Esc 鍵：觸發 Footer 中的返回 (0) 或離開 (E)
                if ($vKey -eq [System.ConsoleKey]::Escape) {
                    if ($bottomY -ge 0) { try { [Console]::SetCursorPosition(0, $bottomY) } catch {} }
                    try { [Console]::CursorVisible = $true } catch {}

                    $escOpt = $footerList | Where-Object { $_.Key -in @("0", "E") } | Select-Object -First 1
                    if ($null -ne $escOpt) {
                        $res = & $escOpt.Action
                        if ($res -eq "RETURN") { return }
                        if ($res -eq "EXIT")   { exit 0 }
                    }
                    return
                }

                if ($bottomY -ge 0) { try { [Console]::SetCursorPosition(0, $bottomY) } catch {} }
                try { [Console]::CursorVisible = $true } catch {}

                # 4. Enter 鍵：執行目前高亮選取的項目（無論在主選單或底部選單）
                if ($vKey -eq [System.ConsoleKey]::Enter -and $selectableEntries.Count -gt 0) {
                    $targetOpt = $selectableEntries[$selectedIndex].Option
                    $result = & $targetOpt.Action
                    if ($result -eq "RETURN") { return }
                    if ($result -eq "EXIT")   { exit 0 }
                    break
                }

                # 5. 自訂按鍵攔截器（僅當游標停留在模型清單項目上時才傳入有效的 globalIndex）
                if ($null -ne $CustomKeyHandler) {
                    $currEntry   = if ($selectableEntries.Count -gt 0) { $selectableEntries[$selectedIndex] } else { $null }
                    $globalIndex = if ($null -ne $currEntry -and $currEntry.IsPageItem) { $startIndex + $currEntry.PageOffset } else { -1 }
                    $customRes   = & $CustomKeyHandler $keyInfo $globalIndex
                    if ($customRes -eq "RETURN") { return }
                    if ($customRes -eq "EXIT")   { exit 0 }
                    if ($customRes -eq "REFRESH") { break }
                }

                # 6. 傳統快捷鍵直達
                if (-not [string]::IsNullOrWhiteSpace($charUpper)) {
                    $allActiveOptions = @($pageItems) + @($navOptions) + @($footerList)
                    $matched = $allActiveOptions | Where-Object { $_.Key -and ($_.Key.ToUpper() -eq $charUpper) } | Select-Object -First 1
                    if ($null -ne $matched) {
                        $result = & $matched.Action
                        switch ($result) {
                            "PAGE_PREV" { if ($currentPage -gt 0) { $currentPage--; $selectedIndex = 0 } }
                            "PAGE_NEXT" { if ($currentPage -lt ($totalPages - 1)) { $currentPage++; $selectedIndex = 0 } }
                            "RETURN"    { return }
                            "EXIT"      { exit 0 }
                        }
                        break
                    }
                }
            }
        }
        finally {
            try { [Console]::CursorVisible = $true } catch {}
        }
    }
}

function Wait-UiPause {
    param(
        [string]$Message = "按任意鍵繼續..."
    )
    Write-Host ""
    Write-Host "  $Message" -ForegroundColor $script:UI_Theme.Secondary
    $null = [System.Console]::ReadKey($true)
}

Export-ModuleMember -Function Initialize-UiTheme, Get-StringDisplayWidth, Limit-StringDisplayWidth, Format-UiColumn, Write-UiDivider, Write-UiHeader, Write-UiMessage, Show-UiMenu, Wait-UiPause