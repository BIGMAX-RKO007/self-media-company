<#
.SYNOPSIS
    Production-grade startup script for llama-server (ECO CPU mode).
.DESCRIPTION
    Launches llama-server in the background, redirects logs, records PID, and verifies health.
#>
param(
    [string]$ModelName = "nemotron", # "nemotron" or "heretic"
    [int]$Port = 8080,
    [int]$Threads = 8,
    [int]$ContextSize = 8192
)

$Base = "C:\Users\FX\Software\llama.cpp\b13409"
$ServerExe = "$Base\cpu\llama-server.exe"
$LogsDir = "$Base\logs"
if (!(Test-Path $LogsDir)) { New-Item -ItemType Directory -Path $LogsDir | Out-Null }

$ModelPath = ""
$MmprojPath = ""

if ($ModelName -eq "nemotron") {
    $ModelPath = "$Base\models\NVIDIA-Nemotron-3.5-Bolt-E4B-Q8_0.gguf"
    $Port = 8080
} elseif ($ModelName -eq "heretic") {
    $ModelPath = "$Base\models\gemma-4-E4B-it-ultra-uncensored-heretic-Q4_K_M.gguf"
    $MmprojPath = "$Base\models\gemma-4-E4B-it-mmproj-BF16.gguf"
    $Port = 8081
} else {
    Write-Error "Unknown model name: $ModelName. Choose 'nemotron' or 'heretic'."
    exit 1
}

if (!(Test-Path $ModelPath)) {
    Write-Error "Model file not found: $ModelPath"
    exit 1
}

$PidFile = "$LogsDir\llama-$Port.pid"
if (Test-Path $PidFile) {
    $oldPid = Get-Content $PidFile
    if (Get-Process -Id $oldPid -ErrorAction SilentlyContinue) {
        Write-Warning "llama-server on port $Port is already running with PID $oldPid."
        exit 0
    }
}

$ArgsList = @(
    "-m", $ModelPath,
    "--host", "127.0.0.1",
    "--port", $Port.ToString(),
    "-c", $ContextSize.ToString(),
    "-t", $Threads.ToString(),
    "--temp", "0.2"
)

if ($MmprojPath -and (Test-Path $MmprojPath)) {
    $ArgsList += "--mmproj"
    $ArgsList += $MmprojPath
}

Write-Host "Starting llama-server ($ModelName) on port $Port with $Threads threads..."
$srv = Start-Process -FilePath $ServerExe -ArgumentList $ArgsList -WorkingDirectory $Base `
    -RedirectStandardOutput "$LogsDir\server-$Port.log" `
    -RedirectStandardError "$LogsDir\server-$Port.err.log" `
    -PassThru -WindowStyle Hidden

$srv.Id | Out-File -FilePath $PidFile -NoNewline

# Health check polling
$ok = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) {
            $ok = $true
            break
        }
    } catch {}
    Write-Host "[${i}/30] Waiting for server health..."
}

if ($ok) {
    Write-Host "SUCCESS: llama-server ($ModelName) started successfully with PID $($srv.Id) on port $Port."
} else {
    Write-Error "ERROR: llama-server failed to respond to health check within 60s."
    Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    Remove-Item $PidFile -ErrorAction SilentlyContinue
    exit 1
}
