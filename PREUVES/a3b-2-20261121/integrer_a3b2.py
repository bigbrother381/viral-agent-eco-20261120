"""A3b-2 : intégration (remplacements exacts et comptés) dans real_auth.py, rest_state.py et adaptive.py.
Usage : python -IB -X utf8 integrer_a3b2.py"""
import os
from pathlib import Path
HERE = Path(__file__).resolve().parent
os.chdir(HERE.parents[1])

def rep(text, a, b, n=1, where=""):
    assert text.count(a) == n, (where, a[:80], text.count(a)); return text.replace(a, b)

section = (HERE / "section_real_auth.py").read_text(encoding="utf-8")
# 1) le contrôle « anchors » est fait AVANT apply_change (B/C en attente pendant la transaction ancrée)
section = rep(section, "def consume_studio(engine, db, token, *, purpose, subject, binding, epoch):\n",
    "def consume_studio(engine, db, token, *, purpose, subject, binding, epoch, consume=True, anchors_prechecked=False):\n"
    "    \"\"\"consume=False : contrôle seul (préalable). anchors_prechecked=True : appelé DANS anchors.apply_change, où B et C\n"
    "    sont volontairement « en attente » ; le contrôle « anchors » a été fait juste avant par le préalable.\"\"\"\n", where="sig")
section = rep(section, "    for name, check in STUDIO_CHECKS:\n        if not check(ctx):\n            raise Blocked(\"authorization refused: \" + name)\n    if db.execute(\"UPDATE studio_grant",
    "    for name, check in STUDIO_CHECKS:\n        if name == \"anchors\" and anchors_prechecked:\n            continue\n"
    "        if not check(ctx):\n            raise Blocked(\"authorization refused: \" + name)\n    if not consume:\n        return th\n"
    "    if db.execute(\"UPDATE studio_grant", where="loop")
section = rep(section, "# --- répertoire : ajout seul",
    "def precheck_studio(engine, token, **kw):\n"
    "    \"\"\"Tous les contrôles du jeton (dont « anchors »), sans le consommer, juste avant la transaction ancrée.\"\"\"\n"
    "    with engine.safety_tx() as db:\n"
    "        _studio_ready(engine, db)\n"
    "        consume_studio(engine, db, token, epoch=engine.permit(db), consume=False, **kw)\n\n"
    "# --- répertoire : ajout seul", where="pre")
section = rep(section, """    st = _security_state_for_change(engine)
    def journal(db):
        _studio_ready(engine, db)
        epoch = engine.permit(db)
        th = consume_studio(engine, db, token, purpose="approve-kit", subject=kit_sha, binding={"kit_sha": kit_sha}, epoch=epoch)""",
"""    precheck_studio(engine, token, purpose="approve-kit", subject=kit_sha, binding={"kit_sha": kit_sha})
    st = _security_state_for_change(engine)
    def journal(db):
        epoch = engine.permit(db)
        th = consume_studio(engine, db, token, purpose="approve-kit", subject=kit_sha, binding={"kit_sha": kit_sha},
                            epoch=epoch, anchors_prechecked=True)""", where="kit")
section = rep(section, """        th = consume_studio(engine, db, token, purpose="authorize-lot", subject=lot_sha,
                            binding={"kit_sha": kit_sha, "max_videos": n}, epoch=epoch2)""",
"""        th = consume_studio(engine, db, token, purpose="authorize-lot", subject=lot_sha,
                            binding={"kit_sha": kit_sha, "max_videos": n}, epoch=epoch2, anchors_prechecked=True)""", where="lot")
section = rep(section, "    append_repertoire(engine, lines, label=f\"authorize-lot {lot_sha[:12]}\", extra=extra)",
    "    precheck_studio(engine, token, purpose=\"authorize-lot\", subject=lot_sha, binding={\"kit_sha\": kit_sha, \"max_videos\": n})\n"
    "    append_repertoire(engine, lines, label=f\"authorize-lot {lot_sha[:12]}\", extra=extra)", where="lot2")

