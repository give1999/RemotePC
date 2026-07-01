$pythonPath = $null
$candidates = @("pythonw.exe", "python.exe")

foreach ($c in $candidates) {
    $cmd = Get-Command $c -ErrorAction SilentlyContinue
    if ($cmd) {
        if ($cmd.Source -notlike "*WindowsApps*") {
            $pythonPath = $cmd.Source
            break
        }
    }
}

if (-not $pythonPath) {
    foreach ($c in $candidates) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if ($cmd) {
            $pythonPath = $cmd.Source
            break
        }
    }
}

if (-not $pythonPath) {
    Write-Error "Интерпретатор Python не найден в PATH."
    Exit 1
}

$scriptDir = $PSScriptRoot
if (-not $scriptDir) {
    $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}
$mainPath = Join-Path $scriptDir "main.py"
$projectRoot = Split-Path -Parent $scriptDir

$isAdmin = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
$isInAdminRole = $isAdmin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isInAdminRole) {
    Write-Warning "Для регистрации задачи планировщика требуются права администратора. Пожалуйста, запустите этот скрипт с повышенными привилегиями."
    Exit 1
}

$runScript = Join-Path $projectRoot "run_server.pyw"
$runScript = [System.IO.Path]::GetFullPath($runScript)

# В планировщике задач Windows внутренние кавычки в аргументе /tr должны быть экранированы с помощью обратного слэша и кавычки.
$taskRun = "\`"$pythonPath\`" \`"$runScript\`""

$process = Start-Process -FilePath "schtasks.exe" -ArgumentList "/create /tn `"RemotePCServer`" /tr `"$taskRun`" /sc onlogon /rl highest /f" -NoNewWindow -PassThru -Wait

if ($process.ExitCode -eq 0) {
    Write-Host "Регистрация задачи RemotePCServer в планировщике задач Windows выполнена успешно."
} else {
    Write-Error "Не удалось зарегистрировать задачу в планировщике задач Windows."
    Exit $process.ExitCode
}
