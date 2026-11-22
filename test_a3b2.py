"""A3b-2 — approbation du kit et autorisation des lots par PIN (AUCUN rendu, AUCUNE publication automatique).
Tout est de TEST : moteur dans essais\\<hex>\\, PIN de TEST, ancre B dans le dossier temporaire, C en mémoire,
horloge fictive. Les exemples du studio (studio\\exemples\\) sont LUS, jamais modifiés.
Usage : python -IBS -X utf8 test_a3b2.py            (tests)
        python -IBS -X utf8 test_a3b2.py --mutations (mutations en mémoire, témoin non modifié d'abord)"""
import contextlib
import hashlib
import inspect
import io
import json
from pathlib import Path
import sqlite3
import sys
import textwrap
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_a1_2b as T
from test_a1_auth import TEST_PIN, WRONG
from stop_lab import Blocked
import real_auth as RA
import rest_state as rest

EX = HERE / "studio" / "exemples"
F = RA.studio_formats()
KIT = (EX / "kit.json").read_bytes()
EPS = [(EX / n).read_bytes() for n in ("ep-roi-du-miroir.json", "ep-echange-de-voix.json", "ep-couronne-en-fuite.json")]
REP_LINES = [l for l in (EX / "repertoire_scenarios.jsonl").read_bytes().split(b"\n") if l]
sha = lambda b: hashlib.sha256(b).hexdigest()

class Cut(BaseException):
    """Coupure simulée : aucune clause « except Exception » ne la rattrape."""

class Base(T.AB):
    def setUp(self):
        super().setUp()
        self.install(); self.armed()
    def now(self):
        with self.e.gate.connection() as db:
            return int(self.clock.wall())
    def lot(self, eps=None, start=-60, hours=12, **changes):
        cree = self.now() + start
        doc = dict(version=1, lot_id="lot-test-1", kit_sha=sha(KIT), episodes=[sha(e) for e in (eps or EPS)],
                   max_videos=len(eps or EPS), cree_le=RA._utc_text(cree), expire_le=RA._utc_text(cree + hours * 3600))
        doc.update(changes); return F.canonique(doc)
    def grant(self, purpose, subject, binding, pin=TEST_PIN):
        return self.e.issue_studio_grant(pin, purpose=purpose, subject=subject, binding=binding)
    def approve(self, kit=KIT):
        return self.e.approve_kit(self.grant("approve-kit", sha(kit), {"kit_sha": sha(kit)}), kit)
    def scenarios(self, eps=None):
        out = {}
        for ep in eps or EPS:
            e, k = F.verifier_episode(ep, KIT); sig = F.signature_structure(e, k)
            out[sha(ep)] = next(json.loads(l)["id"] for l in REP_LINES if json.loads(l)["signature_structure"] == sig)
        return out
    def authorize(self, lot=None, eps=None, token=None, scenarios=None):
        eps = eps or EPS; lot = lot or self.lot(eps)
        lot_sha, binding = RA.lot_binding(lot)
        token = token or self.grant("authorize-lot", lot_sha, binding)
        return self.e.authorize_lot(token, lot, {sha(e): e for e in eps}, scenarios or self.scenarios(eps), KIT)
    def ready_lot(self):
        self.approve(); self.e.add_scenarios(REP_LINES); return self.authorize()
    def q(self, sql, args=()):
        with self.e.gate.connection() as db: return db.execute(sql, args).fetchall()
    def seq(self): return self.J()["sequence"]
    def rep(self): return (self.e.root / RA.REPERTOIRE_NAME).read_bytes()
    def statut(self, sid):
        return [json.loads(l) for l in self.rep().split(b"\n") if l and json.loads(l)["id"] == sid][-1]["statut"]

