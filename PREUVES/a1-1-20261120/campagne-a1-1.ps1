param([Parameter(Mandatory)][string]$Tag, [switch]$WithA1)
# Campagne A1 : suites lancees UNE PAR UNE, RAM libre avant/apres, sorties brutes conservees.
$py  = 'C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe'
$eco = 'C:\dev\viral-agent-eco-20261120'
$out = Join-Path $eco "PREUVES\a1-1-20261120\tests\$Tag"
New-Item -ItemType Directory -Force $out | Out-Null
function Get-FreeMio { [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024) }
$suites = @(
  @('01-pilotage','test_pilot.py'), @('02-finalisation','test_finalisation.py'), @('03-echecs','test_failures.py'),
  @('04-verrous-sans-test25',"PREUVES\reprise-20261120\run_verrous_sans_test25.py $eco"),
  @('05-correction-VA001','test_correction_plafond.py'), @('06-mode-economique','test_mode_eco.py'),
  @('07-VA009','test_va009.py'), @('08-E1-pause','test_e1_pause.py')
)
if ($WithA1) { $suites += ,@('09-A1-autorisation','test_a1_auth.py'); $suites += ,@('10-A1-1-durcissement','test_a1_1.py') }
$resume = @()
foreach ($s in $suites) {
  $before = Get-FreeMio; $t0 = Get-Date
  Push-Location $eco
  try { $text = cmd /c "`"$py`" -IBS -X utf8 $($s[1]) 2>&1"; $code = $LASTEXITCODE } finally { Pop-Location }
  $after = Get-FreeMio
  $ran = ($text | Select-String '^Ran (\d+) tests' | ForEach-Object { $_.Matches[0].Groups[1].Value }) -join ''
  $fail = @($text | Select-String ' \.\.\. (FAIL|ERROR)').Count
  $skip = @($text | Select-String ' \.\.\. skipped').Count
  $head = "suite=$($s[0]) exit=$code lances=$ran echoues=$fail ignores=$skip RAM_libre_avant=${before}Mio RAM_libre_apres=${after}Mio debut=$($t0.ToString('s'))"
  @($head) + $text | Set-Content -Encoding utf8 (Join-Path $out "$($s[0]).txt")
  $resume += $head
}
$resume | Set-Content -Encoding utf8 (Join-Path $out 'RESUME.txt')
$resume


