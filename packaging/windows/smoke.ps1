# Installed-app smoke test for Windows: silent per-user install, frozen CLI, GUI self-test in both
# languages, upgrade (reinstall) and uninstall. Run as a standard user.
#   powershell -ExecutionPolicy Bypass -File packaging\windows\smoke.ps1 -Setup <path-to-setup.exe>
param([Parameter(Mandatory=$true)][string]$Setup, [string]$Evidence = "packaging\out\windows\smoke")
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $Evidence | Out-Null
$App = Join-Path $env:LOCALAPPDATA "Programs\Text Evidence Inspector"
Start-Process -Wait -FilePath $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/CURRENTUSER", "/LOG=$Evidence\install.log"
if (-not (Test-Path "$App\TextEvidenceInspector.exe")) { throw "not installed" }
# Accented path with spaces
$Dir = Join-Path $env:TEMP "Évaluation dossier é"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Copy-Item examples\marked.txt "$Dir\texte marqué.txt"
Copy-Item examples\example.key "$Dir\clé.key"
& "$App\tei.exe" "$Dir\texte marqué.txt" --key-file "$Dir\clé.key" | Out-File -Encoding utf8 "$Evidence\cli-marked.json"
& "$App\tei.exe" "$Dir\texte marqué.txt" --format html --lang fr-CA -o "$Dir\rapport.html" --force
foreach ($l in @("en", "fr-CA")) {
  Start-Process -Wait -FilePath "$App\TextEvidenceInspector.exe" -ArgumentList "--self-test", "`"$Evidence\selftest-$l`"", "--lang", $l
  Get-Content "$Evidence\selftest-$l\selftest-result.json" | Select-String '"passed"' | Select-Object -First 1
}
Start-Process -Wait -FilePath $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/CURRENTUSER", "/LOG=$Evidence\upgrade.log"
Start-Process -Wait -FilePath "$App\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES"
if (Test-Path "$App\TextEvidenceInspector.exe") { throw "uninstall left files" }
Write-Host "smoke test complete; evidence in $Evidence"
