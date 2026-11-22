# VIRAL AGENT V1 — A2e-3 « ÉCO PERFORMANCE ÉQUILIBRÉE » — rapport de la PARTIE A (21/11/2026)

Décideur : Billel (feu vert A2e-3 + tableau de bord, exécution autonome) · Exécutant : Claude Code
Copie : `C:\dev\viral-agent-eco-20261120` · Preuves : `PREUVES\a2e-3-20261121\` · Référence : A2e-2-RAPPORT.md `9201d575…664d` (vérifié)

**AUCUN rendu réel, AUCUNE publication, AUCUNE ouverture réseau. render_once.py, l'encodeur, Pilotage-A1 et
configure_pin.py jamais lancés sur la configuration réelle. Aucun accès au PIN, au code de secours ni au contenu des
données de sécurité. Dossier de preuve d894548… INTACT. real_render_enabled = false. Aucun commit ni push.**

## 0. Phase 0
- Référence A2e-2 conforme ; real_render_enabled = false.
- Écarts depuis A2e-2, tous issus du premier essai réel de Billel (21/11 ~04:04) : `eco_config.json` réécrit par la
  remise à false (valeurs false/false) ; journal console-locale `0dd44fe6…` → `a7f4c20c…` ; dossier
  `d894548ba66a43dba76027caabf70fdf` : `encoding-cc14012f….mp4` (168 120 o, `1e678d51…`), `one-shot-trial` (0 o),
  `stop.signal` (0 o) — inventaire et SHA seulement (`etat\dossier-preuve-d894548-avant.txt`). Aucune anomalie.

## 1. Phase 1 — inventaire, anti-rejeu, cause
### 1.1 Points de contrôle des ressources (avant modification)
| Endroit | Phase | Métrique / fréquence | Réaction |
|---|---|---|---|
| `policy.json` + `adaptive.policy()` | — | seuils : RAM 1 Gio, CPU 85 %, disque 90 % d'activité, réserve 5 Gio, reprise 1,25 Gio / 60 s / 120 s, délai 7 200 s | valeurs plus basses refusées par le validateur |
| `adaptive.checked()` | toutes | RAM, CPU, activité disque, espace, autre encodeur, télémétrie | `ResourcePause` (un seul message « busy CPU or disk » pour CPU ET disque) |
| `Engine.observe` / `reserve` / `inspect_h264` / contrôle juste avant le lancement dans `_run_one` / `quiz_guards.consume_once` | avant lancement | `checked` à chaque appel | refus, PAUSE du cycle, aucune admission |
| `Engine.observe` (reprise) | après PAUSE | RAM ≥ 1,25 Gio, CPU ≤ 70 %, disque ≤ 75 % stables 60 s et ≥ 120 s après la pause | phase REPRISE |
| `_run_one` boucle de surveillance | **encodage** | `checked` toutes les 0,15 s | `ResourcePause` → arbre de l'encodeur annulé (`stop.signal`), tentative INTERRUPTED, vidéo RETRY |
| `_run_one` `checkpoint_output` | encodage (avant la validation) | `checked` | idem |
| `encode-block-puzzle.py` `real_entry` | **encodage** | son PROPRE `WindowsMeter` ; `checked` 2 fois par image (+4 hors boucle) | `ResourcePause` NON rattrapée → sortie 1 → `UNCLASSIFIED_EXIT` (catégorie SÉCURITÉ → STOP global) |
| `windows_meter.WindowsMeter` | — | mesure toutes les 0,8 s ; CPU = `GetSystemTimes` (tout le PC) ; disque = `\PhysicalDisk(*)\% Idle Time` de C: ; lecture = MAX du lot pour CPU et disque | — |
| `render_once.py` | avant lancement | `observe` toutes les 1 s, abandon à 10 min | refus affiché (cause brute) |
| `cadence_admit` / `cadence_check` | admission | `min_start_interval_seconds` | « start cadence » |

### 1.2 Anti-rejeu et autorisation (démontré dans le code) — indépendants du délai
`real_auth.issue` délivre UN jeton (empreinte seule en base) lié à tentative, cycle, manifeste, époque, instance,
réglages, lot de taille 1, valable 120 s sur horloge monotone ; `real_auth.consume` vérifie les contrôles nommés
(`state` = ISSUED, `fresh`, `attempt`, `cycle`, `manifest`, `settings`, `epoch`, `batch`, `pin_not_locked`,
`pin_store`, `anchors`) puis `_mark_consumed` (`UPDATE … WHERE state='ISSUED'`, exactement 1 ligne) DANS la
transaction d'admission ; `quiz_admission` a la tentative pour clé primaire. `cadence_check` est un contrôle séparé.
Aucun de ces mécanismes ne lit `min_start_interval_seconds` ⇒ passer de 7 200 s à 300 s **n'affaiblit pas**
l'anti-rejeu (prouvé par le test `Replay.test_a01` et la mutation « usage unique supprimé »). Pas de STOP.

### 1.3 Cause probable du refus du 21/11
Le message « ResourcePause : busy CPU or disk » est remonté du **moteur** (s'il était venu de l'encodeur, il aurait
été une sortie 1 → `UNCLASSIFIED_EXIT`, pas une `ResourcePause`) : boucle de surveillance de `_run_one`
(0,15 s), ~3,4 s après le début, alors que l'encodeur écrivait déjà (`encoding-….mp4` de 168 120 o). L'ancien message
ne distinguait pas CPU et disque, et la mesure prenait le MAXIMUM du lot : **le code ne permet pas de trancher**.
Les deux sont plausibles : l'encodage H.264 logiciel charge fortement le processeur (≥ 85 %), et l'écriture du MP4
sur un disque dur avec cache Optane peut porter l'activité de C: ≥ 90 %. Dans les deux cas, c'est la charge du rendu
lui-même. Désormais aucune des deux n'arrête l'encodage, et chaque refus nomme sa cause et ses valeurs.

## 2. Phase 2 — nouveaux réglages (décision de Billel)
| Réglage | Avant | Après |
|---|---|---|
| RAM, avant lancement | refus < 1 024 Mio | refus < **768 Mio** (`ram_floor_bytes`) |
| Reprise après PAUSE | ≥ 1,25 Gio stables 60 s, ≥ 120 s après la pause | ≥ **768 Mio** stables **15 s**, ≥ 120 s après la pause (`retry_seconds` inchangé) |
| CPU, avant lancement | refus ≥ 85 % (maximum du lot) | refus ≥ **95 %** sur une **fenêtre stable** : minimum des 5 dernières mesures (≈ 4 s) — un pic isolé ne suffit pas |
| CPU, reprise | ≤ 70 % | ≤ 90 % (`resume_cpu_percent` ; valeur choisie par Claude Code, non fixée par la mission) |
| Activité disque | refus ≥ 90 % ; reprise ≤ 75 % | **aucun refus** (clés `disk_busy_limit` et `resume_disk_busy_percent` supprimées) |
| Espace libre, avant lancement | 5 Gio + prévision + pic | **1 Gio** + prévision (64 Mio) + pic (128 Mio) |
| Autre encodeur | refus | inchangé |
| CPU pendant l'encodage | arrêt ≥ 85 % | **aucun arrêt** |
| Activité disque pendant l'encodage | arrêt ≥ 90 % | **aucun arrêt** |
| RAM pendant l'encodage | arrêt < 1 024 Mio | arrêt < **300 Mio** (`ram_critical_bytes`, PROVISOIRE ; validateur : jamais < 300 Mio) |
| Espace pendant l'encodage | arrêt si < 5 Gio + … | arrêt si < **1 Gio** (réserve entamée) ; erreur d'écriture : arrêt (classement inchangé) |
| Échec d'allocation dans l'encodeur | trace Python, sortie 1 (SÉCURITÉ) | arrêt propre, cause écrite, sortie 70 (`ENCODER_EXIT`, technique) |
| Délai entre tentatives | 7 200 s | **300 s** (validateur : minimum 300) |
| STOP, stop.signal, PIN, autorisation 120 s, anti-rejeu, réarmement, ancres, tickets VA-014, 16 images, remise à false, A2a, volumes (cycle_max, day_max, stages, cycles_per_day, hours_between_cycles) | — | **inchangés** |

**Diagnostics** : `checked(p, s, now, phase)` donne la cause, la phase et les valeurs, par exemple
« RAM 700 Mio < 768 Mio (avant lancement) », « RAM 250 Mio < 300 Mio (encodage) », « CPU 96 % >= 95 % (avant lancement) »,
« espace disque … < réserve … (encodage) », « autre encodeur actif (1) (…) », « télémétrie indisponible / invalide ou
périmée (…) ». Ils sont journalisés (événement PAUSE, `render_attempt.reason`). L'encodeur écrit `resource-stop.json`
(cause et valeurs, sans secret) ; `render_once` l'affiche. Un rendu réussi affiche et journalise
(`ENCODING_RAM_MIN`) la RAM minimale mesurée pendant l'encodage. Rien n'a été ajouté : ni température, ni dépendance,
ni nouvelle couche de protection.

## 3. Fichiers (SHA-256 avant → après ; diffs complets : `diffs\` et annexe)
```
policy.json              avant=756ac1c07ea2adc223090407b1bb57f803e847f69d3d0e0a256c41802d15fa47 apres=d075cc8b9b4b3c73586afdc522e51383ba4c5939ea006641b81175c517ca68cd +8 -9
adaptive.py              avant=76b8c99bec9f3a0513c96ea958504b2e685a02a195705b90fea66fa73ccf1ea4 apres=caba81767938e2516417a80f7b0b1183e7bca65f7df9acb5372c179d4d88ca09 +46 -20
windows_meter.py         avant=c3fbbe14a49e77d0811f2465b941438eebf8a1a3d04ce6ac7101cfbf55acf6f0 apres=32b180b5f7fa40fa42f255fd2cfa3f77dcf1302ba8e8f9105f625b8c08441345 +23 -7
encode-block-puzzle.py   avant=fa8c5dc5135df7e96aea559f2d3d146f9e34fd8b992171fd496c3fba4bc4969e apres=93f7eaf47320d14af6a49c6b7c4dfbaacf2a025fa6d031fbf979259bf5c11a7d +34 -3
render_once.py           avant=98d1ea709dad2f5cb8a3951b69b40078b6026f7f194c9dbbdc9ae1dad5c8d727 apres=b9ed820f60e4f5cdbf67510dd6e0a5d7979cf2b7686d445200c1c4dd2e718292 +19 -0
REGLES-VIRAL-AGENT.md    avant=9bb733e2e790d3523d31c839edf9c23034db6e4c1eff95f3277eb8605a169a87 apres=6c9198b96ddfc104178de80df5fd5fbf587a2a63cb4928680011d61dd7807eea +7 -2
test_pilot.py            avant=a09a1cc2369612ca04224d5905baff39e2492d91f799ecb5b458460242ac5656 apres=c45751d1bef799a06a027e27fa2291cbc4023380636ababa39b68e3c0896ecd9 +6 -5
test_finalisation.py     avant=e9d1671cc1a6b17b5cce0ae2f6fe83aa2fc8bb12fadbe96a9e7ce0a4813dcff3 apres=cd193b8aa81ca6dbaf00fc274c23573d8e120eaea6de5b4619bbbfc8495bb44c +1 -1
test_failures.py         avant=d94995e93c07e0d7da2d5a0001bd9a8d0fc08cf7567d49782a3fe2c0c9f5a572 apres=0f4138807a724cda6daf3b7fcd028311272e3cfa94146f43dfdc319d3b170168 +2 -2
test_quiz_guards.py      avant=1d93aa835bcf4555a44d0888f5b66a6d242bfee4e0a7a7ab250f4dfef8e7da5d apres=8e720290d0880d68f1e4886b17b0a120448c612066379329d299ff43e71d998a +1 -1
test_a1_auth.py          avant=19c4b565208deb089f5222f2bc293672f3b4a36d71ebf449cbb2871078954a54 apres=76c2d53cf509e6a51ea6b467e93f15da2da971c38d4bf23b00223379ebbffc30 +2 -2
test_va009.py            avant=40765a0e37a6deee744c396b6ab821395df6a2271241bafe12b1c8ca67549dff apres=020e00d3b131b0dd431e448a71a7589c823c727849184be5d39ffc2ed5e22b9c +2 -2
test_mode_eco.py         avant=6e7c6183707b59e37c3ccfa7a6174389a38b915e9ab073245bb712602091188f apres=7d7ac49a6cb85d91cc50511097be11886af6c1b9d2e498fc1253f6b7368bff98 +23 -23
test_e1_pause.py         avant=983ea5f70fb1590674a1e5c64ed5f4c45e62c894f72849e55a22dcb500204ab9 apres=8b23809d57b6ec1a8bd09660f2287e883b3597418f5a12eea7499416385891f3 +5 -5
test_a2e3.py             avant=(nouveau) apres=3249c40cce35792ca909e3a43cc69a77c87ea4bdada8094b8f05723b8bbf0eea +268 -0
```
Tests adaptés : UNIQUEMENT ceux qui codaient les anciennes valeurs (RAM « 1 Gio − 1 », reprise 1,25 Gio / 60 s, 2 h,
anciens messages « 1 024 » et « indisponibles », un sous-test « activité disque 90 % refusée » retiré car la décision de
Billel supprime ce refus). Aucun test de sécurité modifié. Script vérifiant chaque remplacement : `adapter_tests.py`.
Inventaire : 14 modifiés, 1 créé, 0 disparu, 0 dans console-locale. Inchangés (SHA) : real_auth, anchors, recovery,
quiz_guards, h264_native, worker_tree, pilot, pipe_controller, eventlog_anchor, security_status, production_failures,
Pilotage-A1.exe.

## 4. Tests (`tests\apres-A2e-3\`, une suite à la fois)
**287/287 réussis** (267 + 20), 0 échoué, 0 ignoré ; « verrous » complets 26/26, **test_25 inclus**. RAM libre pendant la
campagne : 190–513 Mio.
`test_a2e3.py` (20 tests) : nouvelles valeurs et validateur (k01) ; CPU 85 / 95 / 100 et fenêtre stable (c01, c02) ;
disque 100 % jamais refusé (c03) ; RAM 900 admis / 700 refusé / 400 continue / 250 arrêt (c04, e01) ; réserve disque
avant/pendant (c05, e02, n02) ; autre encodeur et télémétrie inchangés (c06) ; encodage synthétique réel : CPU 100 %,
disque 100 % et RAM 400 Mio sans arrêt, puis RAM 250 Mio → arrêt propre, vidéo RETRY, cause journalisée (e01) ; RAM
minimale enregistrée (e03) ; délai 4 min refusé / 5 min admis / recul d'horloge détecté (e04) ; encodeur :
point de contrôle, MemoryError et E_OUTOFMEMORY → sortie 70 + cause, aucun trial.mp4 ; erreur d'écriture → arrêt avec
le même classement (n01–n05) ; jeton rejoué refusé même après 5 min (a01) ; lanceur : cause précise affichée,
RAM minimale affichée, indicateur remis à false (l01–l03).
Essais intermédiaires conservés : `essai-1-apres-modifs\` (31 tests codant les anciennes valeurs, analysés un par un),
`essai-2-tests-adaptes\`, `essai-1/2/3-test_a2e3.txt` (e04 : plafond du cycle, puis historique de durée).

**Mutations** (`tests\mutations-A2e3.txt`) — **5/5** : arrêt CPU réintroduit pendant l'encodage ; arrêt RAM critique
supprimé ; réserve disque supprimée ; usage unique supprimé ; échec d'allocation ignoré.
**Rejeux de sécurité** : A2e-2 6/6 ; A2b 4/4 ; A1.2c-3 7/7 ; A1.2c-2 8/8 ; A1.2c-1 32/32 ; A1.1 13/13 ; A1 30/33 (mêmes
3 non détectées, expliquées depuis A1.1).

## 5. Données réelles, MP4
Identiques avant/après : journal console-locale `a7f4c20c…` ; approved-frames (16, `90b75141…`) ; MANIFESTE.json
`3ac1d901…` ; config\ et %LOCALAPPDATA%\ViralAgent (nombre d'éléments, dates) ; **dossier d894548… intact** (SHA,
tailles, dates). MP4 : 11 nouveaux, tous synthétiques sous essais\ ; 0 dans console-locale, 0 trial / encoding.
real_render_enabled = false.

## 6. Risques résiduels
- 🟡 **RAM critique 300 Mio : PROVISOIRE** ; sous ce seuil Windows peut déjà paginer fortement. À réévaluer après les
  premiers rendus réels (la RAM minimale affichée servira de mesure).
- 🟡 **Télémétrie pendant l'encodage** : une mesure périmée (> 2 s) arrête toujours l'encodage (inchangé). Sous forte
  charge CPU, le collecteur peut prendre du retard : arrêt possible, désormais nommé « télémétrie invalide ou périmée
  (encodage) ».
- 🟡 **C:\dev\CLAUDE.md** (règles communes, non modifiable par une IA) mentionne encore 1 024 Mio, 1,25 Gio pendant 60 s :
  il diffère désormais des réglages décidés pour ce projet. À mettre à jour par Billel s'il le souhaite (la règle des
  120 s après une PAUSE est conservée).
- 🟡 **Pilotage-A1 / pilot.py** (non modifiés) : certains textes sont désormais inexacts (« minimum 1 024 Mio », « deux
  heures ») ; les refus de ressources y apparaissent avec le nouveau message précis. Remplacé par le tableau de bord.
- 🟡 Fenêtre CPU stable : un CPU ≥ 95 % de moins de ~4 s n'empêche pas l'admission (voulu).
- 🟡 `resume_cpu_percent` = 90 : choisi par Claude Code (la mission ne le fixait pas).

## Annexe — diff complet

### policy.json
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/policy.json" b/policy.json
index e9ec796..816e583 100644
--- "a/PREUVES\\a2e-3-20261121/avant/policy.json"
+++ b/policy.json
@@ -10,20 +10,19 @@
   ],
   "hours_between_cycles": 6,
   "cycles_per_day": 4,
-  "ram_floor_bytes": 1073741824,
-  "cpu_limit": 85,
-  "disk_busy_limit": 90,
-  "free_disk_floor_bytes": 5368709120,
+  "ram_floor_bytes": 805306368,
+  "ram_critical_bytes": 314572800,
+  "cpu_limit": 95,
+  "free_disk_floor_bytes": 1073741824,
   "forecast_bytes_per_video": 67108864,
   "temporary_peak_bytes": 134217728,
   "sample_max_age_seconds": 2,
   "monitor_period_seconds": 0.15,
-  "resume_ram_bytes": 1342177280,
-  "resume_cpu_percent": 70,
-  "resume_disk_busy_percent": 75,
+  "resume_ram_bytes": 805306368,
+  "resume_cpu_percent": 90,
   "resume_disk_margin_bytes": 268435456,
-  "stable_seconds": 60,
+  "stable_seconds": 15,
   "retry_seconds": 120,
   "rest_sample_seconds": 5,
-  "min_start_interval_seconds": 7200
+  "min_start_interval_seconds": 300
 }
```

