# ==========================================================================
#  Cài extension pgvector (bản chính thức, build từ source) vào PostgreSQL 17
#  Cách chạy: chuột phải PowerShell > "Run as administrator", rồi:
#      powershell -ExecutionPolicy Bypass -File D:\DATN\app\install-pgvector.ps1
#  Script:
#    1. Cài Visual Studio 2022 Build Tools (C++), nếu máy chưa có  (winget)
#    2. Tải source pgvector đúng tag phát hành (github.com/pgvector/pgvector)
#    3. Build bằng nmake và copy vector.dll + file extension vào PostgreSQL 17
#  Không đụng tới dữ liệu / database / cấu hình PostgreSQL.
# ==========================================================================
$ErrorActionPreference = 'Stop'
$PgVectorTag = 'v0.8.7'
$PgRoot = 'C:\Program Files\PostgreSQL\17'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host '[LOI] Hay chay PowerShell bang "Run as administrator".' -ForegroundColor Red; exit 1 }
if (-not (Test-Path "$PgRoot\bin\pg_config.exe")) { Write-Host "[LOI] Khong thay PostgreSQL 17 tai $PgRoot" -ForegroundColor Red; exit 1 }

# ---- 1. Visual Studio Build Tools (C++) ----------------------------------
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
function Find-VcVars {
    if (-not (Test-Path $vswhere)) { return $null }
    $vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if ($vs) { $p = Join-Path $vs 'VC\Auxiliary\Build\vcvars64.bat'; if (Test-Path $p) { return $p } }
    return $null
}
$vcvars = Find-VcVars
if (-not $vcvars) {
    Write-Host '[..] Cai Visual Studio 2022 Build Tools (C++) - mat 10-20 phut...'
    winget install --id Microsoft.VisualStudio.2022.BuildTools -e --accept-package-agreements --accept-source-agreements `
        --override '--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended'
    $vcvars = Find-VcVars
    if (-not $vcvars) { Write-Host '[LOI] Khong tim thay vcvars64.bat sau khi cai Build Tools.' -ForegroundColor Red; exit 1 }
}
Write-Host "[OK] MSVC: $vcvars"

# ---- 2. Source pgvector ---------------------------------------------------
$src = Join-Path $env:TEMP "pgvector-$PgVectorTag"
if (Test-Path $src) { Remove-Item -Recurse -Force $src }
git clone --depth 1 --branch $PgVectorTag https://github.com/pgvector/pgvector.git $src
if ($LASTEXITCODE -ne 0) { Write-Host '[LOI] git clone that bai' -ForegroundColor Red; exit 1 }

# ---- 3. Build + install ---------------------------------------------------
$cmd = "call `"$vcvars`" && set `"PGROOT=$PgRoot`" && cd /d `"$src`" && nmake /NOLOGO /F Makefile.win && nmake /NOLOGO /F Makefile.win install"
cmd /c $cmd
if ($LASTEXITCODE -ne 0) { Write-Host '[LOI] Build pgvector that bai' -ForegroundColor Red; exit 1 }

if (Test-Path "$PgRoot\share\extension\vector.control") {
    Write-Host "[OK] Da cai pgvector $PgVectorTag vao $PgRoot" -ForegroundColor Green
    Write-Host '     Tiep theo (khong can admin): cd D:\DATN\app\backend; .venv\Scripts\python -m scripts.init_db'
} else {
    Write-Host '[LOI] Khong thay vector.control sau khi cai.' -ForegroundColor Red; exit 1
}
