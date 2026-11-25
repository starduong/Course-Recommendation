@echo off
REM ==========================================================================
REM  CourseRec AI - chay ca Backend (FastAPI :8000) va Frontend (Vite :5173)
REM  Cach dung: nhap dup file nay. Dong 2 cua so "CourseRec Backend" va
REM  "CourseRec Frontend" (hoac chay stop.bat) de dung he thong.
REM ==========================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title CourseRec AI - Launcher

echo.
echo  === CourseRec AI ===
echo.

REM ---- 1. Kiem tra moi truong ------------------------------------------------
if not exist "backend\.venv\Scripts\python.exe" (
    echo [LOI] Chua co moi truong Python: backend\.venv
    echo       Xem README.md muc "Cai dat".
    goto :fail
)
if not exist "backend\.env" (
    echo [LOI] Thieu file backend\.env  ^(copy tu backend\.env.example^)
    goto :fail
)
where npm >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay Node.js / npm trong PATH.
    goto :fail
)

REM ---- 2. PostgreSQL + pgvector ----------------------------------------------
set "PG_SERVICE=postgresql-x64-17"
sc query %PG_SERVICE% | find "RUNNING" >nul
if errorlevel 1 (
    echo [!] PostgreSQL ^(%PG_SERVICE%^) chua chay. Dang thu khoi dong...
    net start %PG_SERVICE% >nul 2>nul
    sc query %PG_SERVICE% | find "RUNNING" >nul
    if errorlevel 1 (
        echo [LOI] Khong khoi dong duoc PostgreSQL ^(can quyen Administrator^).
        echo       Chuot phai run.bat ^> "Run as administrator", hoac chay:
        echo       Start-Service %PG_SERVICE%   trong PowerShell quyen Admin.
        goto :fail
    )
)
echo [OK] PostgreSQL dang chay
if not exist "C:\Program Files\PostgreSQL\17\share\extension\vector.control" (
    echo [LOI] PostgreSQL chua co extension pgvector.
    echo       Chay install-pgvector.ps1 mot lan bang PowerShell "Run as administrator".
    goto :fail
)
echo [OK] pgvector da cai

REM ---- 3. Kiem tra cong da bi chiem chua -------------------------------------
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul
if not errorlevel 1 (
    echo [!] Cong 8000 dang duoc su dung - co the backend da chay. Chay stop.bat truoc neu can.
    goto :fail
)
netstat -ano | findstr /R /C:":5173 .*LISTENING" >nul
if not errorlevel 1 (
    echo [!] Cong 5173 dang duoc su dung - co the frontend da chay. Chay stop.bat truoc neu can.
    goto :fail
)

REM ---- 4. Cai package frontend lan dau ---------------------------------------
if not exist "frontend\node_modules" (
    echo [..] Cai dat package frontend lan dau ^(npm install^)...
    pushd frontend
    call npm install --no-audit --no-fund
    popd
)

REM ---- 5. Khoi dong backend & frontend o 2 cua so rieng ----------------------
echo [..] Khoi dong backend  : http://127.0.0.1:8000  ^(API docs: /docs^)
start "CourseRec Backend" cmd /k "cd /d "%~dp0backend" && set "PYTHONUTF8=1" && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

echo [..] Khoi dong frontend : http://localhost:5173
start "CourseRec Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev -- --host 127.0.0.1 --port 5173 --strictPort"

REM ---- 6. Doi backend + mo hinh BGE-M3 san sang roi mo trinh duyet -----------
echo [..] Dang nap mo hinh BGE-M3 ^(khoang 20-40 giay^)...
set /a tries=0
:wait
set /a tries+=1
timeout /t 2 /nobreak >nul
powershell -NoProfile -Command "try { (Invoke-RestMethod -TimeoutSec 2 http://127.0.0.1:8000/api/health).encoder.ready } catch { 'False' }" | find "True" >nul
if not errorlevel 1 goto :ready
if %tries% GEQ 60 (
    echo [!] Backend chua san sang sau 2 phut - xem cua so "CourseRec Backend".
    goto :open
)
goto :wait

:ready
echo [OK] AI engine san sang

:open
start "" http://localhost:5173
echo.
echo  He thong da chay. Dong 2 cua so Backend/Frontend hoac chay stop.bat de dung.
echo.
timeout /t 5 >nul
exit /b 0

:fail
echo.
pause
exit /b 1