ra = Path("real_auth.py").read_text(encoding="utf-8")
ra = rep(ra, "def initialize(db):\n    for sql in SCHEMA:\n        db.execute(sql)\n    anchors.initialize(db)\n",
         "def initialize(db):\n    for sql in SCHEMA:\n        db.execute(sql)\n    anchors.initialize(db)\n"
         "    studio_install(db)                              # A3b-2 : contrôle des déclencheurs AVANT recréation\n", where="init")
ra = rep(ra, "        return db.execute(\"UPDATE render_grant SET state='CANCELLED' WHERE state='ISSUED'\").rowcount\n    return 0\n",
         "        return (db.execute(\"UPDATE render_grant SET state='CANCELLED' WHERE state='ISSUED'\").rowcount\n"
         "                + studio_cancel_grants(db))         # A3b-2 : jetons du studio annulés aussi\n    return 0\n", where="cancel")
Path("real_auth.py").write_text(ra.rstrip("\n") + "\n" + section, encoding="utf-8")

rs = Path("rest_state.py").read_text(encoding="utf-8")
rs = rep(rs, "    real_auth.cancel_all(db, reason)\n",
         "    real_auth.cancel_all(db, reason)\n    real_auth.revoke_lots(db, reason)   # A3b-2 : tout STOP révoque les lots du studio\n", where="rest")
Path("rest_state.py").write_text(rs, encoding="utf-8")

ad = Path("adaptive.py").read_text(encoding="utf-8")
ad = rep(ad, "            anchor_check.startup(self)       # A1.2b : réconciliation, renouvellement de C, incident si bloquant\n",
         "            anchor_check.startup(self)       # A1.2b : réconciliation, renouvellement de C, incident si bloquant\n"
         "            real_auth.studio_startup(self)   # A3b-2 : reprise du répertoire, révocations ancrées, concordance\n", where="startup")
ad = rep(ad, "        with self.gate.tx() as db:\n            rest.interrupt_all(db,\"global STOP\")\n",
         "        with self.gate.tx() as db:\n            rest.interrupt_all(db,\"global STOP\")\n"
         "        try:\n            real_auth.anchor_revocations(self)   # A3b-2 : révocation déjà effective ; ancrage B/C\n"
         "        except Exception:\n            pass                                  # retenté avant toute opération du studio\n", where="stop")
ad = rep(ad, "    # --- A1 : autorisation sécurisée (B2) ---------------------------------------------------------------------\n",
         "    # --- A3b-2 : studio (kit approuvé et lots autorisés par PIN ; AUCUN rendu, AUCUNE publication) ---------------\n"
         "    def issue_studio_grant(self, pin, *, purpose, subject, binding):\n"
         "        return real_auth.issue_studio(self, pin, purpose=purpose, subject=subject, binding=binding)\n"
         "    def approve_kit(self, token, kit_bytes):\n        return real_auth.approve_kit(self, token, kit_bytes)\n"
         "    def authorize_lot(self, token, lot_bytes, episodes, scenarios, kit_bytes):\n"
         "        return real_auth.authorize_lot(self, token, lot_bytes, episodes, scenarios, kit_bytes)\n"
         "    def add_scenarios(self, lines):\n        return real_auth.add_scenarios(self, lines)\n"
         "    def reject_scenario(self, scenario_id):\n        return real_auth.reject_scenario(self, scenario_id)\n"
         "    def consume_lot_place(self, lot_sha, episode_sha):\n"
         "        \"\"\"Préparé pour la future admission (A3b-5) : consomme UNE place, sans lancer de rendu.\"\"\"\n"
         "        with self.safety_tx() as db:\n            return real_auth.consume_lot_place(self, db, lot_sha, episode_sha)\n"
         "    def confirm_publication(self, scenario_id, episode_sha, plateforme, confirmation):\n"
         "        return real_auth.confirm_publication(self, scenario_id, episode_sha, plateforme, confirmation)\n\n"
         "    # --- A1 : autorisation sécurisée (B2) ---------------------------------------------------------------------\n", where="api")
Path("adaptive.py").write_text(ad, encoding="utf-8")
print("ok")
