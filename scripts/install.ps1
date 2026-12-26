# Install Ops on Windows without admin rights. Existing configuration is kept.
param(
  [string]$Prefix = "$env:LOCALAPPDATA\Ops",
  [switch]$AddPath
)

$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = Join-Path $Prefix "app"
$BinDir = Join-Path $Prefix "bin"

Write-Host "Installing Ops into $Prefix"
New-Item -ItemType Directory -Force -Path $Prefix, $BinDir | Out-Null

$Exe = Join-Path $AppDir "ops.exe"
if (Test-Path (Join-Path $Here "app/ops.exe")) {
  Write-Host "  mode: bundled binary"
  if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
  Copy-Item -Recurse (Join-Path $Here "app") $AppDir
  $Wrapper = Join-Path $BinDir "ops.cmd"
  "@echo off`r`n`"$Exe`" %*" | Set-Content -Path $Wrapper -Encoding ascii
} elseif (Test-Path (Join-Path $Here "pyproject.toml")) {
  Write-Host "  mode: source (creating virtualenv)"
  python -m venv (Join-Path $Prefix "venv")
  & (Join-Path $Prefix "venv/Scripts/python.exe") -m pip install --upgrade pip | Out-Null
  & (Join-Path $Prefix "venv/Scripts/python.exe") -m pip install $Here
  $Exe = Join-Path $Prefix "venv/Scripts/ops.exe"
  $Share = Join-Path $Prefix "share/ops"
  if (Test-Path $Share) { Remove-Item -Recurse -Force $Share }
  New-Item -ItemType Directory -Force -Path $Share | Out-Null
  foreach ($Item in @("web", "data_hub")) {
    if (Test-Path (Join-Path $Here $Item)) {
      Copy-Item -Recurse (Join-Path $Here $Item) $Share
    }
  }
  $Wrapper = Join-Path $BinDir "ops.cmd"
  "@echo off`r`nset `"OPS_RESOURCE_ROOT=$Share`"`r`n`"$Exe`" %*" | Set-Content -Path $Wrapper -Encoding ascii
} else {
  throw "no bundled app or source tree found in $Here"
}

Write-Host "  launcher: $BinDir\ops.cmd"
Write-Host "  existing configuration and data were left untouched"

if ($AddPath) {
  $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
  $Parts = @()
  if ($UserPath) { $Parts = $UserPath.Split(";") | Where-Object { $_ } }
  if ($Parts -notcontains $BinDir) {
    $NewPath = (@($Parts) + $BinDir) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
    Write-Host "  added $BinDir to the user PATH (restart your terminal)"
  } else {
    Write-Host "  $BinDir is already on the user PATH"
  }
} else {
  Write-Host "  add to PATH: setx PATH `"%PATH%;$BinDir`""
}

if (Test-Path $Exe) {
  Write-Host -NoNewline "  self-test: "
  & $Exe --version
}

Write-Host "Installed. Run: $BinDir\ops.cmd --help"
