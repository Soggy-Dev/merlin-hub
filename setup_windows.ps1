# ==========================================================
# M.E.R.L.I.N. — Windows 11 Setup ($0/month)
# Multi-agent Executive Reasoning, Logistics & Intelligence Network
# Run in PowerShell:
#   powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1
# ==========================================================

$ErrorActionPreference = "Stop"

Write-Host "`n=== M.E.R.L.I.N. INITIALIZATION ($0 OPEN-SOURCE STACK) ===" -ForegroundColor Cyan

# 1. Create .env if missing
if (-not (Test-Path ".env")) {
    # Own random database password and ingest secret, so the samples are never used.
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $envText = [System.IO.File]::ReadAllText((Join-Path (Get-Location) ".env.example"))
    foreach ($name in "POSTGRES_PASSWORD", "MERLIN_INGEST_SECRET") {
        $bytes = New-Object byte[] 32
        $rng.GetBytes($bytes)
        $envText = $envText -replace "(?m)^$name=[^\r\n]*", ("$name=" + (($bytes | ForEach-Object { $_.ToString("x2") }) -join ""))
    }
    [System.IO.File]::WriteAllText((Join-Path (Get-Location) ".env"), $envText)
    Write-Host "[!] Created .env from .env.example, with its own database password and ingest secret." -ForegroundColor Yellow
    Write-Host "    Optional: Paste your FREE Gemini API key from https://aistudio.google.com (or leave blank for 100% local Ollama)." -ForegroundColor Yellow
    Start-Process notepad.exe ".env" -Wait
}

# 2. Verify Docker Desktop is installed & running
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "[X] Docker Desktop not found. Install from https://www.docker.com/products/docker-desktop/" -ForegroundColor Red
    exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[X] Docker Desktop is not running. Open Docker Desktop, wait for 'Engine running', then re-run." -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Docker Desktop is running." -ForegroundColor Green

# 3. Install/configure Ollama + Gemma 4 on RTX 5060
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "[*] Installing Ollama CLI..." -ForegroundColor Cyan
    irm https://ollama.com/install.ps1 | iex
}

$currentHost = [System.Environment]::GetEnvironmentVariable("OLLAMA_HOST", "User")
# This computer only. Docker Desktop still reaches it through host.docker.internal.
if ($currentHost -ne "127.0.0.1:11434") {
    Write-Host "[*] Setting OLLAMA_HOST=127.0.0.1:11434 (not reachable from the network)..." -ForegroundColor Cyan
    [System.Environment]::SetEnvironmentVariable("OLLAMA_HOST", "127.0.0.1:11434", "User")
    $env:OLLAMA_HOST = "127.0.0.1:11434"
}

if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Pulling gemma4:e2b (local vision for CFD charts & graphs)..." -ForegroundColor Green
    ollama pull gemma4:e2b
}

# 4. Build & start containers
Write-Host "`n[*] Building and starting M.E.R.L.I.N. (Postgres + Backend + The Round Table HUD)..." -ForegroundColor Cyan
docker compose up --build -d

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host " M.E.R.L.I.N. & THE ROUND TABLE ARE ONLINE! ($0/month)" -ForegroundColor Green
Write-Host " Dashboard UI:   http://localhost:3000" -ForegroundColor White
Write-Host " API & Docs:     http://localhost:8000/docs" -ForegroundColor White
Write-Host " Auto Inbox:     $(Get-Location)\inbox" -ForegroundColor White
Write-Host "----------------------------------------------------------" -ForegroundColor DarkGray
Write-Host " Need ChatGPT Web to push to The Round Table? Run:" -ForegroundColor Yellow
Write-Host "   docker compose --profile tunnel up -d" -ForegroundColor White
Write-Host "   docker compose logs tunnel" -ForegroundColor White
Write-Host "==========================================================" -ForegroundColor Green
