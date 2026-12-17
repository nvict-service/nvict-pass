# Installeert het testpakket van NVict Pass (de Store-versie) op deze pc.
# Stap 1 (vraagt om beheerdersrechten): het testcertificaat vertrouwen. Stap 2: het pakket installeren.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cer = Join-Path $here 'NVictPass-test.cer'
$msix = Get-ChildItem (Join-Path $here '*-test.msix') | Select-Object -First 1
if (-not (Test-Path $cer) -or -not $msix) { Write-Host 'Het certificaat of het pakket staat niet in deze map.'; Read-Host 'Druk op Enter'; exit 1 }

Write-Host 'Het testcertificaat wordt vertrouwd (Windows vraagt om toestemming)...'
$import = "Import-Certificate -FilePath '$cer' -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null"
$p = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $import
if ($p.ExitCode -ne 0) { Write-Host 'Het certificaat is niet toegevoegd.'; Read-Host 'Druk op Enter'; exit 1 }

Write-Host 'Het pakket wordt geinstalleerd...'
try {
    Add-AppxPackage -Path $msix.FullName
    Write-Host 'Klaar. NVict Pass (Store-versie) staat in het menu Start.'
    Write-Host 'Na het testen: Verwijderen.bat haalt het pakket en het certificaat weer weg.'
} catch {
    Write-Host ('Installeren mislukt: ' + $_.Exception.Message)
}
Read-Host 'Druk op Enter om te sluiten'
