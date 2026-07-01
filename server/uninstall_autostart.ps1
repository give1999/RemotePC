$isAdmin = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
$isInAdminRole = $isAdmin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isInAdminRole) {
    Write-Warning "Для удаления задачи планировщика требуются права администратора. Пожалуйста, запустите этот скрипт с повышенными привилегиями."
    Exit 1
}

$process = Start-Process -FilePath "schtasks.exe" -ArgumentList "/delete /tn `"RemotePCServer`" /f" -NoNewWindow -PassThru -Wait

if ($process.ExitCode -eq 0) {
    Write-Host "Задача RemotePCServer успешно удалена из планировщика задач Windows."
} else {
    Write-Error "Не удалось удалить задачу RemotePCServer из планировщика задач Windows."
    Exit $process.ExitCode
}