### adaptive.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/adaptive.py" b/adaptive.py
index bb7a044..27d70b6 100644
--- "a/PREUVES\\a2e-3-20261121/avant/adaptive.py"
+++ b/adaptive.py
@@ -27,6 +27,7 @@ CADENCE_FAULT_DDL = """CREATE TABLE IF NOT EXISTS cadence_fault(
     id INTEGER PRIMARY KEY, at INTEGER, reason TEXT NOT NULL, cleared INTEGER NOT NULL DEFAULT 0)"""
 
 GIB = 1024**3
+MIB = 1024**2
 DAY = 86400
 SIX_HOURS = 21600
 POLICY = Path(__file__).with_name("policy.json")
@@ -51,8 +52,8 @@ def policy(path=POLICY):
             raise ValueError(key)
     for k, lo, hi in (("cycle_max",1,20),("day_max",1,80),("hours_between_cycles",6,24),
                       ("cycles_per_day",1,4),("queue_limit",1,100),("max_storage_bytes",1,10**10),
-                      ("ram_floor_bytes",GIB,2**60),("free_disk_floor_bytes",5_000_000_000,2**60),
-                      ("cpu_limit",1,85),("disk_busy_limit",1,90),("sample_max_age_seconds",1,2),
+                      ("ram_floor_bytes",768*MIB,2**60),("free_disk_floor_bytes",GIB,2**60),
+                      ("cpu_limit",1,95),("sample_max_age_seconds",1,2),
                       ("forecast_bytes_per_video",1,2**40),("temporary_peak_bytes",1,2**40)):
         integer(k,lo,hi)
     if p["stages"] != [1,5,20] or any(type(i) is not int for i in p["stages"]):
