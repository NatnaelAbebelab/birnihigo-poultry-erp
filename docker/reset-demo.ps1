# Delete the demo completely (containers + database + files) so the next start-demo.ps1
# rebuilds the image and reloads fresh demo data dated to today.
Set-Location -Path (Join-Path $PSScriptRoot "..")
$answer = Read-Host "This deletes all demo data. Type YES to continue"
if ($answer -ne "YES") { Write-Host "Cancelled."; exit 0 }
docker compose -f docker/compose.yaml down -v --remove-orphans
docker image rm birnihigo-erp:local 2>$null
Write-Host "Demo removed. Run docker\start-demo.ps1 to start fresh." -ForegroundColor Green
