"""A2e-4 : remplacements exacts et comptés (point 1 cadence, point 3 remise à false au démarrage du tableau de bord).
Point 2 : aucune modification (décision de Billel). Usage : python -IBS -X utf8 appliquer_a2e4.py"""
import json, os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[2])

def rep(f, a, b, n=1):
    p = Path(f); t = p.read_text(encoding="utf-8")
    assert t.count(a) == n, (f, a[:70], t.count(a)); p.write_text(t.replace(a, b), encoding="utf-8")

# 1) cadence : règle de VOLUME (décision de Billel, 21/11/2026) ; stages, cycle_max, day_max, 300 s inchangés
rep("adaptive.py", '("hours_between_cycles",6,24),\n                      ("cycles_per_day",1,4),',
    '("hours_between_cycles",0,24),\n                      ("cycles_per_day",1,12),   # A2e-4 : volume seulement (Billel)')
p = Path("policy.json"); conf = json.loads(p.read_text(encoding="utf-8"))
assert conf["hours_between_cycles"] == 6 and conf["cycles_per_day"] == 4
conf["hours_between_cycles"] = 0; conf["cycles_per_day"] = 12
p.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")

# 3) tableau de bord : indicateur remis à false au démarrage si le verrou du journal est libre
D = "tableau_de_bord.py"
rep(D, "def main():\n",
    '''def reset_flag_at_startup(engine):
    """A2e-4 : appelée UNIQUEMENT avec un moteur ouvert, donc verrou OS du journal détenu par ce processus : aucun
    rendu n'est en cours ailleurs. real_render_enabled = true -> false (fonction existante recovery._flags_false).
    Retourne True si l'indicateur a été remis à false ; False s'il l'était déjà (rien n'est écrit)."""
    import eco_mode, recovery
    if eco_mode.load_flags(engine.settings)["real_render_enabled"] is not True:
        return False
    recovery._flags_false(engine)
    return True

def open_and_reset(factory):
    """Ouvre le moteur ; si le verrou est pris (rendu ou autre fenêtre en cours) : refus, RIEN n'est touché.
    Retourne (moteur, erreur, indicateur_remis_a_false)."""
    engine, error = open_engine(factory)
    if engine is None:
        return None, error, False
    try:
        return engine, None, reset_flag_at_startup(engine)
    except Exception:
        engine.close()
        raise

def main():
''')
rep(D, "    engine, error = open_engine(lambda: Engine(", "    engine, error, reset = open_and_reset(lambda: Engine(")
rep(D, "        Dashboard(root, Centre(engine, meter))\n",
    "        centre = Centre(engine, meter)\n"
    "        if reset:\n"
    "            centre.say(\"Information\", \"indicateur remis à false au démarrage (real_render_enabled était true ; \"\n"
    "                                      \"aucun rendu en cours).\")\n"
    "        Dashboard(root, centre)\n")
print("ok")