@@ -60,15 +61,18 @@ def policy(path=POLICY):
     period = p["monitor_period_seconds"]
     if type(period) not in (float,int) or not 0.05 <= period <= 0.5:
         raise ValueError("monitor_period_seconds")
-    integer("resume_ram_bytes",p["ram_floor_bytes"]+1,2**60)
+    # A2e-3 (décision de Billel du 21/11/2026) : RAM critique pendant l'encodage (seuil PROVISOIRE, jamais sous 300 Mio) ;
+    # reprise dès le plancher retrouvé ; l'activité disque n'est plus un motif de refus (aucune clé disque).
+    integer("ram_critical_bytes",300*MIB,p["ram_floor_bytes"]-1)
+    integer("resume_ram_bytes",p["ram_floor_bytes"],2**60)
     integer("resume_cpu_percent",1,p["cpu_limit"]-1)
-    integer("resume_disk_busy_percent",1,p["disk_busy_limit"]-1)
     integer("resume_disk_margin_bytes",1,2**40)
     integer("rest_sample_seconds",1,10)
     integer("stable_seconds",2*p["rest_sample_seconds"],3600)
     integer("retry_seconds",p["stable_seconds"],86400)
-    # Economy mode: provisional 2 h minimum between admitted start attempts; can never be configured lower.
-    integer("min_start_interval_seconds",7200,86400)
+    # Mode économique : au moins 300 s entre deux tentatives admises (décision de Billel du 21/11/2026) ; jamais moins.
+    # L'anti-rejeu ne dépend PAS de ce délai : il repose sur les autorisations à usage unique (real_auth.consume).
+    integer("min_start_interval_seconds",300,86400)
     return p
 
 @dataclass(frozen=True)
@@ -80,23 +84,43 @@ class Reading:
     free: int
     other_encoders: int
 
-def checked(p,s,now=None):
+PHASES = {"admission": "avant lancement", "encoding": "encodage"}
+
+def _mio(n):
+    return f"{n/MIB:.0f} Mio"
+
+def checked(p,s,now=None,phase="admission"):
+    """Contrôle des ressources (A2e-3, décision de Billel du 21/11/2026). Chaque refus donne la CAUSE, la PHASE et les
+    VALEURS mesurées (aucun secret).
+    - « admission » (avant lancement) : RAM >= ram_floor_bytes ; CPU < cpu_limit (la mesure Windows fournit une fenêtre
+      stable, pas un pic isolé) ; espace libre >= réserve + prévision + pic temporaire ; aucun autre encodeur.
+    - « encoding » (pendant l'encodage) : AUCUN arrêt pour la charge CPU ; arrêt si RAM < ram_critical_bytes ou si la
+      réserve d'espace disque est entamée ; autre encodeur et télémétrie inchangés.
+    L'activité disque (% busy) n'est jamais un motif de refus."""
+    label = PHASES[phase]
     if now is None: now=time.monotonic()
     if not isinstance(s,Reading):
-        raise rest.ResourcePause("unavailable telemetry")
+        raise rest.ResourcePause(f"télémétrie indisponible ({label})")
     if (type(s.monotonic) not in (int,float) or not 0<=now-s.monotonic<=p["sample_max_age_seconds"]
         or type(s.ram) is not int or s.ram<0 or type(s.free) is not int or s.free<0
         or type(s.other_encoders) is not int or s.other_encoders<0
         or any(type(x) not in (int,float) or not 0<=x<=100 for x in (s.cpu,s.busy))):
-        raise rest.ResourcePause("invalid or stale telemetry")
-    if s.ram<p["ram_floor_bytes"]:
-        raise rest.ResourcePause("low RAM")
-    if s.cpu>=p["cpu_limit"] or s.busy>=p["disk_busy_limit"]:
-        raise rest.ResourcePause("busy CPU or disk")
-    if s.free-p["temporary_peak_bytes"]-p["forecast_bytes_per_video"]<p["free_disk_floor_bytes"]:
-        raise rest.ResourcePause("low disk space")
+        raise rest.ResourcePause(f"télémétrie invalide ou périmée ({label})")
+    if phase=="admission":
+        if s.ram<p["ram_floor_bytes"]:
+            raise rest.ResourcePause(f"RAM {_mio(s.ram)} < {_mio(p['ram_floor_bytes'])} ({label})")
+        if s.cpu>=p["cpu_limit"]:
+            raise rest.ResourcePause(f"CPU {s.cpu:.0f} % >= {p['cpu_limit']} % ({label})")
+        need=p["free_disk_floor_bytes"]+p["temporary_peak_bytes"]+p["forecast_bytes_per_video"]
+        if s.free<need:
+            raise rest.ResourcePause(f"espace disque {_mio(s.free)} < réserve {_mio(need)} ({label})")
+    else:
+        if s.ram<p["ram_critical_bytes"]:
+            raise rest.ResourcePause(f"RAM {_mio(s.ram)} < {_mio(p['ram_critical_bytes'])} ({label})")
+        if s.free<p["free_disk_floor_bytes"]:
+            raise rest.ResourcePause(f"espace disque {_mio(s.free)} < réserve {_mio(p['free_disk_floor_bytes'])} ({label})")
     if s.other_encoders:
-        raise rest.ResourcePause("other encoding activity")
+        raise rest.ResourcePause(f"autre encodeur actif ({s.other_encoders}) ({label})")
     return s
 
 class Engine:
@@ -532,8 +556,7 @@ class Engine:
             if phase!="PAUSE" or cid not in self.recovery:
                 raise rest.Critical("unknown recovery state")
             p=self.p
