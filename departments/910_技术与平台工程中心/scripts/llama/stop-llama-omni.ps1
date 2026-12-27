<#
.SYNOPSIS
    Precision stop script for the pinned MiniCPM-o full-omni llama.cpp server.
.DESCRIPTION
    Stops only the server bound to the given port (verified by PID file or port owner and
    executable path). Never kills unrelated llama-server instances on other ports.
#>
param(
    [int]$Port = 19080
)

$ErrorActionPreference = "Stop"

$ServerExe = "C:\Users\FX\Software\llama.cpp\Comni\_internal\resources\build\bin\Release\llama-server.exe"
$LogsDir   = "C:\Users\FX\Software\llama.cpp\logs"
$PidFile   = Join-Path $LogsDir "llama-omni-$Port.pid"

$candidates = @()
if (Test-Path $PidFile) {
    $stored = (Get-Content $PidFile -Raw).Trim()
    if ($stored) { $candidates += [int]$stored }
}
$conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($conns) { $candidates += [int]($conns | Select-Object -First 1).OwningProcess }
$candidates = $candidates | Select-Object -Unique

if (!$candidates) {
    Write-Host "No listener or PID file for port $Port. Nothing to stop."
    Remove-Item $PidFile -ErrorAction SilentlyContinue
    exit 0
}

foreach ($pidVal in $candidates) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$pidVal" -ErrorAction SilentlyContinue
    if (!$proc) { continue }
    if ($proc.ExecutablePath -ne $ServerExe) {
        Write-Host "Skipping PID $pidVal (not the pinned Comni server: $($proc.ExecutablePath))"
        continue
    }
    Write-Host "Stopping MiniCPM-o full-omni server PID $pidVal on port $Port..."
    Stop-Process -Id $pidVal -Force
}

Remove-Item $PidFile -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $Port is still listening after stop."
}
Write-Host "Cleanup completed for port $Port."
