@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title Day Trader Homeroom - Windows Desktop Installer

echo ==================================================
echo   Day Trader Homeroom - Windows Desktop Installer
echo ==================================================

where git >nul 2>nul || (echo Error: Git is required. Download from https://git-scm.com/ & pause & exit /b 1)
where python >nul 2>nul || (echo Error: Python 3.8+ is required. Download from https://www.python.org/ & pause & exit /b 1)

set "BASE=%USERPROFILE%\DayTraderHomeroom"
if not exist "%BASE%" mkdir "%BASE%"

for %%R in (day-trader-homeroom day-trader-skill day-trader-bitcoin day-trader-gold-cfd) do (
  if exist "%BASE%\%%R\.git" (
    echo [Update] %%R...
    git -C "%BASE%\%%R" pull --ff-only
  ) else (
    echo [Clone]  %%R...
    git clone "https://github.com/paemeekorn2540-bit/%%R.git" "%BASE%\%%R"
  )
)

if not exist "%BASE%\day-trader-homeroom\trader" mkdir "%BASE%\day-trader-homeroom\trader"
if not exist "%BASE%\day-trader-homeroom\trader\universe.txt" (
  echo [Data]   Downloading 5,904 US stocks universe...
  python "%BASE%\day-trader-skill\trader-scanner\scan.py" universe --out "%BASE%\day-trader-homeroom\trader\universe.txt"
)

:: Create silent launcher VBS (starts server.py without console window and opens App Window)
set "VBS=%BASE%\day-trader-homeroom\Launch-DayTraderHomeroom.vbs"
(
  echo Set WshShell = CreateObject^("WScript.Shell"^)
  echo Set fso = CreateObject^("Scripting.FileSystemObject"^)
  echo baseDir = "%BASE%\day-trader-homeroom"
  echo WshShell.CurrentDirectory = baseDir
  echo WshShell.Run "pythonw.exe server.py", 0, False
  echo WScript.Sleep 1500
  echo url = "http://127.0.0.1:8765/#stocks"
  echo edge1 = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
  echo edge2 = "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
  echo chrome1 = "C:\Program Files\Google\Chrome\Application\chrome.exe"
  echo If fso.FileExists^(chrome1^) Then
  echo   WshShell.Run Chr^(34^) ^& chrome1 ^& Chr^(34^) ^& " --app=" ^& url, 1, False
  echo ElseIf fso.FileExists^(edge1^) Then
  echo   WshShell.Run Chr^(34^) ^& edge1 ^& Chr^(34^) ^& " --app=" ^& url, 1, False
  echo ElseIf fso.FileExists^(edge2^) Then
  echo   WshShell.Run Chr^(34^) ^& edge2 ^& Chr^(34^) ^& " --app=" ^& url, 1, False
  echo Else
  echo   WshShell.Run url, 1, False
  echo End If
) > "%VBS%"

:: Create Desktop Shortcut
powershell -NoProfile -Command "$s=(New-Object -COM WScript.Shell).CreateShortcut('%USERPROFILE%\Desktop\Day Trader Homeroom.lnk'); $s.TargetPath='wscript.exe'; $s.Arguments='\"%VBS%\"'; $s.WorkingDirectory='%BASE%\day-trader-homeroom'; $s.Description='Day Trader Homeroom'; $s.Save()"

echo.
echo ==================================================
echo   Installed! Desktop shortcut created:
echo   %USERPROFILE%\Desktop\Day Trader Homeroom.lnk
echo ==================================================
wscript.exe "%VBS%"
pause