class Pin(Base):
    def test_p01_kit_approved_journaled_and_anchored(self):
        s0 = self.seq(); kit_sha = self.approve()
        self.assertEqual(self.q("SELECT kit_sha, sequence FROM kit_approval")[0][:], (kit_sha, s0 + 1))
        self.assertEqual(len(self.q("SELECT 1 FROM event WHERE action='KIT_APPROVED' AND detail=?", (f"kit={kit_sha} sequence={s0+1}",))), 1)
        self.assertIsNone(self.status()); self.assertEqual(self.B()["current"]["sequence"], s0 + 1)   # B confirmé
        self.assertEqual(self.info()["C"]["sequence"], s0 + 1)                                       # C confirmé
    def test_p02_pin_absent_or_wrong(self):
        with self.assertRaisesRegex(Blocked, "invalid"): self.grant("approve-kit", sha(KIT), {"kit_sha": sha(KIT)}, pin=WRONG)
        with self.assertRaisesRegex(Blocked, "exists"): self.e.approve_kit("0" * 64, KIT)
        with self.assertRaisesRegex(Blocked, "malformed"): self.e.approve_kit(None, KIT)
        self.assertEqual(self.q("SELECT COUNT(*) FROM kit_approval")[0][0], 0)
    def test_p03_expired_after_120_s(self):
        tok = self.grant("approve-kit", sha(KIT), {"kit_sha": sha(KIT)}); self.clock.t += RA.GRANT_TTL_SECONDS
        with self.assertRaisesRegex(Blocked, "fresh"): self.e.approve_kit(tok, KIT)
    def test_p04_replayed(self):
        tok = self.grant("approve-kit", sha(KIT), {"kit_sha": sha(KIT)}); self.e.approve_kit(tok, KIT)
        with self.assertRaisesRegex(Blocked, "state"):
            RA.precheck_studio(self.e, tok, purpose="approve-kit", subject=sha(KIT), binding={"kit_sha": sha(KIT)})
    def test_p05_modified_kit(self):
        other = KIT.replace(b'"version":1', b'"version":1 ', 1)                     # 1 octet : autre SHA
        tok = self.grant("approve-kit", sha(KIT), {"kit_sha": sha(KIT)})
        with self.assertRaises(Exception): self.e.approve_kit(tok, other)            # non canonique : refusé
        changed = F.canonique(dict(json.loads(KIT), kit_id="kit-modifie"))
        with self.assertRaisesRegex(Blocked, "subject"): self.e.approve_kit(tok, changed)
        self.approve()
        with self.assertRaisesRegex(Blocked, "kit not approved"):
            self.e.authorize_lot("0" * 64, self.lot(kit_sha=sha(changed)), {}, {}, changed)
    def test_p06_wrong_purpose(self):
        self.approve(); self.e.add_scenarios(REP_LINES)
        lot = self.lot(); lot_sha, binding = RA.lot_binding(lot)
        tok = self.grant("approve-kit", lot_sha, binding)
        with self.assertRaisesRegex(Blocked, "purpose"): self.authorize(lot=lot, token=tok)
    def test_p07_lot_binding_covers_max_videos(self):
        self.approve(); self.e.add_scenarios(REP_LINES)
        lot = self.lot(); lot_sha, _ = RA.lot_binding(lot)
        tok = self.grant("authorize-lot", lot_sha, {"kit_sha": sha(KIT), "max_videos": 1})
        with self.assertRaisesRegex(Blocked, "binding"): self.authorize(lot=lot, token=tok)

