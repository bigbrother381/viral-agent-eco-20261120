param([Parameter(Mandatory)][string]$Suite, [string]$Tag = '')
# Lance UNE suite dans la copie isolee, journalise la sortie brute et la RAM libre avant/apres.
$py  = 'C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe'
$eco = 'C:\dev\viral-agent-eco-20261120'
$out = Join-Path $eco 'PREUVES\tests'
New-Item -ItemType Directory -Force $out | Out-Null
function Get-FreeMio { [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024) }
$name = [IO.Path]::GetFileNameWithoutExtension($Suite) + $Tag
$log  = Join-Path $out "$name.txt"
$before = Get-FreeMio
$t0 = Get-Date
Push-Location $eco
try { $text = cmd /c "`"$py`" -IBS -X utf8 $Suite 2>&1"; $code = $LASTEXITCODE } finally { Pop-Location }
$after = Get-FreeMio
$head = "suite=$Suite  debut=$($t0.ToString('o'))  exit=$code  RAM_libre_avant=${before}Mio  RAM_libre_apres=${after}Mio"
@($head) + $text | Set-Content -Encoding utf8 $log
$head
$text | Select-String -Pattern ' \.\.\. (FAIL|ERROR|skipped)|^Ran |^OK|^FAILED' | ForEach-Object { $_.Line }
