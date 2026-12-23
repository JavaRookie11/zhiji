param(
  [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$WebDir = Join-Path $ProjectRoot 'web'
$DevStart = Join-Path $PSScriptRoot 'dev-start.ps1'
$NuxtBin = Join-Path $WebDir 'node_modules\nuxt\bin\nuxt.mjs'
$NodeExe = $null

function Test-PortOpen([int]$Port) {
  return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1)
}

function Wait-Http([string]$Url, [int]$TimeoutSeconds) {
  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  while ((Get-Date) -lt $deadline) {
    try {
      $res = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
      if ($res.StatusCode -ge 200 -and $res.StatusCode -lt 500) { return $true }
    } catch {
      # service is still starting
    }
    Start-Sleep -Milliseconds 800
  }
  return $false
}

$nodeCmd = Get-Command node.exe -ErrorAction SilentlyContinue
if ($nodeCmd) {
  $NodeExe = $nodeCmd.Source
} else {
  foreach ($candidate in @(
    'C:\Program Files\nodejs\node.exe',
    'C:\Program Files (x86)\nodejs\node.exe',
    (Join-Path $env:LOCALAPPDATA 'Programs\nodejs\node.exe')
  )) {
    if ($candidate -and (Test-Path $candidate)) { $NodeExe = $candidate; break }
  }
}

if (-not (Test-Path $DevStart)) {
  Write-Host "[ERROR] Missing scripts\dev-start.ps1" -ForegroundColor Red
  exit 1
}
if (-not (Test-Path $NuxtBin)) {
  Write-Host "[ERROR] Missing web\node_modules\nuxt\bin\nuxt.mjs. Install web dependencies first." -ForegroundColor Red
  exit 1
}
if (-not $NodeExe) {
  Write-Host "[ERROR] node.exe not found. Install Node.js or add it to PATH." -ForegroundColor Red
  exit 1
}

$psExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
if (-not $psExe) { $psExe = 'powershell.exe' }

Write-Host "Project: $ProjectRoot"
Write-Host "Node:    $NodeExe"

# API window also starts MySQL and Redis if they are not running.
if (Test-PortOpen 8000) {
  Write-Host "[SKIP] API port 8000 is already listening."
} else {
  Write-Host "[START] Opening API window (MySQL / Redis / FastAPI)..."
  Start-Process -FilePath $psExe -WorkingDirectory $ProjectRoot -ArgumentList @(
    '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', $DevStart
  )
}

if (Test-PortOpen 3000) {
  Write-Host "[SKIP] Web port 3000 is already listening."
} else {
  Write-Host "[START] Opening Web window (Nuxt)..."
  $webCommand = "& '$NodeExe' '$NuxtBin' dev --host 127.0.0.1 --port 3000"
  Start-Process -FilePath $psExe -WorkingDirectory $WebDir -ArgumentList @(
    '-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $webCommand
  )
}

Write-Host "Waiting for API on http://127.0.0.1:8000 ..."
$apiReady = Wait-Http 'http://127.0.0.1:8000/healthz' 90
if ($apiReady) {
  Write-Host "[OK] API is ready."
} else {
  Write-Host "[WARN] API did not become ready in time. Check the API window." -ForegroundColor Yellow
}

Write-Host "Waiting for Web on http://127.0.0.1:3000 ..."
$webReady = Wait-Http 'http://127.0.0.1:3000/' 120
if ($webReady) {
  Write-Host "[OK] Web is ready."
} else {
  Write-Host "[WARN] Web did not become ready in time. Check the Web window." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Home : http://127.0.0.1:3000/"
Write-Host "Login: http://127.0.0.1:3000/login"
Write-Host "API  : http://127.0.0.1:8000/docs"
Write-Host "Admin: http://127.0.0.1:3000/admin"

if ($apiReady -and $webReady -and -not $NoBrowser) {
  Start-Process 'http://127.0.0.1:3000/'
}
