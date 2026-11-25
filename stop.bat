@echo off
REM Dung backend (cong 8000) va frontend (cong 5173) cua CourseRec AI
setlocal
chcp 65001 >nul
for %%P in (8000 5173) do (
    for /f "tokens=5" %%I in ('netstat -ano ^| findstr /R /C:":%%P .*LISTENING"') do (
        echo Dung tien trinh PID %%I tren cong %%P
        taskkill /PID %%I /T /F >nul 2>nul
    )
)
taskkill /FI "WINDOWTITLE eq CourseRec Backend*" /T /F >nul 2>nul
taskkill /FI "WINDOWTITLE eq CourseRec Frontend*" /T /F >nul 2>nul
echo Da dung CourseRec AI.
timeout /t 2 >nul
