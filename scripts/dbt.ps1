# Chạy dbt với cấu hình từ .env, ví dụ:
#   .\scripts\dbt.ps1 build
#   .\scripts\dbt.ps1 source freshness
#   .\scripts\dbt.ps1 docs generate; .\scripts\dbt.ps1 docs serve
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    & (Join-Path $root ".venv\Scripts\python.exe") -m pipelines.dbt_runner @args
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