class Lots(Base):
    def test_l01_authorized_lot_anchored_with_reserved_scenarios(self):
        s0 = self.seq(); lot_sha = self.ready_lot()
        row = self.q("SELECT max_videos, restant, revoked, sequence FROM lot_authorization")[0]
        self.assertEqual(tuple(row[:3]), (3, 3, 0)); self.assertEqual(row[3], self.seq())
        self.assertEqual(self.q("SELECT COUNT(*) FROM lot_episode WHERE consumed=0")[0][0], 3)
        for sid in self.scenarios().values(): self.assertEqual(self.statut(sid), "reserve")
        self.assertEqual(self.seq(), s0 + 3)                     # kit, ajout des scénarios, lot : 3 séquences ancrées
        self.assertIsNone(self.status())
    def test_l02_expired_too_many_duplicate_quarantine_outside(self):
        self.approve(); self.e.add_scenarios(REP_LINES)
        with self.assertRaisesRegex(Exception, "expiré"): self.authorize(lot=self.lot(start=-13 * 3600))
        with self.assertRaisesRegex(Exception, "lot vide ou trop grand"):
            self.authorize(lot=self.lot(episodes=[f"{i:064x}" for i in range(41)], max_videos=41))
        e0 = sha(EPS[0])
        with self.assertRaisesRegex(Exception, "doublon"): self.authorize(lot=self.lot(episodes=[e0, e0], max_videos=2))
        with self.assertRaisesRegex(Blocked, "closed list"):
            self.e.authorize_lot("0" * 64, self.lot(), {sha(e): e for e in EPS[:2]}, self.scenarios(), KIT)
        orig = F.verifier_resultat_episode
        with patch.object(F, "verifier_resultat_episode", lambda o, k: ("quarantaine", ["test"])), \
             patch.object(RA, "studio_formats", lambda: F):
            with self.assertRaisesRegex(Exception, "quarantaine"): self.authorize()
        self.assertEqual(self.q("SELECT COUNT(*) FROM lot_authorization")[0][0], 0)
    def test_l03_each_place_once_and_no_41st(self):
        lot_sha = self.ready_lot()
        for i, ep in enumerate(EPS):
            self.assertEqual(self.e.consume_lot_place(lot_sha, sha(ep)), 2 - i)
        with self.assertRaisesRegex(Blocked, "no place left"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        self.assertEqual(self.q("SELECT restant FROM lot_authorization")[0][0], 0)
    def test_l04_repeated_and_outside_episode(self):
        lot_sha = self.ready_lot(); self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        with self.assertRaisesRegex(Blocked, "already consumed"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        with self.assertRaisesRegex(Blocked, "already consumed"): self.e.consume_lot_place(lot_sha, "f" * 64)
        self.assertEqual(self.q("SELECT restant FROM lot_authorization")[0][0], 2)
    def test_l05_stop_revokes_and_anchors(self):
        lot_sha = self.ready_lot(); s0 = self.seq()
        self.e.stop("test")
        self.assertEqual(tuple(self.q("SELECT revoked, revoke_anchored FROM lot_authorization")[0]), (1, 1))
        self.assertEqual(self.seq(), s0 + 1); self.assertIsNone(self.status())
        self.armed()
        with self.assertRaisesRegex(Blocked, "revoked"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
    def test_l06_expired_at_consumption_and_kit_unknown(self):
        lot_sha = self.ready_lot(); self.clock.t += 12 * 3600
        with self.assertRaisesRegex(Blocked, "expired"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        with self.assertRaisesRegex(Blocked, "unknown lot"): self.e.consume_lot_place("a" * 64, sha(EPS[0]))
    def test_l07_idempotence(self):
        lot_sha = self.ready_lot()
        with self.assertRaisesRegex(Blocked, "already approved"): self.approve()
        with self.assertRaisesRegex(Blocked, "already authorized"): self.authorize()
        before = (self.rep(), self.seq()); RA.reconcile_repertoire(self.e); RA.reconcile_repertoire(self.e)
        self.assertEqual((self.rep(), self.seq()), before)

class Repertoire(Base):
    def test_r01_rewritten_file_refused(self):
        self.approve(); self.e.add_scenarios(REP_LINES[:1])
        p = self.e.root / RA.REPERTOIRE_NAME; p.write_bytes(p.read_bytes().replace(b"propose", b"publie_"))
        with self.assertRaisesRegex(Blocked, "rewritten|blocked"): self.e.add_scenarios(REP_LINES[1:2])
        self.assertTrue(self.q("SELECT 1 FROM studio_fault WHERE reason LIKE 'répertoire réécrit%'"))
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.e.reject_scenario("s-0001")
    def interrupted(self, step):
        self.approve(); self.e.add_scenarios(REP_LINES[:1]); before = self.rep()
        def cut(s):
            if s == step: raise Cut()
        with patch.object(RA, "_rep_checkpoint", cut), self.assertRaises(Cut):
            self.e.add_scenarios(REP_LINES[1:2])
        self.reboot()                                                                # arrêt brutal puis redémarrage
        self.assertEqual(self.rep(), before)                                         # rien accepté silencieusement
        self.assertEqual(self.q("SELECT state FROM repertoire_log ORDER BY id DESC LIMIT 1")[0][0], "CANCELLED")
        self.assertFalse(self.q("SELECT 1 FROM studio_fault"))
        self.armed(); self.e.add_scenarios(REP_LINES[1:2])                          # reprise : ajouté UNE fois
        self.assertEqual(self.rep().count(b'"id":"s-0002"'), 1); self.assertEqual(self.rep().count(b'"id":"s-0001"'), 1)
    def test_r02_interruption_between_file_and_journal(self): self.interrupted("written")
    def test_r03_interruption_before_writing(self): self.interrupted("pending")
    def test_r04_falsified_statuses(self):
        self.approve()
        with self.assertRaisesRegex(Blocked, "propose"):
            self.e.add_scenarios([F.canonique(dict(json.loads(REP_LINES[0]), statut="reserve"))])
        self.e.add_scenarios(REP_LINES[:1])
        with self.assertRaisesRegex(Blocked, "future phase"): RA.mark_produced(self.e, "s-0001")
        p = self.e.root / RA.REPERTOIRE_NAME
        p.write_bytes(p.read_bytes() + F.canonique(dict(json.loads(REP_LINES[0]), statut="produit")) + b"\n")
        with self.assertRaisesRegex(Blocked, "rewritten|blocked"): self.e.reject_scenario("s-0001")
    def test_r05_dates_from_engine_clock(self):
        self.approve(); self.e.add_scenarios(REP_LINES[:1])
        self.assertEqual(json.loads(self.rep().split(b"\n")[0])["cree_le"], RA._utc_text(self.now()))
    def test_r06_clock_moved_back_refused(self):
        lot_sha = self.ready_lot(); self.clock.t -= 600
        with self.assertRaises(rest.Critical): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        self.assertEqual(self.q("SELECT restant FROM lot_authorization")[0][0], 3)

class Declencheurs(Base):
    def test_t01_deleted_trigger_plus_inserted_row_refused(self):
        lot_sha = self.ready_lot()
        db = sqlite3.connect(self.e.root / "simulation.sqlite")                      # journal de TEST
        db.execute("DROP TRIGGER studio_lot_update"); db.execute("UPDATE lot_authorization SET restant=40, max_videos=40")
        db.commit(); db.close()
        self.reboot(); self.armed()
        self.assertTrue(self.q("SELECT 1 FROM studio_fault WHERE reason LIKE 'déclencheur studio_lot_update%'"))
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.e.consume_lot_place(lot_sha, sha(EPS[0]))
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.approve(KIT)
    def test_t02_direct_writes_refused_by_triggers(self):
        lot_sha = self.ready_lot()
        db = sqlite3.connect(self.e.root / "simulation.sqlite")
        for sql in ("INSERT INTO kit_approval VALUES('x','y',999,1,1)",
                    f"INSERT INTO lot_episode(lot_sha,episode_sha,scenario_id) VALUES('{lot_sha}','{'e'*64}','s-9')",
                    "UPDATE lot_authorization SET restant=restant+1", "UPDATE lot_authorization SET epoch=epoch+1",
                    "UPDATE lot_authorization SET expire=expire+3600", "UPDATE kit_approval SET sequence=sequence",
                    "DELETE FROM lot_episode", "DELETE FROM kit_approval", "UPDATE repertoire_state SET length=0"):
            with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError): db.execute(sql)
        db.close()
        self.e.stop("test")                                                           # lot révoqué : jamais rétabli
        db = sqlite3.connect(self.e.root / "simulation.sqlite")
        with self.assertRaises(sqlite3.IntegrityError): db.execute("UPDATE lot_authorization SET revoked=0")
        db.execute("INSERT INTO studio_fault(at,reason) VALUES('t','défaut de TEST')"); db.commit()
        with self.assertRaises(sqlite3.IntegrityError): db.execute("DELETE FROM studio_fault")
        db.close()
    def test_t03_row_without_anchored_event_detected(self):
        self.approve()
        db = sqlite3.connect(self.e.root / "simulation.sqlite")
        expected = RA._expected_trigger_sql()["studio_kit_insert"]
        db.execute("DROP TRIGGER studio_kit_insert")
        db.execute("INSERT INTO kit_approval VALUES(?,?,?,?,?)", ("b" * 64, "c" * 64, 998, 1, 1))
        db.execute(expected); db.commit(); db.close()                             # déclencheur restauré à l'identique
        self.reboot(); self.armed()
        self.assertTrue(self.q("SELECT 1 FROM studio_fault WHERE reason LIKE 'approbation de kit sans trace%'"))
        with self.assertRaisesRegex(Blocked, "studio blocked"): self.e.add_scenarios(REP_LINES[:1])
    def test_t04_formats_pinned(self):
        with patch.object(RA, "STUDIO_FORMATS_SHA", "0" * 64), self.assertRaisesRegex(Blocked, "formats.py"):
            self.approve()

class Publication(Base):
    def produce(self):
        lot_sha = self.ready_lot(); ep = sha(EPS[0]); sid = self.scenarios()[ep]
        self.e.consume_lot_place(lot_sha, ep)
        with self.e.gate.connection() as db: now = self.e.now(db)
        line = RA._status_line(F, self.rep(), sid, "produit", now)
        RA.append_repertoire(self.e, [line], label="test-produit")                 # chemin INTERNE (phase future simulée)
        return ep, sid
    def test_u01_explicit_confirmation_per_platform(self):
        with self.assertRaisesRegex(Blocked, "not produced"):
            self.e.confirm_publication("s-0001", "a" * 64, "youtube_shorts", f"JE CONFIRME AVOIR PUBLIE {'a'*12} SUR youtube_shorts")
        ep, sid = self.produce()
        with self.assertRaisesRegex(Blocked, "explicit confirmation"): self.e.confirm_publication(sid, ep, "youtube_shorts", "oui")
        with self.assertRaisesRegex(Blocked, "platform"): self.e.confirm_publication(sid, ep, "tiktok", "oui")
        self.e.confirm_publication(sid, ep, "youtube_shorts", f"JE CONFIRME AVOIR PUBLIE {ep[:12]} SUR youtube_shorts")
        self.assertEqual(self.statut(sid), "publie")
        self.assertEqual([tuple(r) for r in self.q("SELECT plateforme FROM publication")], [("youtube_shorts",)])
        self.e.confirm_publication(sid, ep, "facebook_reels", f"JE CONFIRME AVOIR PUBLIE {ep[:12]} SUR facebook_reels")
        self.assertEqual(sorted(r[0] for r in self.q("SELECT plateforme FROM publication")), ["facebook_reels", "youtube_shorts"])
        with self.assertRaises(Exception):
            self.e.confirm_publication(sid, ep, "facebook_reels", f"JE CONFIRME AVOIR PUBLIE {ep[:12]} SUR facebook_reels")
    def test_u02_reserved_is_not_produced(self):
        self.ready_lot(); ep = sha(EPS[0]); sid = self.scenarios()[ep]
        with self.assertRaisesRegex(Blocked, "not produced"):
            self.e.confirm_publication(sid, ep, "youtube_shorts", f"JE CONFIRME AVOIR PUBLIE {ep[:12]} SUR youtube_shorts")

# ----------------------------------------------------------------------------------------------------------------------
def compiled(name, pairs):
    fn = getattr(RA, name); src = textwrap.dedent(inspect.getsource(fn))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable dans {name} : {a!r}")
        src = src.replace(a, b)
    ns = {}; exec(compile(src, f"<mutation {name}>", "exec"), RA.__dict__, ns); return ns[name]

def without_check(name):
    return [patch.object(RA, "STUDIO_CHECKS", [c for c in RA.STUDIO_CHECKS if c[0] != name])]

MUTATIONS = [
    ("expiration du jeton ignorée", lambda: without_check("fresh"), ["Pin.test_p03_expired_after_120_s"]),
    ("usage unique ignoré", lambda: without_check("state"), ["Pin.test_p04_replayed"]),
    ("sujet (kit) ignoré", lambda: without_check("subject"), ["Pin.test_p05_modified_kit"]),
    ("purpose ignoré", lambda: without_check("purpose"), ["Pin.test_p06_wrong_purpose"]),
    ("max_videos non lié", lambda: without_check("binding"), ["Pin.test_p07_lot_binding_covers_max_videos"]),
    ("kit non approuvé accepté", lambda: [patch.object(RA, "authorize_lot", compiled("authorize_lot",
        [('raise Blocked("studio: kit not approved")', "pass")]))], ["Pin.test_p05_modified_kit"]),
    ("verdict « ok » non exigé", lambda: [patch.object(RA, "authorize_lot", compiled("authorize_lot",
        [("F.verifier_episode_dans_lot(lot_bytes, provided[ep_sha], kit_bytes, _utc(now))", "None")]))],
        ["Lots.test_l02_expired_too_many_duplicate_quarantine_outside"]),
    ("place restante ignorée", lambda: [patch.object(RA, "consume_lot_place", compiled("consume_lot_place",
        [('if lot["restant"] < 1:', "if False:"), ("AND restant>0 AND revoked=0", "AND revoked=0")]))],
        ["Lots.test_l03_each_place_once_and_no_41st"]),
    ("consommation répétée acceptée", lambda: [patch.object(RA, "consume_lot_place", compiled("consume_lot_place",
        [("AND episode_sha=? AND consumed=0", "AND episode_sha=?")]))], ["Lots.test_l04_repeated_and_outside_episode"]),
    ("STOP ne révoque plus", lambda: [patch.object(RA, "revoke_lots", lambda db, reason: 0)], ["Lots.test_l05_stop_revokes_and_anchors"]),
    ("révocation non ancrée", lambda: [patch.object(RA, "anchor_revocations", lambda engine: False)], ["Lots.test_l05_stop_revokes_and_anchors"]),
    ("expiration du lot ignorée", lambda: [patch.object(RA, "consume_lot_place", compiled("consume_lot_place",
        [('if not lot["cree"] <= now < lot["expire"]:', "if False:")]))], ["Lots.test_l06_expired_at_consumption_and_kit_unknown"]),
    ("empreinte du répertoire non vérifiée", lambda: [patch.object(RA, "append_repertoire", compiled("append_repertoire",
        [('if (_sha(old), len(old)) != (st["sha"], st["length"]):', "if False:")])),
        patch.object(RA, "reconcile_repertoire", compiled("reconcile_repertoire",
        [('if (_sha(cur), len(cur)) != (st["sha"], st["length"]):', "if False:")])),
        patch.object(RA, "_repertoire_lines", compiled("_repertoire_lines",
        [('failed = (_sha(raw), len(raw)) != (st["sha"], st["length"])', "failed = False")]))],
        ["Repertoire.test_r01_rewritten_file_refused"]),
    ("ajout interrompu non retiré", lambda: [patch.object(RA, "reconcile_repertoire", compiled("reconcile_repertoire",
        [('                _truncate(engine, p["old_length"])\n', "")]))], ["Repertoire.test_r02_interruption_between_file_and_journal"]),
    ("date fournie par le fichier", lambda: [patch.object(RA, "_stamped", lambda line, now: line)], ["Repertoire.test_r05_dates_from_engine_clock"]),
    ("« produit » accepté", lambda: [patch.object(RA, "mark_produced", lambda *a, **k: True)], ["Repertoire.test_r04_falsified_statuses"]),
    ("contrôle des déclencheurs au démarrage supprimé", lambda: [patch.object(RA, "_trigger_problems", lambda db: [])],
        ["Declencheurs.test_t01_deleted_trigger_plus_inserted_row_refused"]),
    ("concordance avec le journal supprimée", lambda: [patch.object(RA, "_concordance", lambda engine, db: [])],
        ["Declencheurs.test_t03_row_without_anchored_event_detected"]),
    ("empreinte de formats.py non vérifiée", lambda: [patch.object(RA, "studio_formats", compiled("studio_formats",
        [("if _sha(raw) != STUDIO_FORMATS_SHA:", "if False:")]))], ["Declencheurs.test_t04_formats_pinned"]),
    ("confirmation explicite ignorée", lambda: [patch.object(RA, "confirm_publication", compiled("confirm_publication",
        [("if confirmation != expected:", "if False:")]))], ["Publication.test_u01_explicit_confirmation_per_platform"]),
]

def run_mutations():
    mod = sys.modules[__name__]; loader = unittest.defaultTestLoader
    names = sorted({n for _, _, ns in MUTATIONS for n in ns})
    r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(unittest.TestSuite(loader.loadTestsFromName(n, mod) for n in names))
    temoin = r.wasSuccessful() and r.testsRun == len(names)
    print(f"{'TÉMOIN OK ' if temoin else 'TÉMOIN EN ÉCHEC'}  tests ciblés non mutés : {r.testsRun - len(r.failures) - len(r.errors)}/{r.testsRun}", flush=True)
    if not temoin: return False
    caught_all = True
    for label, mk, ns in MUTATIONS:
        with contextlib.ExitStack() as st:
            for p in mk(): st.enter_context(p)
            r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(unittest.TestSuite(loader.loadTestsFromName(n, mod) for n in ns))
        caught = len(r.failures) + len(r.errors); caught_all &= bool(caught)
        print(f"{'DÉTECTÉE ' if caught else 'NON DÉTECTÉE'}  {caught}/{r.testsRun}  {label}", flush=True)
    print(f"BILAN : {sum(1 for _ in MUTATIONS) if caught_all else 'incomplet'} / {len(MUTATIONS)}")
    return caught_all

if __name__ == "__main__":
    if "--mutations" in sys.argv:
        sys.exit(0 if run_mutations() else 1)
    unittest.main(verbosity=2)
