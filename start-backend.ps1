# Khởi động backend FastAPI (http://127.0.0.1:8000, Swagger: /docs)
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\backend"
if ((Get-Service postgresql-x64-17 -ErrorAction SilentlyContinue).Status -ne "Running") {
    Write-Warning "PostgreSQL (postgresql-x64-17) chưa chạy. Mở PowerShell quyền Admin và chạy: Start-Service postgresql-x64-17"
}
$env:PYTHONUTF8 = "1"
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
