# Maakt een testversie van het Store-pakket die op een eigen pc te installeren is. Het pakket voor de Store
# (Output\NVictPass.msix, gemaakt door build.py) is niet ondertekend (dat doet de Store) en laat zich daarom niet
# installeren. Hier krijgt een kopie een handtekening met een wegwerpcertificaat; dat certificaat gaat mee, zodat
# Installeren.bat het op de test-pc kan vertrouwen. Uitkomst: Output\storetest\ (dubbelklik daar op Installeren.bat).
#   Dubbelklik op "Testpakket maken.bat", of:
#   powershell -ExecutionPolicy Bypass -File msix\sign-test.ps1
param(
    [string]$Msix = '',
    [string]$OutDir = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
# signtool: eerst de Windows SDK, anders de bouwhulpmiddelen van _nvict_build
$signtool = $null
$kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
if (Test-Path $kits) {
    $sdk = Get-ChildItem $kits -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'x64\signtool.exe') } |
        Sort-Object Name -Descending | Select-Object -First 1
    if ($sdk) { $signtool = Join-Path $sdk.FullName 'x64\signtool.exe' }
}
if (-not $signtool) {
    $tools = Join-Path (Split-Path -Parent $root) '_nvict_build\tools'
    $found = Get-ChildItem $tools -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -match '\\x64\\' } | Select-Object -First 1
    if ($found) { $signtool = $found.FullName }
}
if (-not $signtool) { throw 'signtool.exe niet gevonden (Windows SDK of _nvict_build\tools)' }

if (-not $Msix) { $Msix = Join-Path $root 'Output\NVictPass.msix' }
if (-not $OutDir) { $OutDir = Join-Path $root 'Output\storetest' }
if (-not (Test-Path $Msix)) { throw "Pakket niet gevonden: $Msix (draai eerst build.py)" }

# De uitgever staat in app_meta.yaml (msix_publisher: "CN=...")
$line = Get-Content (Join-Path $root 'app_meta.yaml') | Where-Object { $_ -match '^msix_publisher:' } | Select-Object -First 1
$publisher = ($line -replace '^msix_publisher:\s*', '').Trim().Trim('"')
if (-not $publisher) { throw 'msix_publisher ontbreekt in app_meta.yaml' }

New-Item $OutDir -ItemType Directory -Force | Out-Null
$target = Join-Path $OutDir ((Split-Path $Msix -Leaf) -replace '\.msix$', '-test.msix')
Copy-Item $Msix $target -Force

# Het onderwerp van het certificaat moet gelijk zijn aan de uitgever in het pakket
$cert = New-SelfSignedCertificate -Type Custom -Subject $publisher -KeyUsage DigitalSignature `
    -FriendlyName 'NVict Pass testpakket' -CertStoreLocation 'Cert:\CurrentUser\My' -NotAfter (Get-Date).AddMonths(6) `
    -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}')
try {
    Export-Certificate -Cert $cert -FilePath (Join-Path $OutDir 'NVictPass-test.cer') | Out-Null
    & $signtool sign /fd SHA256 /sha1 $cert.Thumbprint $target
    if ($LASTEXITCODE -ne 0) { throw 'signtool sign mislukt' }
} finally {
    # De geheime sleutel wordt niet bewaard: elk testpakket heeft een eigen certificaat
    Remove-Item ("Cert:\CurrentUser\My\" + $cert.Thumbprint) -Force
}
Copy-Item (Join-Path $PSScriptRoot 'test\*') $OutDir -Force
Write-Host "Opgeslagen: $target"
