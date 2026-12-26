# Build a portable Windows archive for Ops.
# Runs on windows-latest in CI. Without PyInstaller it falls back to a source zip.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Version = if ($env:OPS_VERSION) { $env:OPS_VERSION } else {
  (python -c "import sys; sys.path.insert(0, r'$Root/src'); import ops; print(ops.__version__)")
}
$Arch = if ($env:OPS_ARCH) { $env:OPS_ARCH } else { "x86_64" }
$Name = "ops-$Version-windows-$Arch"
$Stage = Join-Path $Root "build/windows/$Name"
$Dist = Join-Path $Root "dist"
$Mode = if ($env:OPS_PACKAGE_MODE) { $env:OPS_PACKAGE_MODE } else { "auto" }

if ($Mode -eq "auto") {
  python -c "import PyInstaller" 2>$null
  if ($LASTEXITCODE -eq 0) { $Mode = "pyinstaller" } else { $Mode = "source" }
}

Write-Host "Packaging Ops $Version for windows-$Arch (mode: $Mode)"
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force -Path $Stage, $Dist | Out-Null

if ($Mode -eq "pyinstaller") {
  python -m PyInstaller --noconfirm --clean --onedir --name ops `
    --distpath $Stage `
    --workpath (Join-Path $Root "build/pyinstaller-work") `
    --specpath (Join-Path $Root "build/pyinstaller-spec") `
    --paths (Join-Path $Root "src") `
    --add-data "$Root/web/studio;web/studio" `
    --add-data "$Root/data_hub;data_hub" `
    --collect-submodules uvicorn `
    --collect-submodules keyring `
    --collect-submodules sqlalchemy `
    --hidden-import uvicorn.logging `
    --hidden-import uvicorn.loops.auto `
    --hidden-import uvicorn.protocols.http.auto `
    --hidden-import uvicorn.protocols.websockets.auto `
    --hidden-import uvicorn.lifespan.on `
    (Join-Path $Root "scripts/ops_entry.py")
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
  Move-Item (Join-Path $Stage "ops") (Join-Path $Stage "app")
} elseif ($Mode -eq "source") {
  $Files = @(
    "pyproject.toml", "LICENSE", "README.md", "CHANGELOG.md", "SECURITY.md", "CITATION.cff",
    "ops.yaml.example", "limits.yaml.example", "provider_training.yaml.example"
  )
  foreach ($File in $Files) {
    Copy-Item (Join-Path $Root $File) $Stage
  }
  Copy-Item -Recurse (Join-Path $Root "src"), (Join-Path $Root "web"), (Join-Path $Root "data_hub"),
    (Join-Path $Root "docs"), (Join-Path $Root "deployment") $Stage
  New-Item -ItemType Directory -Force -Path (Join-Path $Stage "scripts") | Out-Null
  Copy-Item (Join-Path $Root "scripts/preflight.py") (Join-Path $Stage "scripts")
} else {
  throw "PyInstaller is required for OPS_PACKAGE_MODE=$Mode"
}

foreach ($File in @("ops.yaml.example", "limits.yaml.example", "provider_training.yaml.example")) {
  $Target = Join-Path $Stage $File
  if (-not (Test-Path $Target)) {
    Copy-Item (Join-Path $Root $File) $Stage
  }
}

Copy-Item (Join-Path $Root "scripts/install.ps1") $Stage
Copy-Item (Join-Path $Root "scripts/uninstall.ps1") $Stage
Copy-Item (Join-Path $Root "scripts/README-package.txt") (Join-Path $Stage "README.txt")
Set-Content -Path (Join-Path $Stage "VERSION") -Value $Version -NoNewline

$Archive = Join-Path $Dist "$Name.zip"
if (Test-Path $Archive) { Remove-Item -Force $Archive }
Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $Archive
$Hash = (Get-FileHash -Algorithm SHA256 $Archive).Hash.ToLower()
"$Hash  $Name.zip" | Set-Content -Path (Join-Path $Dist "SHA256SUMS") -Encoding ascii

Write-Host "created $Archive"
Write-Host "created $(Join-Path $Dist 'SHA256SUMS')"
if ($Mode -ne "pyinstaller") {
  Write-Host "note: source archive; install.ps1 requires Python 3.12+ and network access."
}
