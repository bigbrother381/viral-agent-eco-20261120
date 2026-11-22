# Campagne VA-009 : suites lancees UNE PAR UNE, RAM libre avant/apres, sorties brutes conservees.
$py  = 'C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe'
$eco = 'C:\dev\viral-agent-eco-20261120'
$out = Join-Path $eco 'PREUVES\va009-20261120\tests'
function Get-FreeMio { [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024) }
$suites = @(
  @('01-pilotage',          'test_pilot.py'),
  @('02-finalisation',      'test_finalisation.py'),
  @('03-echecs',            'test_failures.py'),
  @('04-verrous',           "PREUVES\reprise-20261120\run_verrous_sans_test25.py $eco"),
  @('05-correction-VA001',  'test_correction_plafond.py'),
  @('06-mode-economique',   'test_mode_eco.py'),
  @('07-VA009-chemins',     'test_va009.py'),
  @('08-mutation-cadence',  "PREUVES\reprise-20261120\mutation_cadence.py $eco"),
  @('09-mutation-VA009',    "PREUVES\va009-20261120\mutation_va009.py $eco")
)
$resume = @()
foreach ($s in $suites) {
  $before = Get-FreeMio; $t0 = Get-Date
  Push-Location $eco
  try { $text = cmd /c "`"$py`" -IBS -X utf8 $($s[1]) 2>&1"; $code = $LASTEXITCODE } finally { Pop-Location }
  $after = Get-FreeMio
  $ran = ($text | Select-String '^Ran (\d+) tests' | ForEach-Object { $_.Matches[0].Groups[1].Value }) -join ''
  $head = "suite=$($s[0]) commande=$($s[1]) debut=$($t0.ToString('o')) exit=$code lances=$ran RAM_libre_avant=${before}Mio RAM_libre_apres=${after}Mio"
  @($head) + $text | Set-Content -Encoding utf8 (Join-Path $out "CAMPAGNE-$($s[0]).txt")
  $bad = ($text | Select-String ' \.\.\. (FAIL|ERROR)' | ForEach-Object { $_.Line }) -join ' | '
  $mut = ($text | Select-String 'MUTATION DETECTEE' | ForEach-Object { $_.Line }) -join ''
  $resume += "$head $mut $(if($bad -and -not $mut){'ECHECS: '+$bad})"
}
$resume | Set-Content -Encoding utf8 (Join-Path $out 'CAMPAGNE-RESUME.txt')
$resume
