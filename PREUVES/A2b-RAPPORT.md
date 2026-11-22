# VIRAL AGENT V1 — A2b simplifiée : outil d'état security_status.py (lecture seule stricte) — rapport (21/11/2026)

Décideur : Billel (feu vert A2b simplifiée ; activation de 24 h reportée en V2 ; A2c NON autorisée) · Coordinateur :
Akira · Préparation : Terminator · Exécutant : Claude Code
Copie : `C:\dev\viral-agent-eco-20261120` · Preuves : `PREUVES\a2b-20261121\` · Référence : A2a-RAPPORT.md `17029a52…e7d7` (vérifié)

**security_status.py n'a JAMAIS été lancé sur la configuration réelle (premier usage réel réservé à Billel). Aucun
PIN ni code personnel ; configure_pin.py et Pilotage-A1 jamais lancés ; aucune écriture dans le Journal Windows ;
aucune ancre B réelle ; real_render_enabled = false ; aucun rendu ; test_25 non exécuté ; aucun commit ni push ; toutes
les sorties dans la copie.** **DÉTECTION, pas PROTECTION.**

---

## 0. Phase 0 (lecture seule)
- Référence A2a conforme. A2a n'ayant pas produit d'inventaire, l'inventaire SHA-256 (14 039 fichiers, `config\` exclu)
  a été comparé à la fin d'A1.2c-3 : seuls écarts = ceux d'A2a (REGLES-VIRAL-AGENT.md `9bb733e2…`, CLAUDE.md et
  AGENTS.md `19c10bda…`, A2a-RAPPORT.md) et le rapport A1.2c-3 ; 0 disparu.
- `config\` et `%LOCALAPPDATA%\ViralAgent` absents ; indicateurs false ; console-locale `cec8c37c…67a7` ; Journal
  Application 41 888 enregistrements, aucune source « ViralAgent ».

## 1. Fichiers (SHA-256 ; diffs : `diffs\` et annexe)
| Fichier | Avant | Après | Lignes | Objet |
|---|---|---|---|---|
| anchors.py | `599894b0…3d11` | `4bc9d9d3…aae9` | +11 −0 | **classe `ReadOnlyAnchorB` seulement** (strictement nécessaire, voir ci-dessous) |
| **security_status.py** (nouveau) | — | `120e71b9…e021` | +138 | l'outil |
| **test_a2b.py** (nouveau) | — | `d291c1d1…d622` | +176 | 10 tests |
Inventaire après : 1 modifié, 2 créés, 0 disparu ; 1 540 fichiers sous `essais\` = dossiers temporaires des tests.
Inchangés (SHA) : eventlog_anchor.py, pipe_controller.py, pilot.py, configure_pin.py, recovery.py, real_auth.py,
adaptive.py, Pilotage-A1.exe, CLAUDE.md, AGENTS.md, REGLES-VIRAL-AGENT.md, console-locale ; C:\dev\CLAUDE.md et
C:\dev\AGENTS.md `25438eb0…`.

**Pourquoi anchors.py a été modifié** : `anchors.assess()` exige une ancre B de type `FileAnchorB`, et `FileAnchorB`
refuse le chemin réel sans armement (A1.2c-2) — or armer est interdit ici. `ReadOnlyAnchorB(FileAnchorB)` : chemin
réel autorisé en lecture SANS armement, `write()` lève `Blocked`, aucun dossier créé, `config\` toujours refusé. Rien
d'autre n'a changé dans anchors.py (diff : 11 lignes ajoutées, 0 retirée).

## 2. security_status.py
- `python -IBS security_status.py console-locale` ; tout autre argument → refus, code 2.
- Base ouverte par URI `file:…?mode=ro` ; aucun Engine, aucun verrou du contrôleur (fonctionne contrôleur ouvert) ;
  une base sans tables de sécurité (cas actuel de console-locale) est évaluée sur une base VIDE EN MÉMOIRE — la vraie
  base n'est jamais modifiée.
- Ancre B : `ReadOnlyAnchorB` ; ancre C : `WindowsEventLog().read()` ; `append()` jamais appelé.
- Calcul : `anchors.assess()` (pur), `real_auth.pin_store_status()` (le fichier du PIN n'est lu que pour son SHA-256),
  `eco_mode.load_flags()` (pas `watch_settings`).
- Affiche : PIN configuré (oui/non, date), PIN bloqué, conformité du fichier du PIN, état des ancres en clair,
  génération et 8 premiers caractères de l'identifiant, nombre d'entrées « ViralAgent » dans C et génération/séquence de
  la dernière, types d'incidents ouverts, les deux indicateurs. Message d'erreur : TYPE de l'erreur seulement.
- Codes : 0 conforme · 1 bloquant (état d'ancre bloquant, fichier du PIN absent/modifié/non enregistré, PIN bloqué) ·
  2 erreur de lecture ou usage refusé.

## 3. Tests (une suite à la fois ; `tests\apres-A2b\`)
**251/251 réussis, 0 échoué, 0 ignoré ; test_25 non exécuté.** RAM libre ≈ 561–623 Mio (sous le seuil de 1 024 Mio exigé
avant un rendu ; aucun rendu ici). Suites 01 à 14 : mêmes résultats qu'en A1.2c-3 (241/241) ; **A2b : 10/10** (4,7 s).

| Exigence | Test | Constat |
|---|---|---|
| N'écrit RIEN : SHA du journal, de B, du fichier PIN ; 0 append sur C ; aucun dossier créé | s01–s05 (`run_untouched` à chaque appel) | identiques ; 0 append |
| Fonctionne avec un contrôleur de test ouvert sur la même base | s01 | oui |
| Aucun secret affiché (sel et empreinte du PIN, enregistrement de secours, code, PIN de test, identifiant complet, SHA du fichier PIN, jetons) | s02 | absents |
| États : conforme, C indisponible, B absente, mixed, divergence, rollback, journal réinitialisé (+ aucune installation, PIN modifié/absent, incidents) | s03, s04, s05 | texte et code corrects (0 ou 1) |
| Journal sans tables de sécurité : non modifié (aucune table, aucun fichier -journal) | s06 | intact |
| Erreur de lecture | s07 | code 2, rien créé |
| Autre essai | s08 | refus, code 2 |
| ReadOnlyAnchorB : write interdit, chemin réel accepté sans armement ni lecture, config refusé | s09 | |
| L'outil n'utilise ni Engine, ni startup/reconcile/record_incident/watch_settings, ni armement, ni append/write/commit (arbre syntaxique) ; `mode=ro` présent | s10 | |
Exécutions intermédiaires conservées : `essai-1-test_a2b.txt` (5 erreurs : mon test lisait le fichier de verrou du
contrôleur ouvert ; on compare désormais sa taille), `essai-2-test_a2b.txt` (2 défauts de mes tests : connexion
fermée trop tôt, liste restaurée par référence), `essai-3-test_a2b.txt` (10/10). L'outil n'a pas changé de
comportement entre ces essais.

**Mutations** (`tests\mutations-A2b.txt`) — **4/4 détectées** : écriture autorisée (base en lecture-écriture et tables
créées : s06) ; appel de startup/reconcile (ajout dans C : s01) ; affichage de l'empreinte (s02) ; indicateurs via
watch_settings (s01). Rejeux : A1.2c-3 7/7 ; A1.2c-2 8/8 ; A1.2c-1 32/32 ; A1.1 13/13 ; A1 30/33 (mêmes 3, expliquées).

## 4. Intégrité des données réelles (`tests\fin-isolation.txt`, `etat\preuve-isolation.txt`)
- `essais\console-locale\simulation.sqlite` : SHA `cec8c37c…67a7` inchangé (calcul d'empreinte seulement, contenu non lu).
- `%LOCALAPPDATA%\ViralAgent` absent ; `config\` absent.
- Journal Windows : aucune source « ViralAgent » (registre) ; **0 entrée « ViralAgent »** (compte seulement) ; 41 888
  enregistrements, comme en phase 0.
- eco_config.json identique ; dossiers protégés et DARKMATTER inchangés ; BigBrother non lu.

## 5. Remarques et limites
- 🟡 V2 — **Lecture d'état, pas preuve** : l'outil lit B, C et le journal, que tout programme du même compte peut
  falsifier de façon cohérente ; un état « conforme » ne prouve pas l'absence d'attaque (DÉTECTION, pas PROTECTION).
- 🟡 V2 — **Coût** : avec le vrai journal, l'ancre C est lue en entier au premier appel (≈ 2 s, ≈ 43 Mio ; mesure
  A1.2c-3), car l'outil est un processus court sans cache préalable.
- 🟡 V2 — **Ancre C réelle non validée par l'outil** : sur la configuration réelle, l'outil n'a jamais tourné (interdit) ;
  son premier usage réel sera celui de Billel.
- 🟡 V2 — **Règle A2a et empreintes** : les règles de la copie interdisent de lire « en brut » console-locale ; les
  missions demandent son SHA-256 pour prouver l'intégrité. J'ai considéré le calcul d'empreinte comme autorisé par la
  mission (contenu jamais lu ni affiché). À confirmer par Billel.
- 🟡 V2 — **Base en cours d'écriture** : une base avec un journal de transaction « chaud » ne peut pas être récupérée en
  lecture seule ; l'outil répondra alors « erreur de lecture » (code 2), sans rien modifier.
- Aucun point 🔴 bloquant identifié.

**ARRÊT.** Contre-audit indépendant de Terminator obligatoire. A2c et les étapes suivantes NON autorisées.

---

## Annexe — diff complet

### anchors.py
```diff
diff --git "a/PREUVES\\a2b-20261121/avant/anchors.py" b/anchors.py
index 43485ce..3d08834 100644
--- "a/PREUVES\\a2b-20261121/avant/anchors.py"
+++ b/anchors.py
@@ -115,6 +115,17 @@ class FileAnchorB:
                 time.sleep(0.02)
         os.replace(tmp, self.path)
 
