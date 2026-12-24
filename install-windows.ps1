# TouchDeck fuer Windows installieren oder aktualisieren - ohne SmartScreen-Warnung.
# Aufruf in PowerShell:
#   irm https://raw.githubusercontent.com/kryptostar10-source/touchdeck/main/install-windows.ps1 | iex
# Laedt die neueste Version aus den GitHub-Releases dieses Projekts, prueft die Pruefsumme (SHA-256),
# installiert nur fuer deinen Benutzer (kein Administrator noetig) und legt TouchDeck ins Startmenue
# und auf den Desktop. TouchDeck enthaelt kein eigenes Programm (.exe): gestartet wird das von der
# Python Software Foundation signierte pythonw.exe (wird hier geprueft) mit dem lesbaren touchdeck.py.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$repo = 'kryptostar10-source/touchdeck'
function Say($t) { Write-Host "> $t" -ForegroundColor Green }
function Fail($t) { Write-Host "x $t" -ForegroundColor Red; throw $t }

if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') {
  Fail 'Die fertige App gibt es fuer 64-Bit-Windows (x64).'
}

Say 'Suche die neueste TouchDeck-Version ...'
$rel = Invoke-RestMethod -UseBasicParsing -Headers @{ 'User-Agent' = 'touchdeck-installer' } "https://api.github.com/repos/$repo/releases/latest"
$asset = $rel.assets | Where-Object { $_.name -eq 'TouchDeck-windows-x64.zip' } | Select-Object -First 1
$sums = $rel.assets | Where-Object { $_.name -eq 'SHA256SUMS.txt' } | Select-Object -First 1
if (-not $asset) { Fail 'Im Release fehlt TouchDeck-windows-x64.zip.' }
if (-not $sums) { Fail 'Pruefsummen-Datei fehlt - Abbruch.' }

$tmp = Join-Path $env:TEMP ("touchdeck-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
  $zip = Join-Path $tmp $asset.name
  Say ("Lade TouchDeck " + $rel.tag_name.TrimStart('v') + ' (etwa 150 MB) ...')
  Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile $zip
  $sumText = (Invoke-WebRequest -UseBasicParsing -Uri $sums.browser_download_url).Content
  if ($sumText -is [byte[]]) { $sumText = [Text.Encoding]::UTF8.GetString($sumText) }
  $want = ($sumText -split "`n" | Where-Object { $_ -match ('[\s\*]' + [regex]::Escape($asset.name) + '\s*$') } |
           ForEach-Object { ($_ -split '\s+')[0] } | Select-Object -First 1)
  $have = (Get-FileHash -Algorithm SHA256 $zip).Hash
  if (-not $want -or $want.ToLower() -ne $have.ToLower()) { Fail 'Pruefsumme stimmt nicht - die Datei wurde NICHT installiert.' }
  Say 'Pruefsumme stimmt.'

  $dir = Join-Path $env:LOCALAPPDATA 'Programs\TouchDeck'
  # laufendes TouchDeck beenden (nur das aus diesem Ordner)
  Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($dir, [StringComparison]::OrdinalIgnoreCase) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Start-Sleep -Seconds 1

  Say 'Entpacke ...'
  $unpack = Join-Path $tmp 'neu'
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  [System.IO.Compression.ZipFile]::ExtractToDirectory($zip, $unpack)
  $pyw = Join-Path $unpack 'TouchDeck\python\pythonw.exe'
  if (-not (Test-Path $pyw)) { Fail 'Im Download fehlt python\pythonw.exe.' }
  $sig = $null
  try { $sig = Get-AuthenticodeSignature -LiteralPath $pyw } catch { $sig = $null }
  if ($null -eq $sig) {
    Write-Host '! Die Signatur liess sich hier nicht pruefen (die Pruefsumme stimmt aber).' -ForegroundColor Yellow
  } elseif ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notlike '*Python Software Foundation*') {
    Fail 'pythonw.exe ist nicht von der Python Software Foundation signiert - NICHT installiert.'
  } else {
    Say 'Signatur von python.org stimmt.'
  }
  if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
  New-Item -ItemType Directory -Path (Split-Path $dir) -Force | Out-Null
  Move-Item -Path (Join-Path $unpack 'TouchDeck') -Destination $dir

  $target = Join-Path $dir 'python\pythonw.exe'
  $script = Join-Path $dir 'app\touchdeck.py'
  $shell = New-Object -ComObject WScript.Shell
  foreach ($place in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
    if (-not $place) { continue }
    $lnk = $shell.CreateShortcut((Join-Path $place 'TouchDeck.lnk'))
    $lnk.TargetPath = $target
    $lnk.Arguments = '"' + $script + '"'
    $lnk.WorkingDirectory = (Join-Path $dir 'app')
    $lnk.IconLocation = (Join-Path $dir 'app\touchdeck.ico')
    $lnk.Description = 'TouchDeck'
    $lnk.Save()
  }
  Say 'Fertig: TouchDeck ist im Startmenue und auf dem Desktop und startet jetzt.'
  Say 'Fragt die Windows-Firewall nach dem Netzwerk: "Private Netzwerke" erlauben (fuer die Einrichtung im Browser).'
  Start-Process -FilePath $target -ArgumentList ('"' + $script + '"') -WorkingDirectory (Join-Path $dir 'app')
} finally {
  Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
