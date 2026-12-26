# Remove Ops from Windows. Data is kept unless -PurgeData is passed.
param(
  [string]$Prefix = "$env:LOCALAPPDATA\Ops",
  [switch]$PurgeData
)

$ErrorActionPreference = "Stop"

if ($PurgeData) {
  Write-Host "Removing $Prefix (including data)"
  if (Test-Path $Prefix) { Remove-Item -Recurse -Force $Prefix }
} else {
  Write-Host "Removing Ops program files from $Prefix"
  foreach ($Item in @("app", "venv", "share\ops", "bin\ops.cmd")) {
    $Path = Join-Path $Prefix $Item
    if (Test-Path $Path) { Remove-Item -Recurse -Force $Path }
  }
  Write-Host "  configuration and data retained under $Prefix"
}

Write-Host "Uninstalled. Remove $Prefix\bin from PATH if you added it."
