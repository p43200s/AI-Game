@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "_bin" mkdir "_bin"
if not exist "_models" mkdir "_models"
if not exist "_data\characters" mkdir "_data\characters"
if not exist "_data\saves" mkdir "_data\saves"

set "PY_DIR=%~dp0_bin\python"
set "PY_EXE=%PY_DIR%\python.exe"
set "PY_VER=3.12.8"
set "PY_ZIP=_bin\python-embed.zip"
set "PY_URL=https://www.python.org/ftp/python/%PY_VER%/python-%PY_VER%-embed-amd64.zip"
set "TCL_URL=https://www.python.org/ftp/python/%PY_VER%/amd64/tcltk.msi"

if exist "%PY_EXE%" goto CHECK_TK

echo [初次啟動] 正在下載隔離 Python 執行環境...
curl -L --progress-bar "%PY_URL%" -o "%PY_ZIP%"
if errorlevel 1 (
    echo [錯誤] 下載 Python 環境失敗。
    pause
    exit /b 1
)

powershell -NoProfile -Command "Expand-Archive -Path '%PY_ZIP%' -DestinationPath '%PY_DIR%' -Force"
del "%PY_ZIP%" >nul 2>&1

:CHECK_TK
if exist "%PY_DIR%\_tkinter.pyd" goto CHECK_PTH

echo [初次啟動] 正在下載並提取官方 tcl/tk 視窗核心 (約 3.4 MB)...
curl -L --progress-bar "%TCL_URL%" -o "_bin\tcltk.msi"
if errorlevel 1 (
    echo [錯誤] 下載 tcltk.msi 失敗。
    pause
    exit /b 1
)

if exist "_bin\tcl_extract" rmdir /s /q "_bin\tcl_extract" >nul 2>&1
msiexec /a "%~dp0_bin\tcltk.msi" /qn TARGETDIR="%~dp0_bin\tcl_extract"
if not exist "_bin\tcl_extract\DLLs\_tkinter.pyd" (
    echo [錯誤] 提取 tcl/tk 核心檔案失敗。
    pause
    exit /b 1
)

copy /y "_bin\tcl_extract\DLLs\_tkinter.pyd" "%PY_DIR%\" >nul
copy /y "_bin\tcl_extract\DLLs\tcl86t.dll" "%PY_DIR%\" >nul
copy /y "_bin\tcl_extract\DLLs\tk86t.dll" "%PY_DIR%\" >nul
if exist "_bin\tcl_extract\DLLs\zlib1.dll" copy /y "_bin\tcl_extract\DLLs\zlib1.dll" "%PY_DIR%\" >nul
xcopy /e /i /y "_bin\tcl_extract\tcl" "%PY_DIR%\tcl" >nul
xcopy /e /i /y "_bin\tcl_extract\Lib\tkinter" "%PY_DIR%\Lib\tkinter" >nul

rmdir /s /q "_bin\tcl_extract" >nul 2>&1
del "_bin\tcltk.msi" >nul 2>&1

:CHECK_PTH
REM 重寫 python312._pth 確保包含 Lib、Lib\site-packages 與 tcl 支援
> "%PY_DIR%\python312._pth" (
    echo python312.zip
    echo .
    echo Lib
    echo Lib\site-packages
    echo import site
)

:CHECK_CTK
"%PY_EXE%" -c "import customtkinter" >nul 2>&1
if not errorlevel 1 goto RUN_APP

echo [初次啟動] 正在安裝 CustomTkinter...
curl -L -s "https://bootstrap.pypa.io/get-pip.py" -o "_bin\get-pip.py"
"%PY_EXE%" "_bin\get-pip.py" --no-warn-script-location >nul
del "_bin\get-pip.py" >nul 2>&1

"%PY_EXE%" -m pip install customtkinter --no-warn-script-location >nul
if errorlevel 1 (
    echo [錯誤] 安裝 CustomTkinter 失敗。
    pause
    exit /b 1
)

:RUN_APP
"%PY_EXE%" -c "import customtkinter" >nul 2>&1
if errorlevel 1 (
    echo [錯誤] 環境驗證失敗，請檢查 _bin\python 目錄。
    pause
    exit /b 1
)

start "" "%PY_DIR%\pythonw.exe" -B "%~dp0_src\main.py"