-            strong=(sample.ram>=p["resume_ram_bytes"] and sample.cpu<=p["resume_cpu_percent"]
-                    and sample.busy<=p["resume_disk_busy_percent"] and
+            strong=(sample.ram>=p["resume_ram_bytes"] and sample.cpu<=p["resume_cpu_percent"] and
                     sample.free>=p["free_disk_floor_bytes"]+p["forecast_bytes_per_video"]+
                                  p["temporary_peak_bytes"]+p["resume_disk_margin_bytes"])
             if not self.recovery[cid].observe(sample.monotonic,strong,now=self.tick(),
@@ -582,6 +605,7 @@ class Engine:
         proof=None
         decoding=False
         self.last_disposition=None
+        self.encoding_min_ram=None   # A2e-3 : RAM minimale mesurée pendant l'encodage (affichée et journalisée)
         try:
             if not self.observe(cid,self.sample(reading)):
                 raise rest.ResourcePause("awaiting stable resources")
@@ -614,7 +638,7 @@ class Engine:
             def checkpoint_output():
                 with self.safety_tx() as conn:
                     self._window(conn,cid)
-                    checked(self.p,self.sample(reading),self.tick())
+                    checked(self.p,self.sample(reading),self.tick(),phase="encoding")
             while True:
                 if real and proof is None and not tree.count() and tree.return_code()==0:
                     target=folder/"trial.mp4"
@@ -663,7 +687,8 @@ class Engine:
                             raise failures.WorkerFailure("OUTPUT_IO")
                         if not finished:
                             raise failures.WorkerFailure("INCOMPLETE_OUTPUT")
-                    checked(self.p,self.sample(reading),self.tick())
+                    s=checked(self.p,self.sample(reading),self.tick(),phase="encoding")
+                    self.encoding_min_ram=s.ram if self.encoding_min_ram is None else min(self.encoding_min_ram,s.ram)
                     if ended:
                         with self.gate.intent:
                             if self.gate.latched.is_set():raise Blocked("STOP before completion")
@@ -676,6 +701,7 @@ class Engine:
                             if cursor.rowcount!=1:raise rest.Critical("lost task ownership")
                             db.execute("UPDATE render_attempt SET state=? WHERE folder=?",(final_state,folder.name))
                             self.gate.log(db,"supervisor",row["epoch"],"ENCODER_TREE_COMPLETE",detail=folder.name)
+                            self.gate.log(db,"resources",row["epoch"],"ENCODING_RAM_MIN",detail=_mio(self.encoding_min_ram))
                             return ticket
                 self.gate.latched.wait(self.p["monitor_period_seconds"])
         except failures.WorkerFailure as err:
```

### windows_meter.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/windows_meter.py" b/windows_meter.py
index 36b1354..a57baa8 100644
--- "a/PREUVES\\a2e-3-20261121/avant/windows_meter.py"
+++ b/windows_meter.py
@@ -115,6 +115,23 @@ def disk_busy(counter):
         raise RuntimeError("disk C counter missing")
     return max(vals)
 
+CPU_WINDOW = 5   # A2e-3 : fenêtre stable (≈ 4 s à 0,8 s par mesure) pour le contrôle CPU avant lancement
+
+def aggregate(batch, cpu_history):
+    """Agrège un lot de mesures. RAM et espace libre : minimum ; autre encodeur et activité disque : maximum ; CPU :
+    MINIMUM des CPU_WINDOW dernières mesures (une charge >= limite doit être SOUTENUE sur toute la fenêtre, un pic isolé
+    ne suffit pas). Les mesures sont ajoutées à l'historique ; une mesure absente (None) rend le lot invalide."""
+    if any(s is None for s in batch):
+        cpu_history.clear()
+        return None
+    for s in batch:
+        cpu_history.append(s.cpu)
+    del cpu_history[:-CPU_WINDOW]
+    newest=batch[-1]
+    return Reading(newest.monotonic,min(s.ram for s in batch),min(cpu_history),
+                   max(s.busy for s in batch),min(s.free for s in batch),
+                   max(s.other_encoders for s in batch))
+
 class WindowsMeter:
     def __init__(self):
         self.latest = None
@@ -123,6 +140,7 @@ class WindowsMeter:
         self.revision = 0
         self.consumed = 0
         self.backlog = []
+        self.cpu_history = []
         self.interval = 0.8
         self.end = threading.Event()
         self.rate_changed = threading.Event()
@@ -147,13 +165,11 @@ class WindowsMeter:
             batch=self.backlog
             self.backlog=[]
             if not batch:
-                return self.latest
-            if any(s is None for s in batch):
-                return None
-            newest=batch[-1]
-            return Reading(newest.monotonic,min(s.ram for s in batch),max(s.cpu for s in batch),
-                           max(s.busy for s in batch),min(s.free for s in batch),
-                           max(s.other_encoders for s in batch))
+                s=self.latest
+                if s is None or not self.cpu_history:
+                    return s
+                return Reading(s.monotonic,s.ram,min(self.cpu_history),s.busy,s.free,s.other_encoders)
+            return aggregate(batch,self.cpu_history)
 
     def wait_rest(self,stop,seconds):
         with self.condition:
```

### encode-block-puzzle.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/encode-block-puzzle.py" b/encode-block-puzzle.py
index 94e1c5f..f8e2a70 100644
--- "a/PREUVES\\a2e-3-20261121/avant/encode-block-puzzle.py"
+++ b/encode-block-puzzle.py
@@ -15,6 +15,27 @@ def marker(folder,name,data):
     with (folder/name).open("x",encoding="utf-8") as f:
         f.write(data)
 
+RESOURCE_EXIT=70   # A2e-3 : arrêt propre pour une ressource -> ENCODER_EXIT (échec technique classé)
+
+def resource_stop(folder,cause,detail):
+    """A2e-3 : arrêt propre ; cause et valeurs (aucun secret) écrites dans resource-stop.json, puis sortie 70."""
+    try:
+        marker(folder,"resource-stop.json",json.dumps({"cause":cause,"detail":detail},ensure_ascii=False))
+    except OSError:
+        pass
+    raise SystemExit(RESOURCE_EXIT)
+
+def resource_checkpoint(folder,limits,meter,checked):
+    """A2e-3 (décision de Billel du 21/11/2026) : contrôle à chaque image, phase « encodage ». AUCUN arrêt pour la
+    charge CPU ni l'activité disque ; arrêt propre si RAM < ram_critical_bytes, réserve disque entamée, autre encodeur
+    ou télémétrie invalide. stop.signal inchangé."""
+    if (folder/"stop.signal").exists():raise InterruptedError("STOP")
+    from rest_state import ResourcePause
+    try:
+        checked(limits,meter.read(),phase="encoding")
+    except ResourcePause as err:
+        resource_stop(folder,"ressources",str(err))
+
 def real_entry(folder):
     from h264_native import encode_original_frames,require_render_authorization
     from adaptive import checked,policy
@@ -28,9 +49,19 @@ def real_entry(folder):
             time.sleep(.04)
         limits=policy()
         def checkpoint():
-            if (folder/"stop.signal").exists():raise InterruptedError("STOP")
-            checked(limits,meter.read())
-        encode_original_frames(folder.parent/"approved-frames",folder/"trial.mp4",checkpoint)
+            resource_checkpoint(folder,limits,meter,checked)
+        try:
+            encode_original_frames(folder.parent/"approved-frames",folder/"trial.mp4",checkpoint)
+        except MemoryError:
+            resource_stop(folder,"allocation","échec d'allocation mémoire (encodage)")
+        except OSError as err:
+            if "0X8007000E" in str(err).upper():
+                resource_stop(folder,"allocation","E_OUTOFMEMORY (encodage)")
+            try:   # erreur d'écriture : arrêt INCHANGÉ (même classement) ; seule la cause est ajoutée pour l'affichage
+                marker(folder,"resource-stop.json",json.dumps({"cause":"écriture","detail":type(err).__name__+" (encodage)"},ensure_ascii=False))
+            except OSError:
+                pass
+            raise
     finally:
         meter.close()
 
```

### render_once.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/render_once.py" b/render_once.py
index 1c7673a..4b124b9 100644
--- "a/PREUVES\\a2e-3-20261121/avant/render_once.py"
+++ b/render_once.py
@@ -19,6 +19,7 @@ Python ne garantit pas l'effacement en mémoire).
 """
 from getpass import getpass
 import hashlib
+import json
 from pathlib import Path
 import secrets
 import sys
@@ -79,6 +80,17 @@ def wait_resources(engine, cid, meter, ui, clock, sleep):
             return False
         sleep(SAMPLE_EVERY)
 
+def stop_cause(engine, attempt):
+    """A2e-3 : cause précise d'un arrêt écrite par l'encodeur (resource-stop.json), sans secret ; None si absente."""
+    if not attempt:
+        return None
+    path = Path(engine.root) / attempt / "resource-stop.json"
+    try:
+        doc = json.loads(path.read_text(encoding="utf-8"))
+        return f"{doc['cause']} : {doc['detail']}"
+    except (OSError, ValueError, KeyError, TypeError):
+        return None
+
 def video_sha(path):
     """SHA-256 du MP4 produit (lecture seule)."""
     return hashlib.sha256(Path(path).read_bytes()).hexdigest()
@@ -95,6 +107,7 @@ def run(argv, *, engine_factory, ui, meter, clock=time.monotonic, sleep=time.sle
     import quiz_guards as quiz
     engine = engine_factory()
     code = 1
+    attempt = None
     try:
         try:
             preflight(engine)                                                        # 1)
@@ -115,6 +128,9 @@ def run(argv, *, engine_factory, ui, meter, clock=time.monotonic, sleep=time.sle
             token = None
             mp4 = engine.root / attempt / "trial.mp4"                                # 7)
             ui.print("RENDU TERMINÉ : vidéo de test produite (rien n'est copié ni publié).")
+            low = getattr(engine, "encoding_min_ram", None)
+            if low is not None:
+                ui.print(f"RAM minimale mesurée pendant l'encodage : {low / 2**20:.0f} Mio")
             ui.print(f"Fichier : {mp4}")
             ui.print(f"SHA-256 : {video_sha(mp4)}")
             code = 0
@@ -130,6 +146,9 @@ def run(argv, *, engine_factory, ui, meter, clock=time.monotonic, sleep=time.sle
         except Exception as error:
             pin = token = None
             ui.print(f"REFUS : {type(error).__name__} : {error}")
+            cause = stop_cause(engine, attempt)
+            if cause:
+                ui.print("Cause précise (encodeur) : " + cause)
     finally:
         try:
             reset_flags(engine)
```

### REGLES-VIRAL-AGENT.md
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/REGLES-VIRAL-AGENT.md" b/REGLES-VIRAL-AGENT.md
index 9e25abe..ba3d607 100644
--- "a/PREUVES\\a2e-3-20261121/avant/REGLES-VIRAL-AGENT.md"
+++ b/REGLES-VIRAL-AGENT.md
@@ -23,8 +23,13 @@ règles propre à VIRAL AGENT, et non dans C:\dev\CLAUDE.md.
 ## Mode économique (provisoire)
 
 - Une vidéo à la fois, file séquentielle, aucun démarrage automatique.
-- Au moins 7 200 s entre deux tentatives admises (policy.json `min_start_interval_seconds`).
-  Cette valeur ne change qu'après des mesures réelles et une nouvelle autorisation de Billel.
+- Au moins 300 s entre deux tentatives admises (policy.json `min_start_interval_seconds`), décision de Billel du
+  21/11/2026 (A2e-3, auparavant 7 200 s). L'anti-rejeu ne dépend pas de ce délai : il repose sur les autorisations à
+  usage unique (PIN, 120 s). Cette valeur ne change qu'avec une nouvelle autorisation de Billel.
+- Ressources (A2e-3, décision de Billel du 21/11/2026) : avant lancement, refus si RAM < 768 Mio, CPU >= 95 % sur une
+  fenêtre stable, espace libre < 1 Gio + prévision + pic temporaire, ou autre encodeur actif ; pendant l'encodage,
+  aucun arrêt pour la charge CPU ni l'activité disque, arrêt propre si RAM < 300 Mio (seuil PROVISOIRE), réserve
+  disque entamée, erreur d'écriture, autre encodeur, STOP. L'activité disque n'est jamais un motif de refus.
 - Profil figé : 1080 × 1920, 30 i/s, 18 s, 540 images.
 - Sortie provisoire : C:\dev\viral-agent-eco-20261120\output (simulation uniquement).
   Billel choisira le SSD et la destination des vraies vidéos.
```

### test_pilot.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_pilot.py" b/test_pilot.py
index eb18560..9808bc7 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_pilot.py"
+++ b/test_pilot.py
@@ -84,14 +84,15 @@ class PilotTests(unittest.TestCase):
         self.assertEqual(self.n("SELECT count(*) FROM render_attempt WHERE folder=?",(req,)),1)
     def test_04_ram_drops_at_confirmation_no_permit_spent(self):
         self.armed();req=self.command("start")["challenge"]
-        self.m.ram=GIB-1;self.p.apply("confirm",req)
-        self.assertIn("1 024",self.p.reason)
+        self.m.ram=700*2**20;self.p.apply("confirm",req)   # A2e-3 : plancher 768 Mio avant lancement
+        self.assertIn("768 Mio",self.p.reason)
         self.assertEqual(self.n("SELECT COUNT(*) FROM cycle"),0)
         self.assertIsNone(self.p.active)
     def test_05_unavailable_stale_cpu_disk_and_other_encoder(self):
         self.armed()
-        for attr,bad,expected in (("missing",True,"indisponibles"),("offset",-3,"périmées"),("cpu",85,"limite"),
-                                  ("busy",90,"limite"),("free",4*GIB,"Espace"),("others",1,"encodeur")):
+        # A2e-3 : CPU >= 95 % ; activité disque : plus aucun refus ; réserve disque 1 Gio + prévision + pic.
+        for attr,bad,expected in (("missing",True,"indisponible"),("offset",-3,"périmée"),("cpu",95,"CPU 95 %"),
+                                  ("free",GIB,"espace disque"),("others",1,"encodeur")):
             with self.subTest(attr=attr):
                 old=getattr(self.m,attr);setattr(self.m,attr,bad)
                 self.assertIn(expected,self.command("start")["reason"])
@@ -121,7 +122,7 @@ class PilotTests(unittest.TestCase):
         self.assertEqual(self.command("start")["code"],"refused")
         self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission"),1)
     def test_09_resource_pause_stable_recovery_no_automatic_task(self):
-        self.running();self.m.ram=GIB-1
+        self.running();self.m.ram=250*2**20   # A2e-3 : arrêt pendant l'encodage sous 300 Mio
         self.assertEqual(self.command("tick")["status"],"En pause")
         self.m.ram=2*GIB
         self.assertEqual(self.command("start")["code"],"refused")
```

### test_finalisation.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_finalisation.py" b/test_finalisation.py
index 5174ae6..3ece8e4 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_finalisation.py"
+++ b/test_finalisation.py
@@ -23,7 +23,7 @@ class Finalisation(unittest.TestCase):
         self.assertFalse(self.p.snapshot()["can_start"])
         self.assertIn("STOP",self.p.snapshot()["admission_reason"])
         c.armed()
-        c.m.ram=fixture.GIB-1
+        c.m.ram=700*2**20   # A2e-3 : plancher 768 Mio
         self.assertFalse(self.p.snapshot()["can_start"])
         self.assertIn("RAM",self.p.snapshot()["admission_reason"])
         c.m.ram=2*fixture.GIB
```

### test_failures.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_failures.py" b/test_failures.py
index e86d2f8..268d8e1 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_failures.py"
+++ b/test_failures.py
@@ -100,7 +100,7 @@ class ProductionFailures(unittest.TestCase):
         def read_sensor():
             s=self.sample()
             # Once the first fault is durable, make the next task wait.
-            if len(launches)==1 and self.count()==1 and not waits:self.ram=GIB-1;return self.sample()
+            if len(launches)==1 and self.count()==1 and not waits:self.ram=700*2**20;return self.sample()   # A2e-3 : < 768 Mio
             return s
         waits=[]
         def wait_ready(stop,sec):
@@ -131,7 +131,7 @@ class ProductionFailures(unittest.TestCase):
         with ThreadPoolExecutor(1) as pool:
             f=pool.submit(self.e.run_one,cid,self.sample,"cooperative")
             handles,folder=spawned(self.root)
-            self.ram=GIB-1
+            self.ram=250*2**20   # A2e-3 : RAM critique pendant l'encodage (< 300 Mio)
             with self.assertRaises(rest.ResourcePause):f.result(8)
             observe_exit(self,handles)
         self.assertEqual(self.count(),0)
```

### test_quiz_guards.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_quiz_guards.py" b/test_quiz_guards.py
index 74121a2..d155c97 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_quiz_guards.py"
+++ b/test_quiz_guards.py
@@ -237,7 +237,7 @@ class Admission(unittest.TestCase):
         with self.e.gate.connection() as db:self.assertEqual(db.execute("SELECT count(*) FROM quiz_admission").fetchone()[0],1)
     def test_19_stop_and_low_ram_block_admission(self):
         token=self.token()
-        self.ram=1024**3-1
+        self.ram=700*1024**2   # A2e-3 : plancher 768 Mio
         with self.assertRaises(ResourcePause):self.admit(token)
         self.e.stop()
         self.ram=2*1024**3
```

### test_a1_auth.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_a1_auth.py" b/test_a1_auth.py
index faf1423..65d1cf2 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_a1_auth.py"
+++ b/test_a1_auth.py
@@ -313,7 +313,7 @@ class Admission(Base):
 
     def test_a08_low_ram_refused_without_consuming_grant_or_cadence(self):
         cid, token, attempt = self.ready()
-        self.m.ram = 1024 * 2**20 - 1
+        self.m.ram = 700 * 2**20   # A2e-3 : plancher 768 Mio
         with self.assertRaises(rest.ResourcePause): self.admit(cid, attempt, token)
         self.assertEqual(self.state_of(token), "ISSUED"); self.assertIsNone(self.q("SELECT * FROM start_cadence"))
         self.m.ram = 2 * GIB; self.admit(cid, attempt, token); self.assertEqual(self.state_of(token), "CONSUMED")
@@ -382,7 +382,7 @@ class Diagnostic(Base):
     def test_d01_enabled_needs_ram_and_pin_grant(self):
         self.set_pin(); self.armed()
         with self.assertRaises(rest.ResourcePause): self.e.inspect_h264("h264-check", reading=None)   # pas de mesure
-        self.m.ram = 1024 * 2**20 - 1
+        self.m.ram = 700 * 2**20   # A2e-3 : plancher 768 Mio
         with self.assertRaises(rest.ResourcePause): self.e.inspect_h264("h264-check", reading=self.m.read)
         self.m.ram = 2 * GIB
         with self.assertRaisesRegex(Blocked, "authorization"): self.e.inspect_h264("h264-check", reading=self.m.read)
```

### test_va009.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_va009.py" b/test_va009.py
index 9b2b44e..10d0f54 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_va009.py"
+++ b/test_va009.py
@@ -23,7 +23,7 @@ import rest_state as rest
 import worker_tree
 from stop_lab import synthetic_confirmation
 
-H2=7200
+H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)
 
 class FakeTree:
     """Remplaçant fictif de worker_tree.FixtureTree : mêmes méthodes, aucun processus.
@@ -128,7 +128,7 @@ class EnginePaths(unittest.TestCase):
 
     def test_v03_refusals_before_admission_do_not_consume(self):
         cid=self.e.new_cycle()
-        self.ram=GIB-1                                       # RAM
+        self.ram=700*2**20                                   # RAM (A2e-3 : < 768 Mio)
         with self.assertRaises(rest.ResourcePause):self.e.run_one(cid,self.sample,"short")
         self.assertIsNone(self.cadence());self.assertEqual(self.attempts(),0)
         self.e.stop("test");self.ram=2*GIB                    # STOP GLOBAL
```

### test_mode_eco.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_mode_eco.py" b/test_mode_eco.py
index 4be7897..8b16221 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_mode_eco.py"
+++ b/test_mode_eco.py
@@ -17,7 +17,7 @@ from production_failures import WorkerFailure
 
 GIB=fixture.GIB
 MIB=2**20
-H2=7200
+H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)
 HERE=Path(__file__).resolve().parent
 
 class Base(unittest.TestCase):
@@ -108,8 +108,8 @@ class Cadence(Base):
     def test_c06_interval_elapsed_allowed_only_if_other_conditions(self):
         c=self.c;self.tier(5);c.running();t0=c.clock.t;self.finish_running()
         c.clock.t=t0+H2
-        c.m.ram=GIB-1                                    # RAM insuffisante : refus même après 2 h
-        self.assertIn("1 024",c.command("start")["reason"]);self.assertEqual(self.admissions(),1)
+        c.m.ram=700*MIB                                  # RAM insuffisante : refus même après le délai (A2e-3)
+        self.assertIn("768 Mio",c.command("start")["reason"]);self.assertEqual(self.admissions(),1)
         c.m.ram=2*GIB
         self.assertTrue(c.p.snapshot()["can_start"])
         self.assertEqual(c.confirm("start")["status"],"Simulation en cours")
@@ -126,11 +126,11 @@ class Cadence(Base):
 
     def test_c08_refused_before_admission_does_not_count(self):
         c=self.c;c.armed()
-        c.m.ram=GIB-1
-        self.assertIn("1 024",c.command("start")["reason"])     # refus à la préparation
+        c.m.ram=700*MIB
+        self.assertIn("768 Mio",c.command("start")["reason"])   # refus à la préparation (A2e-3)
         self.assertIsNone(self.cadence())
         c.m.ram=2*GIB;req=c.command("start")["challenge"]
-        c.m.ram=GIB-1;c.p.apply("confirm",req)                  # refus à la confirmation
+        c.m.ram=700*MIB;c.p.apply("confirm",req)                # refus à la confirmation (A2e-3)
         self.assertIsNone(self.cadence());self.assertEqual(self.admissions(),0)
         c.m.ram=2*GIB                                           # pas d'attente : rien n'a été admis
         self.assertEqual(c.confirm("start")["status"],"Simulation en cours")
@@ -150,11 +150,11 @@ class Cadence(Base):
         self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt WHERE state='RUNNING'"),1)
 
     def test_c10_lock_persists_after_interruption(self):
-        # Admissions at T, T+2h, T+4h30 in one cycle; STOP + reboot; at T+6h the 6 h cycle rule allows a
-        # new cycle, so only the persisted 2 h lock (last admission T+4h30) can refuse.
+        # Admissions at T, T+H2, T+6h-100s in one cycle; STOP + reboot; at T+6h the 6 h cycle rule allows a
+        # new cycle, so only the persisted H2 lock (last admission 100 s earlier) can refuse (A2e-3 : H2 = 300 s).
         c=self.c;self.tier(5);c.running();t0=c.clock.t;self.finish_running()
         c.clock.t=t0+H2;c.confirm("start");self.finish_running()
-        c.clock.t=t0+16200;c.confirm("start");stamp=self.cadence()
+        c.clock.t=t0+21500;c.confirm("start");stamp=self.cadence()
         self.assertEqual(self.admissions(),3)
         c.command("stop")                                # interruption
         self.assertEqual(c.n("SELECT COUNT(*) FROM render_attempt WHERE state='INTERRUPTED'"),1)
@@ -162,14 +162,14 @@ class Cadence(Base):
         c.clock.t=t0+21600
         self.assertIn("deux heures",c.command("start")["reason"])
         self.assertEqual(self.cadence(),stamp)
-        c.clock.t=t0+16200+H2
+        c.clock.t=t0+21500+H2
         self.assertEqual(c.confirm("start")["status"],"Simulation en cours")
 
     def test_c11_policy_cannot_lower_interval(self):
         p=json.loads((HERE/"policy.json").read_text(encoding="utf-8"))
-        self.assertEqual(p["min_start_interval_seconds"],7200)
+        self.assertEqual(p["min_start_interval_seconds"],300)   # A2e-3
         bad=self.c.root/"policy-low.json"
-        bad.write_text(json.dumps(dict(p,min_start_interval_seconds=7199)),encoding="utf-8")
+        bad.write_text(json.dumps(dict(p,min_start_interval_seconds=299)),encoding="utf-8")
         with self.assertRaises(ValueError):policy(bad)
 
 class Sequential(Base):
@@ -250,34 +250,34 @@ class FakeComplete(Base):
 class RamAndRearm(Base):
     def test_r01_ram_floor_boundary(self):
         c=self.c;c.armed()
-        c.m.ram=1024*MIB-1
-        self.assertFalse(c.p.snapshot()["can_start"]);self.assertIn("1 024",c.command("start")["reason"])
-        c.m.ram=1024*MIB
+        c.m.ram=768*MIB-1   # A2e-3 : plancher 768 Mio avant lancement
+        self.assertFalse(c.p.snapshot()["can_start"]);self.assertIn("768 Mio",c.command("start")["reason"])
+        c.m.ram=768*MIB
         self.assertTrue(c.p.snapshot()["can_start"])
 
     def phase(self):return self.c.n("SELECT phase FROM resource_state ORDER BY cycle DESC LIMIT 1")
 
     def test_r02_rearm_needs_125_gib_stable_60s_and_120s_after_pause(self):
         c=self.c;c.running()
-        c.m.ram=GIB-1;self.assertEqual(c.command("tick")["status"],"En pause");paused=c.clock.t
-        c.m.ram=int(1.25*GIB)-1                            # au-dessus du plancher, sous le seuil de reprise
+        c.m.ram=250*MIB;self.assertEqual(c.command("tick")["status"],"En pause");paused=c.clock.t   # A2e-3 : < 300 Mio
+        c.m.ram=768*MIB-1                                  # au-dessus du seuil critique, sous le seuil de reprise
         for _ in range(60):c.clock.t+=5;c.command("tick")
         self.assertEqual(self.phase(),"PAUSE")
-        c.m.ram=int(1.25*GIB)
+        c.m.ram=768*MIB                                    # A2e-3 : reprise dès 768 Mio stables pendant 15 s
         c.clock.t+=5;c.command("tick");first=c.clock.t        # premier échantillon stable
-        while c.clock.t-first<55:c.clock.t+=5;c.command("tick")
-        self.assertEqual(self.phase(),"PAUSE")               # 55 s stables : insuffisant
+        while c.clock.t-first<10:c.clock.t+=5;c.command("tick")
+        self.assertEqual(self.phase(),"PAUSE")               # 10 s stables : insuffisant
         c.clock.t+=5;c.command("tick")
-        self.assertEqual(self.phase(),"REPRISE")             # 60 s stables et >120 s depuis la pause
+        self.assertEqual(self.phase(),"REPRISE")             # 15 s stables et >120 s depuis la pause
         self.assertGreaterEqual(c.clock.t-paused,120)
         self.assertIsNone(c.p.active)                        # aucune reprise automatique
 
     def test_r03_stable_early_still_waits_120s(self):
         c=self.c;c.running()
-        c.m.ram=GIB-1;c.command("tick");paused=c.clock.t
+        c.m.ram=250*MIB;c.command("tick");paused=c.clock.t   # A2e-3 : < 300 Mio pendant l'encodage
         c.m.ram=2*GIB
         while c.clock.t-paused<115:c.clock.t+=5;c.command("tick")
-        self.assertEqual(self.phase(),"PAUSE")               # stable depuis >60 s mais <120 s
+        self.assertEqual(self.phase(),"PAUSE")               # stable depuis >15 s mais <120 s
         while c.clock.t-paused<125:c.clock.t+=5;c.command("tick")
         self.assertEqual(self.phase(),"REPRISE")
         self.assertIsNone(c.p.active)
```

### test_e1_pause.py
```diff
diff --git "a/PREUVES\\a2e-3-20261121/avant/tests/test_e1_pause.py" b/test_e1_pause.py
index 9aa65ae..4d61727 100644
--- "a/PREUVES\\a2e-3-20261121/avant/tests/test_e1_pause.py"
+++ b/test_e1_pause.py
@@ -9,7 +9,7 @@ import test_pilot as fixture
 import eco_mode as eco
 
 GIB=fixture.GIB
-H2=7200
+H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)
 
 class PauseDuringInterval(unittest.TestCase):
     def setUp(self):
@@ -29,10 +29,10 @@ class PauseDuringInterval(unittest.TestCase):
         self.assertEqual(c.n("SELECT state FROM render_attempt WHERE folder=?",(first,)),"INTERRUPTED")
         self.assertEqual([q[2] for q in self.queue()],["QUEUED"])          # remise en tête de file
         self.assertEqual(c.p.snapshot()["status"],"En pause")
-        for _ in range(11):c.clock.t+=600;c.command("tick")                 # 1 h 50 : rien ne repart seul
+        for _ in range(5):c.clock.t+=50;c.command("tick")                  # 250 s (< H2) : rien ne repart seul
         self.assertIsNone(c.p.active);self.assertEqual(self.video(task)[1],"RETRY")
         self.assertIn("deux heures",c.command("start")["reason"])
-        c.clock.t+=H2-6600
+        c.clock.t+=H2-250
         view=c.confirm("start")
         self.assertEqual(view["status"],"Simulation en cours")
         self.assertEqual(c.p.active[1],task)                                # MÊME vidéo (même ligne video)
@@ -42,7 +42,7 @@ class PauseDuringInterval(unittest.TestCase):
 
     def test_p2_pause_outliving_6h_cycle_window_video_deferred_new_video_created(self):
         c=self.c;c.running();cid,task,_,_=c.p.active
-        c.m.ram=GIB-1;self.assertEqual(c.command("tick")["status"],"En pause")   # pause ressources
+        c.m.ram=250*2**20;self.assertEqual(c.command("tick")["status"],"En pause")   # pause ressources (A2e-3 : < 300 Mio)
         for _ in range(70):c.clock.t+=300;c.command("tick")                     # RAM basse pendant ~5 h 50
         self.assertEqual(self.video(task)[1],"RETRY")
         c.m.ram=2*GIB;c.clock.t+=600;c.command("tick")                         # fenêtre de 6 h dépassée
@@ -73,7 +73,7 @@ class PauseDuringInterval(unittest.TestCase):
 
     def test_p5_resource_pause_recovers_but_still_waits_2h(self):
         c=self.c;c.running();cid,task,_,_=c.p.active
-        c.m.ram=GIB-1;c.command("tick")
+        c.m.ram=250*2**20;c.command("tick")   # A2e-3 : < 300 Mio pendant l'encodage
         c.m.ram=2*GIB
         for _ in range(30):c.clock.t+=5;c.command("tick")                  # ressources stables, phase REPRISE
         self.assertEqual(c.n("SELECT phase FROM resource_state WHERE cycle=?",(cid,)),"REPRISE")
```

### test_a2e3.py
```diff
diff --git a/test_a2e3.py b/test_a2e3.py
new file mode 100644
index 0000000..0986d3b
--- /dev/null
+++ b/test_a2e3.py
@@ -0,0 +1,268 @@
+"""Phase A2e-3 « ÉCO PERFORMANCE ÉQUILIBRÉE » (décision de Billel du 21/11/2026). Tout est simulé : mesures fictives,
+travailleur synthétique, encodage remplacé par un faux (aucun encodeur Media Foundation, aucun fichier vidéo), moteur et
+données de TEST. Aucun accès aux vraies données ; aucun main() appelé."""
+from concurrent.futures import ThreadPoolExecutor
+from dataclasses import replace
+import importlib.util
+import json
+from pathlib import Path
+import secrets
+import sys
+import time
+import unittest
+from unittest.mock import patch
+import uuid
+
+HERE = Path(__file__).resolve().parent
+sys.path.insert(0, str(HERE))
+import adaptive
+from adaptive import Engine, Reading, checked, policy
+import production_failures as failures
+import real_auth
+import rest_state as rest
+from stop_lab import Blocked
+import windows_meter
+from test_light import BASE, START, resume, observe_exit
+from test_rest import spawned
+import test_a1_auth
+from test_a1_auth import TEST_PIN
+import test_a2e2
+
+MIB, GIB = 2**20, 2**30
+P = policy()
+
+def reading(now=0.0, ram=2*GIB, cpu=10, busy=10, free=50*GIB, others=0):
+    return Reading(now, ram, cpu, busy, free, others)
+
+def load_encoder():
+    spec = importlib.util.spec_from_file_location("encodeur_a2e3", HERE / "encode-block-puzzle.py")
+    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)   # n'exécute pas main()
+    return mod
+
+# --- 1. Réglages -----------------------------------------------------------------------------------------------------
+class Policy(unittest.TestCase):
+    def test_k01_new_values_and_validator(self):
+        self.assertEqual((P["ram_floor_bytes"], P["ram_critical_bytes"], P["cpu_limit"], P["free_disk_floor_bytes"],
+                          P["resume_ram_bytes"], P["stable_seconds"], P["min_start_interval_seconds"]),
+                         (768*MIB, 300*MIB, 95, GIB, 768*MIB, 15, 300))
+        self.assertNotIn("disk_busy_limit", P); self.assertNotIn("resume_disk_busy_percent", P)
+        self.assertEqual(P["retry_seconds"], 120)                                       # reprise 120 s inchangée
+        raw = json.loads((HERE / "policy.json").read_text(encoding="utf-8"))
+        tmp = BASE / ("politique-" + uuid.uuid4().hex + ".json")
+        try:
+            for key, bad in (("min_start_interval_seconds", 299), ("ram_floor_bytes", 768*MIB-1), ("cpu_limit", 96),
+                             ("free_disk_floor_bytes", GIB-1), ("ram_critical_bytes", 300*MIB-1),
+                             ("ram_critical_bytes", 768*MIB), ("resume_ram_bytes", 768*MIB-1)):
+                with self.subTest(key=key, bad=bad):
+                    tmp.write_text(json.dumps(dict(raw, **{key: bad})), encoding="utf-8")
+                    with self.assertRaises(ValueError): policy(tmp)
+        finally:
+            tmp.unlink(missing_ok=True)
+
+# --- 2. checked() : avant lancement / pendant l'encodage --------------------------------------------------------------
+class Checked(unittest.TestCase):
+    def ok(self, s, phase): return checked(P, s, 0.0, phase=phase)
+    def refused(self, s, phase, text):
+        with self.assertRaisesRegex(rest.ResourcePause, text): self.ok(s, phase)
+    def test_c01_cpu(self):
+        self.ok(reading(cpu=85), "admission"); self.ok(reading(cpu=94.9), "admission")
+        self.refused(reading(cpu=95), "admission", r"^CPU 95 % >= 95 % \(avant lancement\)$")
+        self.refused(reading(cpu=100), "admission", r"CPU 100 %")
+        for cpu in (85, 95, 100): self.ok(reading(cpu=cpu), "encoding")                 # aucun arrêt pendant l'encodage
+    def test_c02_cpu_stable_window_not_an_isolated_peak(self):
+        hist = []
+        r = windows_meter.aggregate([reading(cpu=100)], hist); self.assertEqual(r.cpu, 100)   # mesure unique
+        r = windows_meter.aggregate([reading(cpu=60), reading(cpu=100)], hist); self.assertEqual(r.cpu, 60)
+        self.ok(r, "admission")                                                            # pic isolé : admis
+        hist = []
+        for _ in range(5): r = windows_meter.aggregate([reading(cpu=96)], hist)
+        self.assertEqual(r.cpu, 96); self.refused(r, "admission", "CPU 96 %")              # charge SOUTENUE : refus
+        self.assertIsNone(windows_meter.aggregate([reading(), None], hist)); self.assertEqual(hist, [])
+    def test_c03_disk_activity_never_refused(self):
+        self.ok(reading(busy=100), "admission"); self.ok(reading(busy=100), "encoding")
+    def test_c04_ram(self):
+        self.ok(reading(ram=900*MIB), "admission")
+        self.refused(reading(ram=700*MIB), "admission", r"^RAM 700 Mio < 768 Mio \(avant lancement\)$")
+        self.ok(reading(ram=400*MIB), "encoding")
+        self.refused(reading(ram=250*MIB), "encoding", r"^RAM 250 Mio < 300 Mio \(encodage\)$")
+        self.refused(reading(ram=280*MIB), "encoding", r"RAM 280 Mio < 300 Mio \(encodage\)")
+    def test_c05_disk_space_reserve(self):
+        need = GIB + P["temporary_peak_bytes"] + P["forecast_bytes_per_video"]
+        self.ok(reading(free=need), "admission")
+        self.refused(reading(free=need-1), "admission", r"espace disque .* < réserve .* \(avant lancement\)")
+        self.ok(reading(free=GIB), "encoding")
+        self.refused(reading(free=GIB-1), "encoding", r"espace disque .* < réserve 1024 Mio \(encodage\)")
+    def test_c06_other_encoder_and_telemetry_unchanged(self):
+        for ph, label in (("admission", "avant lancement"), ("encoding", "encodage")):
+            self.refused(reading(others=1), ph, rf"autre encodeur actif \(1\) \({label}\)")
+            self.refused(None, ph, rf"télémétrie indisponible \({label}\)")
+            self.refused(reading(now=-5.0), ph, rf"télémétrie invalide ou périmée \({label}\)")
+            self.refused(reading(cpu=float("nan")), ph, "télémétrie invalide")
+
+# --- 3. Moteur : encodage synthétique en cours ------------------------------------------------------------------------
+class Clock:
+    def __init__(self): self.t = 1000
+    def mono(self): return self.t
+    def wall(self): return START + self.t
+
+class Encoding(unittest.TestCase):
+    def setUp(self):
+        self.root = BASE / uuid.uuid4().hex; self.root.mkdir()
+        self.clock = Clock(); self.values = dict(ram=2*GIB, cpu=10, busy=10, free=50*GIB)
+        self.e = Engine(self.root, secrets.token_bytes(32), initialize=True, clock=self.clock.wall, monotonic=self.clock.mono)
+        resume(self.e); self.addCleanup(self.e.close)
+    def sample(self): return Reading(self.clock.t, self.values["ram"], self.values["cpu"], self.values["busy"], self.values["free"], 0)
+    def one(self, sql, args=()):
+        with self.e.gate.connection() as db: return db.execute(sql, args).fetchone()[0]
+    def test_e01_cpu_disk_and_ram_400_continue_ram_250_stops_cleanly(self):
+        cid = self.e.new_cycle()
+        with ThreadPoolExecutor(1) as pool:
+            f = pool.submit(self.e.run_one, cid, self.sample, "cooperative")
+            handles, folder = spawned(self.root)
+            self.values.update(cpu=100, busy=100, ram=400*MIB)                     # charge du rendu lui-même
+            time.sleep(1.5)
+            self.assertFalse(f.done())                                              # aucun arrêt CPU / disque / 400 Mio
+            self.values["ram"] = 250*MIB                                            # RAM critique
+            with self.assertRaisesRegex(rest.ResourcePause, r"RAM 250 Mio < 300 Mio \(encodage\)"): f.result(8)
+            observe_exit(self, handles)
+        self.assertEqual(self.one("SELECT task_state FROM video WHERE cycle=?", (cid,)), "RETRY")   # arrêt propre
+        self.assertEqual(self.one("SELECT reason FROM render_attempt"), "RAM 250 Mio < 300 Mio (encodage)")
+        self.assertEqual(self.one("SELECT detail FROM event WHERE action='PAUSE' ORDER BY rowid DESC LIMIT 1"),
+                         "RAM 250 Mio < 300 Mio (encodage)")                         # journalisé, sans secret
+    def test_e02_disk_reserve_threatened_during_encoding_stops(self):
+        cid = self.e.new_cycle()
+        with ThreadPoolExecutor(1) as pool:
+            f = pool.submit(self.e.run_one, cid, self.sample, "cooperative")
+            handles, folder = spawned(self.root)
+            self.values["free"] = GIB - 1
+            with self.assertRaisesRegex(rest.ResourcePause, r"espace disque .* \(encodage\)"): f.result(8)
+            observe_exit(self, handles)
+    def test_e03_min_ram_recorded_on_success(self):
+        cid = self.e.new_cycle()
+        self.values["ram"] = 900*MIB
+        self.e.run_one(cid, self.sample, "short")
+        self.assertEqual(self.e.encoding_min_ram, 900*MIB)
+        self.assertEqual(self.one("SELECT detail FROM event WHERE action='ENCODING_RAM_MIN'"), "900 Mio")
+    def test_e04_interval_300s_and_clock_back(self):
+        with self.e.gate.tx() as db:                                                # plafond > 1 et historique de durée
+            db.execute("UPDATE tier SET n=3"); past = self.clock.wall() - 2*86400
+            old = db.execute("INSERT INTO cycle(epoch,start,cap,closed) VALUES(0,?,1,1)", (past,)).lastrowid
+            db.execute("INSERT INTO video(cycle,at,done,elapsed,bytes,waiting,task_state) VALUES(?,?,?,19,0,0,'SIMULATED_COMPLETE')", (old, past, past))
+        cid = self.e.new_cycle()
+        self.e.run_one(cid, self.sample, "short")
+        self.clock.t += 240                                                         # 4 min : refus
+        with self.assertRaisesRegex(Blocked, "start cadence"): self.e.run_one(cid, self.sample, "short")
+        self.clock.t += 60                                                          # 5 min : admis
+        self.e.run_one(cid, self.sample, "short")
+        self.clock.t -= 50                                                          # recul d'horloge : toujours détecté
+        with self.assertRaises(rest.Critical): self.e.run_one(cid, self.sample, "short")
+        self.assertEqual(self.one("SELECT COUNT(*) FROM cadence_fault WHERE cleared=0"), 1)
+
+# --- 4. Encodeur : point de contrôle et échec d'allocation (encodage remplacé par un faux) ----------------------------
+class FakeMeter:
+    def __init__(self, **kw): self.kw = kw
+    def read(self): return reading(now=time.monotonic(), **self.kw)
+    def close(self): pass
+
+class Encoder(unittest.TestCase):
+    def setUp(self):
+        self.enc = load_encoder()
+        self.folder = BASE / uuid.uuid4().hex / uuid.uuid4().hex; self.folder.mkdir(parents=True)
+    def cause(self):
+        return json.loads((self.folder / "resource-stop.json").read_text(encoding="utf-8"))
+    def checkpoint(self, **kw):
+        self.enc.resource_checkpoint(self.folder, P, FakeMeter(**kw), adaptive.checked)
+    def test_n01_checkpoint_encoding_phase(self):
+        self.checkpoint(cpu=100, busy=100, ram=400*MIB)                             # continue
+        with self.assertRaises(SystemExit) as cm: self.checkpoint(ram=250*MIB)
+        self.assertEqual(cm.exception.code, 70)
+        self.assertEqual(self.cause(), {"cause": "ressources", "detail": "RAM 250 Mio < 300 Mio (encodage)"})
+    def test_n02_checkpoint_disk_reserve_and_stop_signal(self):
+        with self.assertRaises(SystemExit): self.checkpoint(free=GIB-1)
+        self.assertIn("espace disque", self.cause()["detail"])
+        (self.folder / "stop.signal").touch()
+        with self.assertRaises(InterruptedError): self.checkpoint()
+    def run_entry(self, error):
+        def fake_encode(frames, output, checkpoint):
+            checkpoint(); raise error
+        with patch("h264_native.require_render_authorization", lambda *a: None), \
+             patch("h264_native.encode_original_frames", fake_encode), \
+             patch("windows_meter.WindowsMeter", lambda: FakeMeter()):
+            self.enc.real_entry(self.folder)
+    def test_n03_allocation_failure_clean_stop(self):
+        for error, detail in ((MemoryError(), "échec d'allocation mémoire (encodage)"),
+                              (OSError("HRESULT 0x8007000E"), "E_OUTOFMEMORY (encodage)")):
+            with self.subTest(error=type(error).__name__):
+                with self.assertRaises(SystemExit) as cm: self.run_entry(error)
+                self.assertEqual(cm.exception.code, 70)
+                self.assertEqual(self.cause(), {"cause": "allocation", "detail": detail})
+                self.assertFalse((self.folder / "trial.mp4").exists())             # aucun trial.mp4
+                (self.folder / "resource-stop.json").unlink()
+    def test_n04_write_error_still_stops_same_classification(self):
+        with self.assertRaises(OSError): self.run_entry(OSError("disque plein"))   # arrêt inchangé (même classement)
+        self.assertEqual(self.cause()["cause"], "écriture")
+    def test_n05_engine_classifies_resource_exit_as_technical(self):
+        self.assertEqual(self.enc.RESOURCE_EXIT, 70)
+        self.assertIn("ENCODER_EXIT", failures.TECHNICAL)
+
+# --- 5. Anti-rejeu : jeton à usage unique, indépendant du délai -------------------------------------------------------
+class Replay(test_a1_auth.Base):
+    REAL_ENABLED = True
+    def test_a01_replayed_token_refused_even_after_5_minutes(self):
+        cid, token, attempt = self.ready_render()
+        self.admit(cid, attempt, token); self.assertEqual(self.state_of(token), "CONSUMED")
+        self.clock.t += 301
+        with self.assertRaises(Blocked): self.admit(cid, attempt, token)
+        self.assertEqual(self.n("SELECT COUNT(*) FROM quiz_admission WHERE attempt=?", (attempt,)), 1)
+    def ready_render(self):
+        self.set_pin(); cid = self.cycle(); token, attempt = self.grant(cid); return cid, token, attempt
+
+# --- 6. Lanceur : causes affichées, RAM minimale, indicateur remis à false --------------------------------------------
+class LauncherCauses(test_a2e2.Launcher):
+    def test_l01_allocation_cause_displayed_flag_reset(self):
+        def render_fail(cid, attempt, token):
+            folder = self.root / attempt; folder.mkdir()
+            (folder / "resource-stop.json").write_text(json.dumps({"cause": "allocation", "detail": "E_OUTOFMEMORY (encodage)"}), encoding="utf-8")
+            raise failures.WorkerFailure("ENCODER_EXIT")
+        ui = test_a2e2.FakeUI([TEST_PIN, TEST_PIN])
+        orig = self.factory
+        def factory(hook=None):
+            make = orig(hook)
+            def build():
+                e = make(); e.render_h264 = render_fail; return e
+            return build
+        with patch.object(self, "factory", factory): code = self.launch(ui)
+        self.assertEqual(code, 1)
+        self.assertIn("Cause précise (encodeur) : allocation : E_OUTOFMEMORY (encodage)", ui.text())
+        self.assertIs(self.flags()["real_render_enabled"], False)
+        self.assertNotIn(TEST_PIN, ui.text())
+        self.assertFalse(list(self.root.rglob("trial.mp4")))
+    def test_l02_success_shows_min_ram(self):
+        ui = test_a2e2.FakeUI([TEST_PIN, TEST_PIN])
+        orig = self.factory
+        def factory(hook=None):
+            make = orig(hook)
+            def build():
+                e = make(); real = e.render_h264
+                def render(cid, attempt, token):
+                    real(cid, attempt, token); e.encoding_min_ram = 900*MIB
+                e.render_h264 = render; return e
+            return build
+        with patch.object(self, "factory", factory): self.assertEqual(self.launch(ui), 0)
+        self.assertIn("RAM minimale mesurée pendant l'encodage : 900 Mio", ui.text())
+    def test_l03_engine_cause_displayed(self):
+        ui = test_a2e2.FakeUI([TEST_PIN, TEST_PIN])
+        orig = self.factory
+        def factory(hook=None):
+            make = orig(hook)
+            def build():
+                e = make()
+                def render(cid, attempt, token): raise rest.ResourcePause("RAM 280 Mio < 300 Mio (encodage)")
+                e.render_h264 = render; return e
+            return build
+        with patch.object(self, "factory", factory): self.assertEqual(self.launch(ui), 1)
+        self.assertIn("RAM 280 Mio < 300 Mio (encodage)", ui.text())
+        self.assertIs(self.flags()["real_render_enabled"], False)
+
+if __name__ == "__main__":
+    unittest.main(verbosity=2)
```