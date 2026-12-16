# Đăng ký task "AirWatch hourly" trong Windows Task Scheduler: chạy scripts\run_hourly.ps1
# vào phút thứ 5 mỗi giờ, khi bạn đang đăng nhập. Chỉ cần chạy MỘT lần:
#   powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1
#
# Xem trạng thái:  Get-ScheduledTask -TaskName "AirWatch hourly" | Get-ScheduledTaskInfo
# Chạy ngay:       Start-ScheduledTask -TaskName "AirWatch hourly"
# Gỡ bỏ:           Unregister-ScheduledTask -TaskName "AirWatch hourly" -Confirm:$false

$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $root "scripts\run_hourly.ps1"

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
    -WorkingDirectory $root

# Bắt đầu từ phút :05 của giờ tới, lặp lại mỗi giờ
$now = Get-Date
$start = $now.Date.AddHours($now.Hour + 1).AddMinutes(5)
$trigger = New-ScheduledTaskTrigger -Once -At $start -RepetitionInterval (New-TimeSpan -Hours 1)

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "AirWatch hourly" `
    -Description "AirWatch VN: lấy dữ liệu Open-Meteo mỗi giờ (bronze -> silver)" `
    -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null

Write-Host "Đã đăng ký 'AirWatch hourly', lần chạy đầu: $start"
