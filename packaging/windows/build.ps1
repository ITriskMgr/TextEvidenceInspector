# Build, test and package Text Evidence Inspector for Windows x64.
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
# Requirements: Python 3.12 x64 from python.org (with Tcl/Tk), Inno Setup 6 (ISCC.exe on PATH or default location).
# Optional signing: $env:TEI_SIGN_CERT_SHA1 (certificate thumbprint in the user store) and signtool on PATH.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\..")
$Root = Get-Location
$Out = Join-Path $Root "packaging\out\windows"
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$Python = if ($env:PYTHON) { $env:PYTHON } else { "py -3.12" }

$Venv = Join-Path $Root "packaging\out\venv-windows"
if (-not (Test-Path "$Venv\Scripts\python.exe")) { Invoke-Expression "$Python -m venv `"$Venv`"" }
$Py = "$Venv\Scripts\python.exe"
& $Py -m pip install --quiet -r packaging\requirements-build.txt
& $Py -c "import tkinter; assert tkinter.TkVersion >= 8.6"
$Version = & $Py -c "import textevidence; print(textevidence.APP_VERSION)"

Write-Host "== tests"
& $Py -m unittest
if ($LASTEXITCODE -ne 0) { throw "tests failed" }

Write-Host "== pyinstaller"
& $Py -m PyInstaller --noconfirm --clean --distpath "$Out\dist" --workpath "$Out\build" packaging\TextEvidenceInspector.spec
if ($LASTEXITCODE -ne 0) { throw "pyinstaller failed" }
$Dist = "$Out\dist\TextEvidenceInspector"

$Signed = $false
if ($env:TEI_SIGN_CERT_SHA1) {
  Write-Host "== signtool (executables)"
  signtool sign /sha1 $env:TEI_SIGN_CERT_SHA1 /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 "$Dist\TextEvidenceInspector.exe" "$Dist\tei.exe"
  $Signed = $true
}

Write-Host "== inno setup"
$Iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $Iscc) { $Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $Iscc "/DAppVersion=$Version" "/DSourceDir=$Dist" packaging\windows\installer.iss
if ($LASTEXITCODE -ne 0) { throw "ISCC failed" }
$Setup = "$Out\TextEvidenceInspector-$Version-windows-x64-setup.exe"
if ($Signed) {
  signtool sign /sha1 $env:TEI_SIGN_CERT_SHA1 /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $Setup
  signtool verify /pa /v $Setup
}

Write-Host "== checksums and manifest"
$Hash = (Get-FileHash -Algorithm SHA256 $Setup).Hash.ToLower()
"$Hash  $(Split-Path $Setup -Leaf)" | Out-File -Encoding ascii "$Out\SHA256SUMS"
$Manifest = [ordered]@{
  artifact = (Split-Path $Setup -Leaf); sha256 = $Hash; bytes = (Get-Item $Setup).Length; version = $Version
  architecture = $env:PROCESSOR_ARCHITECTURE; git_commit = (git rev-parse HEAD)
  built_at = (Get-Date -Format o); windows = [System.Environment]::OSVersion.VersionString
  python = (& $Py -c "import platform; print(platform.python_version())")
  pyinstaller = (& $Py -c "import PyInstaller; print(PyInstaller.__version__)")
  signed_authenticode = $Signed
}
$Manifest | ConvertTo-Json | Out-File -Encoding utf8 "$Out\manifest.json"
Get-Content "$Out\manifest.json"
