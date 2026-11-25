# Khởi động frontend (http://localhost:5173) – proxy /api sang backend
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\frontend"
if (-not (Test-Path node_modules)) { npm install }
npm run dev -- --host 127.0.0.1