+class ReadOnlyAnchorB(FileAnchorB):
+    """A2b : ancre B en LECTURE SEULE, pour security_status.py uniquement. Chemin réel autorisé en lecture SANS
+    armement ; write() interdit ; aucune création de dossier ; config\\ toujours refusé."""
+    def __init__(self, path):
+        path = Path(path).resolve()
+        d = CONFIG_DIR.resolve()
+        if path == d or d in path.parents:
+            raise Blocked("anchor B: config directory refused")
+        self.path = path
+    def write(self, data):
+        raise Blocked("anchor B is read-only (security_status)")
 # --- C : Journal d'événements (interface + faux en mémoire) -----------------------------------------------------
 class EventLogAnchor:
     """Interface de l'ancre C (ajout seul). read() -> liste d'entrées, ou None si C est illisible."""
```

### security_status.py
```diff
diff --git a/security_status.py b/security_status.py
new file mode 100644
index 0000000..80d8a2d
--- /dev/null
+++ b/security_status.py
@@ -0,0 +1,138 @@
+"""A2b — État de sécurité de VIRAL AGENT, en LECTURE SEULE STRICTE.
+
+Usage : python -IBS security_status.py console-locale        (tout autre essai est refusé)
+Codes de sortie : 0 conforme · 1 bloquant · 2 erreur de lecture ou usage refusé.
+
+Pourquoi un outil séparé : ouvrir le moteur (Engine) ÉCRIT dans le journal (tables, interrupt_all, watch_settings,
+anchors.startup qui réconcilie B et ajoute dans C) et configure_pin.main() arme les ancres réelles. Ici :
+- base SQLite ouverte en LECTURE SEULE (URI file:…?mode=ro) ; aucun Engine ; aucun verrou du contrôleur
+  (fonctionne même contrôleur ouvert) ; une base sans tables de sécurité est évaluée sur une base vide EN MÉMOIRE ;
+- ancre B : anchors.ReadOnlyAnchorB (lecture seule, SANS armement, aucun dossier créé) ;
+- ancre C : WindowsEventLog.read() uniquement ; append() n'est jamais appelé ;
+- calcul : anchors.assess() (pur : aucun record_incident, aucun reconcile, aucun startup), real_auth.pin_store_status,
+  indicateurs par eco_mode.load_flags (PAS watch_settings).
+Jamais affiché : PIN, sel, empreinte scrypt, enregistrement du code de secours, jeton, contenu de owner_pin.json,
+identifiant d'installation complet, message brut du Journal. Le fichier du PIN n'est lu que pour son SHA-256.
+Usage réel réservé à Billel ou à un auditeur sur mission explicite (REGLES-VIRAL-AGENT.md).
+LIMITE : l'outil constate un état ; il ne protège rien (DÉTECTION, pas PROTECTION).
+"""
+import datetime
+from pathlib import Path
+import sqlite3
+import sys
+import types
+
+HERE = Path(__file__).resolve().parent
+sys.path.insert(0, str(HERE))
+ESSAI = "console-locale"
+
+STATUS_TEXT = {
+    None: "conforme",
+    "no install": "aucune installation de sécurité",
+    "unanchored": "installation sans ancres",
+    "anchors not configured": "ancres non configurées pour une installation ancrée",
+    "journal reset": "journal réinitialisé alors qu'une installation existe",
+    "rollback": "RETOUR EN ARRIÈRE détecté",
+    "divergence": "divergence entre le journal et les ancres",
+    "C unavailable": "ancre C (Journal d'événements) indisponible",
+    "B missing": "ancre B absente",
+    "anchors lost": "ancres B et C absentes",
+    "mixed": "modification interrompue non résolue",
+}
+
+def open_ro(path):
+    """Connexion SQLite en LECTURE SEULE. Échec -> exception (code 2)."""
+    path = Path(path)
+    if not path.is_file():
+        raise FileNotFoundError("journal absent")
+    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=1)
+    db.row_factory = sqlite3.Row
+    return db
+
+def security_db(db):
+    """La base si elle contient les tables de sécurité ; sinon une base VIDE en mémoire (jamais la vraie)."""
+    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
+    if {"security_install", "recovery_registry", "anchor_incident", "pin_registry", "pin_guard"} <= names:
+        return db, True
+    import real_auth
+    mem = sqlite3.connect(":memory:"); mem.row_factory = sqlite3.Row
+    real_auth.initialize(mem)
+    return mem, False
+
+def flags(settings):
+    import eco_mode
+    return eco_mode.load_flags(settings)
+
+def _date(ts):
+    return datetime.datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M") if ts else "?"
+
+def collect(root, pin_store, settings, b_anchor, c_anchor):
+    import anchors, real_auth
+    shim = types.SimpleNamespace(anchors=anchors.Anchors(b_anchor, c_anchor), pin_store=Path(pin_store))
+    db = open_ro(Path(root) / "simulation.sqlite")
+    try:
+        sdb, has_tables = security_db(db)
+        info = anchors.assess(shim, sdb)                         # pur : aucune écriture
+        store = real_auth.pin_store_status(shim, sdb)            # lit le fichier du PIN pour son SHA-256 seulement
+        reg = sdb.execute("SELECT existed,configured_at FROM pin_registry WHERE id=1").fetchone()
+        guard = sdb.execute("SELECT locked FROM pin_guard WHERE id=1").fetchone()
+        incidents = [r[0] for r in sdb.execute("SELECT DISTINCT kind FROM anchor_incident WHERE treated=0 ORDER BY kind")]
+    finally:
+        db.close()
+    entries = c_anchor.read()
+    states = [e for e in (entries or []) if isinstance(e, dict) and type(e.get("generation")) is int]
+    last = states[-1] if states else None
+    top = info.get("top")
+    return dict(status=info["status"], has_tables=has_tables, store=store,
+                configured=bool(reg and reg["existed"]), configured_at=reg["configured_at"] if reg else None,
+                locked=bool(guard and guard["locked"]), J=info["J"], top=top,
+                c_count=None if entries is None else len(entries),
+                c_last=None if last is None else (last["generation"], last.get("sequence")),
+                incidents=incidents, flags=flags(settings))
+
+def render(s):
+    import anchors
+    J = s["J"]
+    lines = [
+        "VIRAL AGENT — état de sécurité (lecture seule)",
+        f"PIN configuré : {'oui, le ' + _date(s['configured_at']) if s['configured'] else 'non'}",
+        f"PIN bloqué : {'oui' if s['locked'] else 'non'}",
+        "Fichier du PIN conforme au journal : " + {None: "oui", "not configured": "sans objet (aucun PIN)",
+            "absent": "NON (absent)", "modified": "NON (modifié)", "unregistered": "NON (non enregistré)"}[s["store"]],
+        f"Ancres : {STATUS_TEXT.get(s['status'], s['status'])}",
+        f"Génération : {J['generation'] if J else '—'} ; installation : {J['install'][:8] + '…' if J else '—'}",
+        "Ancre C : " + ("illisible" if s["c_count"] is None else f"{s['c_count']} entrée(s) « ViralAgent »")
+            + ("" if not s["c_last"] else f" ; dernière : génération {s['c_last'][0]}, séquence {s['c_last'][1]}"),
+        "Incidents ouverts : " + (", ".join(s["incidents"]) if s["incidents"] else "aucun"),
+        f"real_render_enabled : {s['flags']['real_render_enabled']} ; diagnostic_h264_enabled : {s['flags']['diagnostic_h264_enabled']}",
+    ]
+    if not s["has_tables"]:
+        lines += ["Journal sans tables de sécurité (aucune installation enregistrée)."]
+    blocking = (s["status"] in anchors.BLOCKING or s["store"] in ("absent", "modified", "unregistered") or s["locked"])
+    lines += ["RÉSULTAT : " + ("BLOQUANT" if blocking else "conforme")]
+    return lines, (1 if blocking else 0)
+
+def main(argv, *, root=None, pin_store=None, settings=None, b_anchor=None, c_anchor=None, out=print):
+    """Les paramètres nommés ne servent qu'aux tests (données de TEST injectées)."""
+    if len(argv) != 1 or argv[0] != ESSAI:
+        out("Usage : python -IBS security_status.py console-locale (tout autre essai est refusé)")
+        return 2
+    try:
+        import anchors, owner_pin, eco_mode
+        if b_anchor is None:
+            b_anchor = anchors.ReadOnlyAnchorB(anchors.REAL_B_DIR / ESSAI / "anchor-b.json")
+        if c_anchor is None:
+            import eventlog_anchor
+            c_anchor = eventlog_anchor.WindowsEventLog()
+        s = collect(root or HERE / "essais" / ESSAI, pin_store or owner_pin.DEFAULT_STORE, settings or eco_mode.CONFIG,
+                    b_anchor, c_anchor)
+    except Exception as error:
+        out(f"ERREUR DE LECTURE : {type(error).__name__}")
+        return 2
+    lines, code = render(s)
+    for line in lines:
+        out(line)
+    return code
+
+if __name__ == "__main__":
+    sys.exit(main(sys.argv[1:]))
```

### test_a2b.py
```diff
diff --git a/test_a2b.py b/test_a2b.py
new file mode 100644
index 0000000..2425e3a
--- /dev/null
+++ b/test_a2b.py
@@ -0,0 +1,176 @@
+"""Phase A2b — security_status.py : lecture seule stricte. Données de TEST uniquement (journal, ancre B, fichier PIN et
+ancre C de test injectés dans des dossiers temporaires de la copie). Jamais lancé sur la configuration réelle ;
+aucun main() de configure_pin / pipe_controller ; aucun real_anchors ; faux advapi32 de garde pour tout le module."""
+import hashlib
+import json
+from pathlib import Path
+import secrets
+import sqlite3
+import sys
+import unittest
+from unittest.mock import patch
+
+HERE = Path(__file__).resolve().parent
+sys.path.insert(0, str(HERE))
+from test_a1_2b import AB, UI, TEST_PIN
+from test_a1_2c2 import GuardApi
+from stop_lab import Blocked
+import anchors
+import eventlog_anchor as EL
+import recovery_code
+import security_status as SS
+
+_guard = patch.object(EL, "_load_api", lambda: GuardApi())
+def setUpModule(): _guard.start()
+def tearDownModule(): _guard.stop()
+
+def sha(p):
+    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None
+
+class CountingLog(anchors.MemoryEventLog):
+    def __init__(self):
+        super().__init__(); self.appends = 0
+    def append(self, entry):
+        self.appends += 1; super().append(entry)
+
+class Status(AB):
+    def boot(self, create):
+        if not hasattr(self, "C"):
+            self.C = CountingLog(); self.Bpath = self.root / "ancre-b-de-test" / "anchor.json"
+        super().boot(create)
+    def status(self, **kw):
+        out = []
+        code = SS.main(["console-locale"], root=self.root, pin_store=self.pin_store, settings=self.settings,
+                       b_anchor=anchors.ReadOnlyAnchorB(self.Bpath), c_anchor=self.C, out=out.append, **kw)
+        return code, "\n".join(out)
+    def files(self):
+        # le fichier de verrou du contrôleur ouvert est verrouillé (octet) : sa taille fait foi, pas son contenu
+        return {p.relative_to(self.root).as_posix(): (("taille", p.stat().st_size) if p.name.endswith(".owner.lock") else sha(p))
+                for p in sorted(self.root.rglob("*")) if p.is_file()}
+    def run_untouched(self):
+        """Exécute l'outil et prouve qu'il n'a RIEN écrit (journal, B, PIN, dossiers, C)."""
+        before, n = self.files(), self.C.appends
+        entries = json.dumps(self.C.entries)
+        dirs = sorted(str(p) for p in self.root.rglob("*") if p.is_dir())
+        code, text = self.status()
+        self.assertEqual(self.files(), before); self.assertEqual(self.C.appends, n)
+        self.assertEqual(json.dumps(self.C.entries), entries)
+        self.assertEqual(sorted(str(p) for p in self.root.rglob("*") if p.is_dir()), dirs)
+        return code, text
+
+    def test_s01_conform_writes_nothing_controller_open(self):
+        code = self.install()
+        self.assertIsNotNone(self.e)                                              # contrôleur de TEST ouvert
+        rc, text = self.run_untouched()
+        self.assertEqual(rc, 0); self.assertIn("Ancres : conforme", text); self.assertIn("RÉSULTAT : conforme", text)
+        self.assertIn("PIN configuré : oui", text); self.assertIn("PIN bloqué : non", text)
+        self.assertIn("Fichier du PIN conforme au journal : oui", text)
+        J = self.J(); self.assertIn(f"Génération : 1 ; installation : {J['install'][:8]}…", text)
+        self.assertIn("2 entrée(s) « ViralAgent »", text)
+        self.assertIn("real_render_enabled : False ; diagnostic_h264_enabled : False", text)
+
+    def test_s02_no_secret_displayed(self):
+        code = self.install(); self.e.issue_arm_grant(TEST_PIN)
+        rc, text = self.run_untouched()
+        pin = json.loads(self.pin_store.read_text()); J = self.J(); rec = J["recovery"]
+        for secret in (TEST_PIN, pin["salt"], pin["hash"], rec["salt"], rec["hash"], json.dumps(rec),
+                       J["install"], code, code.replace("-", ""), sha(self.pin_store)):
+            self.assertNotIn(secret, text)
+        with self.e.gate.connection() as db: token_hashes = [r[0] for r in db.execute("SELECT token_hash FROM render_grant")]
+        for th in token_hashes: self.assertNotIn(th, text); self.assertNotIn(th[:12], text)
+
+    def test_s03_each_anchor_state(self):
+        cases = []
+        self.install(); cases.append(("conforme", 0))
+        def check(label, expected_text, expected_code):
+            rc, text = self.run_untouched()
+            self.assertIn("Ancres : " + expected_text, text, label); self.assertEqual(rc, expected_code, label)
+            self.assertIn("RÉSULTAT : " + ("BLOQUANT" if expected_code else "conforme"), text)
+        check("conforme", "conforme", 0)
+        saved = list(self.C.entries); self.C.flood()
+        check("C indisponible", "ancre C (Journal d'événements) indisponible", 1)
+        self.C.entries = list(saved)
+        b = self.Bpath.read_bytes(); self.Bpath.unlink()
+        check("B absente", "ancre B absente", 1)
+        self.Bpath.write_bytes(b)
+        data = json.loads(b); data["pending"] = dict(data["current"], recovery=recovery_code.make_record(recovery_code.generate(), 1))
+        self.Bpath.write_text(json.dumps(data), encoding="utf-8")
+        check("mixed", "modification interrompue non résolue", 1)
+        data["pending"] = None; data["current"]["recovery"] = recovery_code.make_record(recovery_code.generate(), 1)
+        self.Bpath.write_text(json.dumps(data), encoding="utf-8")
+        check("divergence", "divergence entre le journal et les ancres", 1)
+        self.Bpath.write_bytes(b)
+        J = self.J(); fake = dict(install=J["install"], generation=2, sequence=2,
+                                  recovery=recovery_code.make_record(recovery_code.generate(), 2))
+        data = json.loads(b); data["current"] = fake; self.Bpath.write_text(json.dumps(data), encoding="utf-8")
+        self.C.inject(dict(fake, status="confirmed", anomalies=[]))
+        check("rollback", "RETOUR EN ARRIÈRE détecté", 1)
+        self.C.entries = list(saved); self.Bpath.write_bytes(b)
+        check("conforme à nouveau", "conforme", 0)
+        self.e.close(); self.journal().unlink(); self.pin_store.unlink(); self.boot(True)
+        check("journal réinitialisé", "journal réinitialisé alors qu'une installation existe", 1)
+
+    def test_s04_no_install_and_pin_incidents(self):
+        rc, text = self.run_untouched()
+        self.assertEqual(rc, 0); self.assertIn("aucune installation de sécurité", text); self.assertIn("PIN configuré : non", text)
+        self.install(); self.pin_store.write_text(self.pin_store.read_text() + " ", encoding="ascii")
+        rc, text = self.run_untouched(); self.assertEqual(rc, 1); self.assertIn("NON (modifié)", text)
+        self.pin_store.unlink(); rc, text = self.run_untouched(); self.assertEqual(rc, 1); self.assertIn("NON (absent)", text)
+
+    def test_s05_locked_pin_and_open_incidents(self):
+        self.install(); self.C.flood()
+        try: self.e.issue_arm_grant(TEST_PIN)
+        except Blocked: pass
+        self.C.entries.clear()
+        rc, text = self.run_untouched()
+        self.assertIn("Incidents ouverts : C unavailable", text)
+        self.assertIn("Ancre C : 0 entrée(s)", text)
+
+    def test_s06_journal_without_security_tables_untouched(self):
+        old = self.root / "ancien"; old.mkdir()
+        db = sqlite3.connect(old / "simulation.sqlite"); db.execute("CREATE TABLE control(id INTEGER, state TEXT)"); db.commit(); db.close()
+        before = sha(old / "simulation.sqlite")
+        out = []
+        rc = SS.main(["console-locale"], root=old, pin_store=old / "pin.json", settings=self.settings,
+                     b_anchor=anchors.ReadOnlyAnchorB(old / "b.json"), c_anchor=anchors.MemoryEventLog(), out=out.append)
+        self.assertEqual(rc, 0); self.assertIn("Journal sans tables de sécurité", "\n".join(out))
+        self.assertEqual(sha(old / "simulation.sqlite"), before)
+        self.assertEqual(sorted(p.name for p in old.iterdir()), ["simulation.sqlite"])   # ni -journal ni tables créés
+        with sqlite3.connect(f"file:{(old / 'simulation.sqlite').as_posix()}?mode=ro", uri=True) as db:
+            self.assertEqual([r[0] for r in db.execute("SELECT name FROM sqlite_master")], ["control"])
+
+    def test_s07_read_errors_exit_2(self):
+        out = []
+        rc = SS.main(["console-locale"], root=self.root / "absent", pin_store=self.pin_store, settings=self.settings,
+                     b_anchor=anchors.ReadOnlyAnchorB(self.Bpath), c_anchor=self.C, out=out.append)
+        self.assertEqual(rc, 2); self.assertTrue(out[0].startswith("ERREUR DE LECTURE"))
+        self.assertFalse((self.root / "absent").exists())
+
+    def test_s08_other_essai_refused(self):
+        for argv in (["autre"], [], ["console-locale", "x"], ["../console-locale"], ["console-locale2"]):
+            out = []
+            self.assertEqual(SS.main(argv, root=self.root, out=out.append), 2); self.assertIn("Usage", out[0])
+
+    def test_s09_readonly_anchor_b(self):
+        b = anchors.ReadOnlyAnchorB(self.Bpath)
+        with self.assertRaisesRegex(Blocked, "read-only"): b.write({"x": 1})
+        self.assertFalse(self.Bpath.exists())
+        real = anchors.ReadOnlyAnchorB(anchors.REAL_B_DIR / "console-locale" / "anchor-b.json")   # sans armement, sans lecture
+        self.assertFalse(anchors.real_anchors_armed())
+        with self.assertRaisesRegex(Blocked, "read-only"): real.write({"x": 1})
+        with self.assertRaisesRegex(Blocked, "config"): anchors.ReadOnlyAnchorB(HERE / "config" / "b.json")
+        self.assertFalse(anchors.REAL_B_DIR.exists())
+        with self.assertRaises(Blocked): anchors.Anchors(b, self.C).b.write({})
+
+    def test_s10_tool_never_uses_engine_or_writers(self):
+        import ast
+        tree = ast.parse((HERE / "security_status.py").read_text(encoding="utf-8"))
+        names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree)
+                 if isinstance(n, (ast.Attribute, ast.Name))}
+        for forbidden in ("Engine", "startup", "reconcile", "record_incident", "watch_settings", "arm_real_anchors",
+                          "real_anchors", "append", "write", "apply_change", "commit"):
+            self.assertNotIn(forbidden, names, forbidden)
+        self.assertIn("mode=ro", (HERE / "security_status.py").read_text(encoding="utf-8"))
+
+if __name__ == "__main__":
+    unittest.main(verbosity=2)
```
