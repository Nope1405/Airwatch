# Chạy pipeline một lần và ghi log theo ngày vào logs\run_YYYYMMDD.log.
# Task Scheduler gọi file này mỗi giờ (xem scripts\register_task.ps1). Chạy tay cũng được:
#   powershell -ExecutionPolicy Bypass -File scripts\run_hourly.ps1

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ("run_{0:yyyyMMdd}.log" -f (Get-Date))

$python = Join-Path $root ".venv\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"

# Dùng cmd để gom stdout + stderr vào log mà không bị PowerShell 5.1 bọc thành lỗi
cmd /c "`"$python`" -m pipelines.run >> `"$log`" 2>&1"
exit $LASTEXITCODE
