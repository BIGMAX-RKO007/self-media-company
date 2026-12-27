<#
.SYNOPSIS
    Starts the pinned MiniCPM-o 4.5 full-omni llama.cpp CUDA server (Comni fork, port 19080).
.DESCRIPTION
    Single-instance launcher with PID file, log redirection, /health readiness polling and
    warmup settle. Does not restart an already healthy instance.
    All modalities (audio/vision/TTS/Token2Wav) are mounted by /v1/stream/omni_init at runtime,
    not by startup flags. Do not mix /v1/chat/completions with /v1/stream/* on one process.
#>
param(
    [int]$Port = 19080,
    [int]$ContextSize = 4096,
    [int]$GpuLayers = 99,
    [string]$BindHost = "127.0.0.1",
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$ServerExe = "C:\Users\FX\Software\llama.cpp\Comni\_internal\resources\build\bin\Release\llama-server.exe"
$ModelDir  = "C:\Users\FX\Models\MiniCPM-o-4_5-gguf"
$ModelPath = Join-Path $ModelDir "MiniCPM-o-4_5-Q4_K_M.gguf"
$LogsDir   = "C:\Users\FX\Software\llama.cpp\logs"
$PidFile   = Join-Path $LogsDir "llama-omni-$Port.pid"
$HealthUrl = "http://${BindHost}:$Port/health"

if (!(Test-Path $ServerExe)) { throw "Server binary not found: $ServerExe" }
if (!(Test-Path $ModelPath)) { throw "Model file not found: $ModelPath" }
if (!(Test-Path $LogsDir)) { New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null }

function Get-Health {
    try {
        $r = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 2
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Get-PortOwnerPid {
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($conns) { return ($conns | Select-Object -First 1).OwningProcess }
    return $null
}

# Single-instance check: leave a healthy instance untouched (no restart).
$existingPid = $null
if (Test-Path $PidFile) {
    $stored = (Get-Content $PidFile -Raw).Trim()
    if ($stored -and (Get-Process -Id $stored -ErrorAction SilentlyContinue)) { $existingPid = [int]$stored }
}
$portPid = Get-PortOwnerPid
if (!$existingPid -and $portPid) { $existingPid = [int]$portPid }

if ($existingPid) {
    $procPath = (Get-CimInstance Win32_Process -Filter "ProcessId=$existingPid" -ErrorAction SilentlyContinue).ExecutablePath
    if ($procPath -ne $ServerExe) {
        throw "Port $Port is held by a different process (PID $existingPid, $procPath). Refusing to touch it."
    }
    if (Get-Health) {
        Write-Host "ALREADY RUNNING: PID $existingPid answers $HealthUrl. No restart performed."
        $existingPid | Out-File -FilePath $PidFile -NoNewline -Encoding ascii
        exit 0
    }
    if (!$Force) {
        throw "PID $existingPid is alive but not healthy. Re-run with -Force to stop it first."
    }
    Write-Host "Force-stopping unhealthy PID $existingPid..."
    Stop-Process -Id $existingPid -Force
    Start-Sleep -Seconds 2
    Remove-Item $PidFile -ErrorAction SilentlyContinue
}

# Pinned launch parameters (verified in stage 3: 3.5 - 3.9).
$ArgList = @(
    "--host", $BindHost,
    "--port", $Port.ToString(),
    "--model", $ModelPath,
    "--ctx-size", $ContextSize.ToString(),
    "--n-gpu-layers", $GpuLayers.ToString(),
    "--repeat-penalty", "1.05",
    "--temp", "0.7"
)

Write-Host "Starting MiniCPM-o full-omni server on ${BindHost}:$Port ..."
$srv = Start-Process -FilePath $ServerExe -ArgumentList $ArgList `
    -WorkingDirectory (Split-Path $ServerExe) `
    -RedirectStandardOutput (Join-Path $LogsDir "omni-$Port.log") `
    -RedirectStandardError (Join-Path $LogsDir "omni-$Port.err.log") `
    -PassThru -WindowStyle Hidden

$srv.Id | Out-File -FilePath $PidFile -NoNewline -Encoding ascii

$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 2
    if (Get-Health) { $ok = $true; break }
    if ($srv.HasExited) { throw "llama-server exited early (code $($srv.ExitCode)). See $LogsDir\omni-$Port.log" }
    Write-Host "[$i/60] Waiting for health..."
}

if ($ok) {
    Start-Sleep -Seconds 2  # allow internal warmup to settle before omni_init
    $props = Invoke-RestMethod -Uri "http://${BindHost}:$Port/props" -TimeoutSec 5
    Write-Host "SUCCESS: PID $($srv.Id) ready on $HealthUrl"
    Write-Host "  slots=$($props.total_slots) (single-slot FIFO), n_ctx=$($props.default_generation_settings.n_ctx), build=$($props.build_info)"
    Write-Host "  VRAM ~6.8 GB idle; full omni modules mount on /v1/stream/omni_init (~15.4 GB)."
} else {
    Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    Remove-Item $PidFile -ErrorAction SilentlyContinue
    throw "Health check failed within 120s. See $LogsDir\omni-$Port.log"
}
