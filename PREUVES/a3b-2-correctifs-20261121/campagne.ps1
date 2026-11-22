param([Parameter(Mandatory)][string]$Tag)
# Campagne A3b-2-CORRECTIFS (22 suites) (verrous COMPLETS, test_25 inclus) : suites lancees UNE PAR UNE, duree et RAM libre avant/apres, sorties brutes conservees. test_25 lance (A2d).
$py  = 'C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe'
$eco = 'C:\dev\viral-agent-eco-20261120'
$out = Join-Path $eco "PREUVES\a3b-2-correctifs-20261121\$Tag"
New-Item -ItemType Directory -Force $out | Out-Null
function Get-FreeMio { [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024) }
$suites = @(
  @('01-pilotage','test_pilot.py'), @('02-finalisation','test_finalisation.py'), @('03-echecs','test_failures.py'),
  @('04-verrous-complets-avec-test25','test_quiz_guards.py'),
  @('05-correction-VA001','test_correction_plafond.py'), @('06-mode-economique','test_mode_eco.py'),
  @('07-VA009','test_va009.py'), @('08-E1-pause','test_e1_pause.py'),
  @('09-A1-autorisation','test_a1_auth.py'), @('10-A1-1-durcissement','test_a1_1.py'), @('11-A1-2b-reprise','test_a1_2b.py'), @('12-A1-2c1-corrections','test_a1_2c1.py'), @('13-A1-2c2-ancres-reelles','test_a1_2c2.py'), @('14-A1-2c3-cache-ancre-C','test_a1_2c3.py'), @('15-A2b-security-status','test_a2b.py'), @('16-A2e2-lanceur-rendu','test_a2e2.py'), @('17-A2e3-eco-performance','test_a2e3.py'), @('18-tableau-de-bord','test_tableau_de_bord.py'), @('19-A2e4-zero-attente','test_a2e4.py'), @('20-A2e5b-validation-1088','test_a2e5b.py'), @('21-A3b2-studio-pin','test_a3b2.py'), @('22-A3b2-correctifs','test_a3b2_correctifs.py')
)
$resume = @()
foreach ($s in $suites) {
  $before = Get-FreeMio; $t0 = Get-Date
  Push-Location $eco
  try { $text = cmd /c "`"$py`" -IBS -X utf8 $($s[1]) 2>&1"; $code = $LASTEXITCODE } finally { Pop-Location }
  $after = Get-FreeMio; $dur = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
  $ran = ($text | Select-String '^Ran (\d+) tests' | ForEach-Object { $_.Matches[0].Groups[1].Value }) -join ''
  $fail = @($text | Select-String ' \.\.\. (FAIL|ERROR)').Count
  $skip = @($text | Select-String ' \.\.\. skipped').Count
  $head = "suite=$($s[0]) exit=$code lances=$ran echoues=$fail ignores=$skip duree=${dur}s RAM_libre_avant=${before}Mio RAM_libre_apres=${after}Mio debut=$($t0.ToString('s'))"
  @($head) + $text | Set-Content -Encoding utf8 (Join-Path $out "$($s[0]).txt")
  $resume += $head
}
$resume | Set-Content -Encoding utf8 (Join-Path $out 'RESUME.txt')
$resume
