# État APRÈS la partie B (même format que PREUVES\a2e-3-20261121\etat\*-apres.txt) : SHA et inventaires seulement,
# aucune lecture du contenu des données de sécurité.
$eco = 'C:\dev\viral-agent-eco-20261120'; $out = Join-Path $eco 'PREUVES\a2e-4-20261121\etat'
New-Item -ItemType Directory -Force $out | Out-Null
$cl = Join-Path $eco 'essais\console-locale'
$af = Get-ChildItem -File (Join-Path $cl 'approved-frames') | Sort-Object Name
# méthode de la partie A : empreintes en MAJUSCULES concaténées ; LOCALAPPDATA\ViralAgent compté récursivement
$comb = ($af | ForEach-Object { (Get-FileHash $_.FullName -Algorithm SHA256).Hash }) -join ''
$combSha = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::ASCII.GetBytes($comb))).Replace('-','').ToLower()
function Desc($p, $rec) { $i = Get-Item -Force $p; $n = @(Get-ChildItem -Force -Recurse:$rec $p).Count; "$n element(s) ; cree $($i.CreationTime.ToString('s')) ; modifie $($i.LastWriteTime.ToString('s'))" }
@(
 "console-locale SHA : $((Get-FileHash (Join-Path $cl 'simulation.sqlite') -Algorithm SHA256).Hash.ToLower())",
 "console-locale contenu (noms) : $((Get-ChildItem -Force $cl | Sort-Object Name | ForEach-Object Name) -join ', ')",
 "approved-frames : $($af.Count) fichiers ; SHA combine : $combSha",
 "MANIFESTE.json : $((Get-FileHash (Join-Path $eco 'MANIFESTE.json') -Algorithm SHA256).Hash.ToLower())",
 "config\ : $(Desc (Join-Path $eco 'config') $false)",
 "LOCALAPPDATA\ViralAgent : $(Desc (Join-Path $env:LOCALAPPDATA 'ViralAgent') $true)"
) | Set-Content -Encoding utf8 (Join-Path $out 'donnees-reelles-apres.txt')
Get-ChildItem -Force -File (Join-Path $cl 'd894548ba66a43dba76027caabf70fdf') | Sort-Object Name | ForEach-Object {
  "$((Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower())  $($_.Length)  $($_.LastWriteTime.ToString('s'))  $($_.Name)" } |
  Set-Content -Encoding utf8 (Join-Path $out 'dossier-preuve-d894548-apres.txt')
Get-ChildItem -Recurse -File -Filter *.mp4 $eco | Sort-Object FullName | ForEach-Object {
  "$((Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower())  $($_.Length)  $($_.FullName.Substring($eco.Length + 1))" } |
  Set-Content -Encoding utf8 (Join-Path $out 'mp4-apres.txt')
Get-ChildItem -File $eco | Sort-Object Name | ForEach-Object {
  "$((Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower())  $($_.Length)  $($_.Name)" } |
  Set-Content -Encoding utf8 (Join-Path $out 'empreintes-racine-apres.txt')
"real_render_enabled (cle seule, valeur) : " + ((Get-Content -Raw (Join-Path $eco 'eco_config.json') -ErrorAction SilentlyContinue | ConvertFrom-Json).real_render_enabled) |
  Set-Content -Encoding utf8 (Join-Path $out 'indicateur-apres.txt')
Get-Content (Join-Path $out 'donnees-reelles-apres.txt')
