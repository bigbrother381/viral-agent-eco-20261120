"""Mutations A3b-1 : chaque mutation casse volontairement UNE règle de formats.py ; les tests doivent échouer.
Les copies mutées vivent dans un dossier temporaire ; formats.py n'est jamais modifié."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
SI_FAUX = lambda marque: (re.compile(r"if .*:  # " + marque), f"if False:  # {marque}")
MUTATIONS = [
    ("canonicite non verifiee", [SI_FAUX("CANONIQUE")]),
    ("liste blanche des gestes ignoree", [SI_FAUX("LISTE_BLANCHE_GESTES")]),
    ("bornes ignorees", [SI_FAUX("BORNES")]),
    ("banque de phrases ignoree", [SI_FAUX("BANQUE_PHRASES")]),
    ("paires interdites ignorees", [SI_FAUX("PAIRES_INTERDITES")]),
    ("acteur a l'ecran ignore", [SI_FAUX("ACTEUR_ECRAN")]),
    ("expiration ignoree", [SI_FAUX("EXPIRATION")]),
    ("liste fermee ignoree", [SI_FAUX("LISTE_FERMEE")]),
    ("doublons acceptes", [SI_FAUX("DOUBLONS")]),
    ("ok par defaut", [(re.compile(r'return "quarantaine", \[f"vérification non tranchable.*'), 'return "ok", []'),
                       (re.compile(r'raisons\.append\(f"règle non tranchable.*'), "pass"),
                       (re.compile(r'return "quarantaine", \["contrôle incomplet"\]'), 'return "ok", []')]),
    ("kit_sha ignore", [SI_FAUX("KIT_SHA")]),
    ("taille max ignoree", [SI_FAUX("TAILLE")]),
    ("seuil Jaccard ignore", [SI_FAUX("JACCARD")]),
    ("fenetre 60 jours ignoree", [(re.compile(r' and _date\(l\["cree_le"\], ""\) >= limite:  # FENETRE_60'), ":  # FENETRE_60")]),
    ("reecriture du repertoire acceptee", [SI_FAUX("AJOUT_SEUL")]),
    ("chevauchement de bulles ignore", [(re.compile(r'if b\["debut"\] < a\["fin"\]:'), "if False:")]),
    ("resultat ok non exige avant rendu", [SI_FAUX("RESULTAT_OK_EXIGE")]),
    ("identifiant deja utilise accepte", [(re.compile(r'if c\["id"\] in dernier:  # ID_NEUF'), "if False:  # ID_NEUF"),
                                          (re.compile(r'if l\["statut"\] == "rejete":\n            continue'),
                                           'if l["statut"] == "rejete" or l["id"] == c["id"]:\n            continue')]),
    ("champs figes ignores au changement de statut", [SI_FAUX("CHAMPS_FIGES")]),
    ("transitions de statut ignorees", [SI_FAUX("TRANSITIONS")]),
    ("duree 5-60 s ignoree", [(re.compile(r"if not DUREE_MIN_IMAGES <= e\[\"duree_images\"\] <= DUREE_MAX_IMAGES:"), "if False:")]),
    # A3b-2-CORRECTIFS R2 (ajouts demandés par Terminator)
    ("filtre URL/@/telephone supprime", [(re.compile(r" or INTERDIT_TEXTE\.search\(t\)"), "")]),
    ("validite de 12 h ignoree", [(re.compile(r" or \(expire - cree\)\.total_seconds\(\) > MAX_LOT_DUREE_S"), "")]),
    ("lot de plus de 40 accepte", [(re.compile(r"if not 1 <= len\(eps\) <= MAX_LOT_EPISODES:"), "if not 1 <= len(eps):")]),
    ("signature dependante des noms", [(re.compile(r'gestes = \[s\["geste"\] for s in sorted'),
                                        'gestes = [s["acteur"] + s["geste"] for s in sorted')]),
    ("regle de plus de 3 bulles en 5 s supprimee", [(re.compile(r"> 3 for d in debuts\)"), "> 99 for d in debuts)")]),
]


def main():
    source = (ICI / "formats.py").read_text(encoding="utf-8")
    resultats, echecs = [], 0
    for nom, regles in [("TEMOIN (aucune mutation : les tests doivent PASSER)", [])] + MUTATIONS:
        mute = source
        for motif, rempl in regles:
            mute, n = motif.subn(rempl, mute)
            if n == 0:
                raise SystemExit(f"mutation introuvable : {nom}")
        with tempfile.TemporaryDirectory() as d:
            for f in ("test_a3b1.py",):
                shutil.copy(ICI / f, d)
            shutil.copytree(ICI / "exemples", Path(d) / "exemples", ignore=shutil.ignore_patterns("__pycache__"))
            (Path(d) / "formats_mute.py").write_text(mute, encoding="utf-8")
            env = dict(os.environ, A3B1_MODULE="formats_mute", PYTHONDONTWRITEBYTECODE="1")
            # les exemples importent « formats » : on fournit le module muté sous ce nom aussi
            (Path(d) / "formats.py").write_text(mute, encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", "test_a3b1.py"], cwd=d, env=env, capture_output=True, text=True)
        detectee = r.returncode != 0
        if not regles:
            if detectee:
                raise SystemExit("le témoin échoue : le lanceur de mutations est cassé\n" + r.stdout + r.stderr)
            resultats.append("TÉMOIN OK   copie non mutée : tests verts")
            continue
        echecs += not detectee
        resultats.append(f"{'DÉTECTÉE ' if detectee else 'NON DÉTECTÉE'}  {nom}")
    print("\n".join(resultats))
    print(f"\nMutations détectées : {len(MUTATIONS) - echecs}/{len(MUTATIONS)}")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
