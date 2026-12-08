# Start the Birnihigo ERP demo (ERPNext v16 + OB Poultry + demo data) with Docker Desktop.
# Usage (from the project folder):  powershell -ExecutionPolicy Bypass -File docker\start-demo.ps1
$ErrorActionPreference = "Continue"
Set-Location -Path (Join-Path $PSScriptRoot "..")
$compose = "docker/compose.yaml"
$port = if ($env:HTTP_PORT) { $env:HTTP_PORT } else { "8080" }

docker info 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Desktop is not running. Start Docker Desktop, wait for 'Engine running', then run this again." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Building and starting Birnihigo ERP..." -ForegroundColor Cyan
Write-Host "First run downloads about 2 GB and takes 10-20 minutes. Later starts take under a minute." -ForegroundColor Cyan
docker compose -f $compose up -d --build
if ($LASTEXITCODE -ne 0) {
    Write-Host "docker compose failed. Scroll up for the error." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "Creating the site and loading demo data. Progress:" -ForegroundColor Cyan
docker compose -f $compose logs -f --no-log-prefix create-site
$exitCode = docker inspect -f "{{.State.ExitCode}}" birnihigo-erp-create-site-1 2>$null
if ($exitCode -ne "0") {
    Write-Host "Site setup did not finish (exit code $exitCode). See the log above." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Ready: http://localhost:$port" -ForegroundColor Green
Write-Host "  Administrator / admin" -ForegroundColor Green
Write-Host "  manager@birnihigo.demo / Birnihigo@2026" -ForegroundColor Green
Start-Process "http://localhost:$port"
