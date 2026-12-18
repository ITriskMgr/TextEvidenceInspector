# Installed-app smoke test for Windows: silent per-user install, frozen CLI, GUI self-test in both
# languages, upgrade (reinstall) and uninstall. Run as a standard user.
#   powershell -ExecutionPolicy Bypass -File packaging\windows\smoke.ps1 -Setup <path-to-setup.exe>
# Every step is checked: a non-zero exit code, a missing output or a self-test whose "passed" is not
# true stops the script with an error, so CI goes red on a real failure.
# This file is kept ASCII-only: Windows PowerShell 5.1 reads a script without a BOM in the ANSI code
# page, so accented names are built from code points instead of being written literally.
param([Parameter(Mandatory=$true)][string]$Setup, [string]$Evidence = "packaging\out\windows\smoke")
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $Evidence | Out-Null
$Evidence = (Resolve-Path $Evidence).Path
$App = Join-Path $env:LOCALAPPDATA "Programs\Text Evidence Inspector"
# PowerShell variable names ignore case, so the two letters need distinct names.
$eAcute = [char]0x00E9
$EAcuteCap = [char]0x00C9

function Invoke-Checked([string]$File, [string[]]$Arguments, [string]$Step) {
  $p = Start-Process -Wait -PassThru -FilePath $File -ArgumentList $Arguments
  if ($p.ExitCode -ne 0) { throw "$Step failed with exit code $($p.ExitCode)" }
}

function Assert-NativeSuccess([string]$Step) {
  if ($LASTEXITCODE -ne 0) { throw "$Step failed with exit code $LASTEXITCODE" }
}

function Read-Json([string]$Path, [string]$Step) {
  if (-not (Test-Path -LiteralPath $Path)) { throw "$Step produced no $Path" }
  try { return Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json }
  catch { throw "$Step produced invalid JSON in ${Path}: $_" }
}

# Install
Invoke-Checked $Setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/CURRENTUSER", "/LOG=`"$Evidence\install.log`"") "install"
if (-not (Test-Path "$App\TextEvidenceInspector.exe")) { throw "install: TextEvidenceInspector.exe missing" }
if (-not (Test-Path "$App\tei.exe")) { throw "install: tei.exe missing" }

# Frozen CLI on an accented path with spaces
$Dir = Join-Path $env:TEMP "${EAcuteCap}valuation dossier $eAcute"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$Text = Join-Path $Dir "texte marqu$eAcute.txt"
$Key = Join-Path $Dir "cl$eAcute.key"
$Html = Join-Path $Dir "rapport.html"
Copy-Item examples\marked.txt -Destination $Text
Copy-Item examples\example.key -Destination $Key

& "$App\tei.exe" $Text --key-file $Key | Out-File -Encoding utf8 "$Evidence\cli-marked.json"
Assert-NativeSuccess "tei (legacy JSON, key file)"
$cli = Read-Json "$Evidence\cli-marked.json" "tei (legacy JSON, key file)"
if ($null -eq $cli.text_sha256) { throw "tei (legacy JSON, key file): no text_sha256 in the report" }

& "$App\tei.exe" $Text --format html --lang fr-CA -o $Html --force
Assert-NativeSuccess "tei (HTML report, fr-CA)"
if (-not (Test-Path -LiteralPath $Html) -or (Get-Item -LiteralPath $Html).Length -eq 0) {
  throw "tei (HTML report, fr-CA): no report written"
}
Copy-Item -LiteralPath $Html -Destination "$Evidence\cli-report-fr-CA.html"

# GUI self-test in both languages
foreach ($l in @("en", "fr-CA")) {
  $Out = Join-Path $Evidence "selftest-$l"
  Remove-Item -Recurse -Force -LiteralPath $Out -ErrorAction SilentlyContinue   # never read a stale result
  $p = Start-Process -Wait -PassThru -FilePath "$App\TextEvidenceInspector.exe" -ArgumentList "--self-test", "`"$Out`"", "--lang", $l
  $result = Read-Json "$Out\selftest-result.json" "self-test ($l)"
  $failed = @($result.checks | Where-Object { -not $_.passed } | ForEach-Object { $_.check })
  Write-Host "self-test ($l): passed=$($result.passed), exit code $($p.ExitCode), $(@($result.checks).Count) checks"
  if ($result.passed -ne $true) { throw "self-test ($l) failed: $($failed -join ', ')" }
  if ($p.ExitCode -ne 0) { throw "self-test ($l) reported passed but exited with code $($p.ExitCode)" }
}

# Upgrade (reinstall over the existing install), then uninstall
Invoke-Checked $Setup @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/CURRENTUSER", "/LOG=`"$Evidence\upgrade.log`"") "upgrade"
if (-not (Test-Path "$App\TextEvidenceInspector.exe")) { throw "upgrade: TextEvidenceInspector.exe missing" }
Invoke-Checked "$App\unins000.exe" @("/VERYSILENT", "/SUPPRESSMSGBOXES") "uninstall"
# The uninstaller hands off to a temporary copy of itself and can return before the files are gone.
for ($i = 0; $i -lt 30 -and (Test-Path "$App\TextEvidenceInspector.exe"); $i++) { Start-Sleep -Seconds 1 }
if (Test-Path "$App\TextEvidenceInspector.exe") { throw "uninstall left files" }
Write-Host "smoke test passed; evidence in $Evidence"
