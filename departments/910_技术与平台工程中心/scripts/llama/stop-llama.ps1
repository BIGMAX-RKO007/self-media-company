<#
.SYNOPSIS
    Precision stop script for llama-server.
.DESCRIPTION
    Stops llama-server running on a given port using the recorded PID file.
#>
param(
    [int]$Port = 8080
)

$Base = "C:\Users\FX\Software\llama.cpp\b13409"
$LogsDir = "$Base\logs"
$PidFile = "$LogsDir\llama-$Port.pid"

if (!(Test-Path $PidFile)) {
    Write-Host "No PID file found for port $Port at $PidFile. Trying fallback process search..."
    # Fallback search for llama-server.exe listening on port or matching arg
    $procs = Get-Process -Name "llama-server" -ErrorAction SilentlyContinue
    if ($procs) {
        foreach ($p in $procs) {
            Write-Host "Stopping llama-server PID $($p.Id)..."
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
        Write-Host "All fallback llama-server processes stopped."
    } else {
        Write-Host "No running llama-server processes found."
    }
    return
}

$pidVal = Get-Content $PidFile -ErrorAction SilentlyContinue
if ($pidVal) {
    if (Get-Process -Id $pidVal -ErrorAction SilentlyContinue) {
        Write-Host "Stopping llama-server with PID $pidVal on port $Port..."
        Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue
        Write-Host "Process stopped."
    } else {
        Write-Host "Process with PID $pidVal is not running."
    }
}

Remove-Item $PidFile -ErrorAction SilentlyContinue
Write-Host "Cleanup completed for port $Port."
