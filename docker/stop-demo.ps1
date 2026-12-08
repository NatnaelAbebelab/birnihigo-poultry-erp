# Stop the demo containers. Data is kept; start-demo.ps1 brings it back in under a minute.
Set-Location -Path (Join-Path $PSScriptRoot "..")
docker compose -f docker/compose.yaml stop
