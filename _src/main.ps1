# ==============================================================================
# main.ps1 - 專案主控台與頂層選單路由
# ==============================================================================

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# 1. 載入系統核心模組
Import-Module (Join-Path $PSScriptRoot "sys_ui.psm1") -Force
. (Join-Path $PSScriptRoot "sys_config.ps1")
. (Join-Path $PSScriptRoot "sys_downloader.ps1")

# 2. 載入業務功能模組
. (Join-Path $PSScriptRoot "app_uv.ps1")
. (Join-Path $PSScriptRoot "app_llama.ps1")
. (Join-Path $PSScriptRoot "app_models.ps1")

# ==============================================================================
# 視窗關閉與退出資源清理機制（涵蓋按 E 退出、Ctrl+C 以及點擊視窗右上角 X）
# ==============================================================================
$script:TargetLlamaExePath = [System.IO.Path]::GetFullPath($LlamaServer)

function Invoke-ProjectShutdownCleanup {
    try {
        $procs = @(Get-Process -Name "llama-server" -ErrorAction SilentlyContinue | Where-Object {
            $_.Path -and ([System.IO.Path]::GetFullPath($_.Path) -ieq $script:TargetLlamaExePath)
        })
        if ($procs.Count -gt 0) {
            $procs | Stop-Process -Force -ErrorAction SilentlyContinue
        }
    }
    catch {}
}

# 透過 Win32 SetConsoleCtrlHandler 攔截視窗右上角關閉按鈕 (CTRL_CLOSE_EVENT = 2)
if (-not ("Win32ConsoleCloser" -as [type])) {
    $csharpCode = @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

public static class Win32ConsoleCloser {
    public delegate bool ConsoleCtrlDelegate(int ctrlType);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool SetConsoleCtrlHandler(ConsoleCtrlDelegate handler, bool add);

    private static string _targetExePath = "";
    private static ConsoleCtrlDelegate _handler;

    public static void Register(string targetExePath) {
        _targetExePath = targetExePath;
        _handler = new ConsoleCtrlDelegate(OnConsoleCtrl);
        SetConsoleCtrlHandler(_handler, true);
    }

    private static bool OnConsoleCtrl(int ctrlType) {
        // 0: CTRL_C, 1: CTRL_BREAK, 2: CTRL_CLOSE (右上角X), 5: CTRL_LOGOFF, 6: CTRL_SHUTDOWN
        if (ctrlType == 0 || ctrlType == 1 || ctrlType == 2 || ctrlType == 5 || ctrlType == 6) {
            try {
                foreach (var p in Process.GetProcessesByName("llama-server")) {
                    try {
                        if (p.MainModule != null &&
                            string.Equals(p.MainModule.FileName, _targetExePath, StringComparison.OrdinalIgnoreCase)) {
                            p.Kill();
                        }
                    } catch { }
                }
            } catch { }
        }
        return false;
    }
}
"@
    Add-Type -TypeDefinition $csharpCode -Language CSharp
}

[Win32ConsoleCloser]::Register($script:TargetLlamaExePath)

# 3. 啟動前嚴格驗證設定檔並初始化全域 UI 主題
try {
    $AppConfig = Get-ProjectConfig
    Initialize-UiTheme -ProjectName $AppConfig.Project.Name -Version $AppConfig.Project.Version
    Sync-UvVersionToConfig
    $null = Get-ModelConfigSection
    $null = Get-ModelsCatalog
}
catch {
    Write-UiHeader -Title "系統啟動失敗"
    Write-UiMessage -Message $_.Exception.Message -Type Error
    Wait-UiPause
    Invoke-ProjectShutdownCleanup
    exit 1
}

# --- 第二層：[ O ] 系統選項選單 ---
function Open-OptionsMenu {
    $optionMenuItems = @(
        @{ Key = "1"; Label = "uv 管理"; Desc = "套件與環境隔離設定"; Action = { Open-UvManageMenu } },
        @{ Key = "2"; Label = "llama.cpp 管理"; Desc = "AI 推論引擎與硬體版本設定"; Action = { Open-LlamaManageMenu } },
        @{ Key = "3"; Label = "AI 模型管理"; Desc = "下載模型、自訂網址匯入與顯卡配置"; Action = { Open-ModelsManageMenu } }
    )
    $footer = @(
        @{ Key = "0"; Label = "返回主選單"; Action = { return "RETURN" } }
    )
    Show-UiMenu -Title "系統選項" -Options $optionMenuItems -FooterOptions $footer
}

# --- 第一層：主選單 ---
$mainMenuItems = @(
    @{ Key = "O"; Label = "選項"; Desc = "環境、引擎與模型管理"; Action = { Open-OptionsMenu } }
)
$mainFooter = @(
    @{ Key = "E"; Label = "關閉程式"; Action = { return "EXIT" } }
)
$mainStatusBlock = {
    @(
        (Get-UvStatus -Short)
        (Get-LlamaStatus)
        (Get-ModelManagerStatus)
    )
}

try {
    Show-UiMenu -Title "" -DynamicSubTitle $mainStatusBlock -Options $mainMenuItems -FooterOptions $mainFooter
}
finally {
    Invoke-ProjectShutdownCleanup
}