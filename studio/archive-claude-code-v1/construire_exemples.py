"""Construit les exemples canoniques de studio\\exemples\\ (kit, 3 épisodes, lot) à partir de données écrites ici.
Lit atelier\\chat_lion_miroir.py en LECTURE SEULE (empreinte code_rendu_sha). N'écrit que dans studio\\exemples\\.
Usage : python -I studio\\construire_exemples.py"""
from pathlib import Path
import hashlib
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import formats as F

ATELIER = HERE.parent / "atelier" / "chat_lion_miroir.py"
OUT = HERE / "exemples"

def son(i):   # identité provisoire d'un son synthétisé (le contenu réel sera vérifié en A3b-4)
    return {"id": i, "type": "synthese", "sha256": hashlib.sha256(f"synthese:{i}:atelier-a3-proto".encode()).hexdigest()}

KIT = {
    "version": 1, "kit_id": "kit-chat-lion-1",
    "code_rendu_sha": hashlib.sha256(ATELIER.read_bytes()).hexdigest(),
    "profil": F.PROFIL,
    "gestes": [
        {"nom": "marcher", "parametres": {"vitesse": {"min": 1, "max": 10}, "direction": {"min": -1, "max": 1}}},
        {"nom": "trottiner", "parametres": {"vitesse": {"min": 1, "max": 10}, "direction": {"min": -1, "max": 1}}},
        {"nom": "sauter", "parametres": {"hauteur": {"min": 20, "max": 200}}},
        {"nom": "rugir", "parametres": {"force": {"min": 1, "max": 3}}},
        {"nom": "fuir", "parametres": {"vitesse": {"min": 5, "max": 20}, "direction": {"min": -1, "max": 1}}},
        {"nom": "gonfler_criniere", "parametres": {"ampleur": {"min": 100, "max": 160}}},
        {"nom": "se_gonfler", "parametres": {"ampleur": {"min": 100, "max": 140}}},
        {"nom": "regarder_camera", "parametres": {}},
        {"nom": "cligner", "parametres": {}},
    ],
    "personnages": [
        {"id": "chat-lion", "gestes_autorises": ["marcher", "sauter", "rugir", "fuir", "gonfler_criniere", "regarder_camera", "cligner"],
         "couleurs": {"corps": "#f2963a", "criniere": "#b8561e", "museau": "#fce4be"}},
        {"id": "souris", "gestes_autorises": ["trottiner", "regarder_camera", "se_gonfler", "cligner"],
         "couleurs": {"corps": "#9e9eaa", "oreilles": "#f0aaaf"}},
    ],
    "decors": [{"id": "salon-miroir"}, {"id": "cuisine"}],
    "cameras": [{"id": "plan-fixe"}, {"id": "zoom-doux"}, {"id": "tremblement"}],
    "gags": [
        {"id": "roi-du-miroir", "structure": "fanfaron_puni", "gestes": ["marcher", "gonfler_criniere", "rugir", "sauter", "fuir"]},
        {"id": "reflet-copieur", "structure": "quiproquo_reflet", "gestes": ["marcher", "regarder_camera", "gonfler_criniere", "sauter", "fuir"]},
        {"id": "souris-terrible", "structure": "petit_plus_fort", "gestes": ["marcher", "trottiner", "se_gonfler", "sauter", "fuir"]},
    ],
    "phrases": [
        {"id": "je-suis-le-roi", "texte": "Je suis le ROI !", "acteurs_autorises": ["chat-lion"]},
        {"id": "grrr-miaou", "texte": "GRRR... miaou ?", "acteurs_autorises": ["chat-lion"]},
        {"id": "cri", "texte": "!!!", "acteurs_autorises": ["chat-lion", "souris"]},
        {"id": "qui-es-tu", "texte": "Qui es-tu, beau lion ?", "acteurs_autorises": ["chat-lion"]},
        {"id": "il-me-copie", "texte": "Il me copie !", "acteurs_autorises": ["chat-lion"]},
        {"id": "au-secours", "texte": "Au secours !", "acteurs_autorises": ["chat-lion"]},
        {"id": "couic", "texte": "Couic !", "acteurs_autorises": ["souris"]},
        {"id": "silence", "texte": "...", "acteurs_autorises": ["souris", "chat-lion"]},
        {"id": "bouh", "texte": "Bouh !", "acteurs_autorises": ["souris"]},
        {"id": "vrai-roi", "texte": "Le vrai roi, c'est moi.", "acteurs_autorises": ["souris"]},
    ],
    "paires_interdites": [["vrai-roi", "je-suis-le-roi"], ["bouh", "je-suis-le-roi"], ["au-secours", "je-suis-le-roi"]],
    "sons": [son(i) for i in ("melodie", "pas", "scintillement", "grrr", "miaou", "couic", "boing", "whoosh")],
}

def episode(kit_sha, episode_id, duree, personnages, decor, presence, scenes, bulles, camera, sons, gag, structure):
    return {"version": 1, "episode_id": episode_id, "kit_sha": kit_sha, "duree_images": duree, "personnages": personnages,
            "decor": decor,
            "presence": [{"acteur": a, "debut": d, "fin": f} for a, d, f in presence],
            "scenes": [{"acteur": a, "debut": d, "fin": f, "geste": g, "parametres": p} for a, d, f, g, p in scenes],
            "bulles": [{"acteur": a, "debut": d, "fin": f, "phrase_id": ph} for a, d, f, ph in bulles],
            "camera": [{"debut": d, "fin": f, "id": i} for d, f, i in camera],
            "sons": [{"instant": t, "id": i} for t, i in sons],
            "gag": {"id": gag, "structure": structure}}

def episodes(kit_sha):
    C, S = "chat-lion", "souris"
    e1 = episode(kit_sha, "ep-roi-du-miroir", 420, [C, S], "salon-miroir", [(C, 0, 300), (S, 189, 420)],
        [(C, 0, 48, "marcher", {"vitesse": 4, "direction": 1}), (C, 57, 84, "gonfler_criniere", {"ampleur": 138}),
         (C, 64, 68, "cligner", {}), (C, 129, 151, "rugir", {"force": 3}), (S, 189, 210, "trottiner", {"vitesse": 6, "direction": -1}),
         (C, 228, 252, "sauter", {"hauteur": 120}), (C, 261, 300, "fuir", {"vitesse": 14, "direction": -1}),
         (S, 282, 312, "regarder_camera", {}), (S, 318, 342, "se_gonfler", {"ampleur": 130})],
        [(C, 75, 129, "je-suis-le-roi"), (C, 132, 189, "grrr-miaou"), (S, 192, 234, "couic"), (C, 234, 270, "cri"),
         (S, 300, 336, "silence"), (S, 345, 417, "vrai-roi")],
        [(48, 126, "zoom-doux"), (129, 153, "tremblement"), (228, 243, "tremblement")],
        [(0, "melodie"), (3, "pas"), (80, "scintillement"), (130, "grrr"), (156, "miaou"), (216, "couic"), (228, "boing"), (262, "whoosh")],
        "roi-du-miroir", "fanfaron_puni")
    e2 = episode(kit_sha, "ep-reflet-copieur", 300, [C], "salon-miroir", [(C, 0, 300)],
        [(C, 0, 45, "marcher", {"vitesse": 3, "direction": 1}), (C, 50, 80, "regarder_camera", {}), (C, 82, 88, "cligner", {}),
         (C, 90, 120, "gonfler_criniere", {"ampleur": 120}), (C, 150, 175, "sauter", {"hauteur": 90}),
         (C, 240, 300, "fuir", {"vitesse": 12, "direction": -1})],
        [(C, 50, 115, "qui-es-tu"), (C, 125, 178, "il-me-copie"), (C, 240, 290, "au-secours")],
        [(50, 120, "zoom-doux")],
        [(2, "pas"), (52, "miaou"), (150, "boing"), (241, "whoosh")],
        "reflet-copieur", "quiproquo_reflet")
    e3 = episode(kit_sha, "ep-souris-terrible", 360, [C, S], "cuisine", [(C, 0, 300), (S, 90, 360)],
        [(C, 0, 60, "marcher", {"vitesse": 3, "direction": 1}), (C, 60, 90, "gonfler_criniere", {"ampleur": 150}),
         (S, 90, 120, "trottiner", {"vitesse": 5, "direction": -1}), (S, 150, 180, "se_gonfler", {"ampleur": 120}),
         (C, 200, 225, "sauter", {"hauteur": 150}), (C, 230, 300, "fuir", {"vitesse": 18, "direction": -1}),
         (S, 300, 340, "regarder_camera", {})],
        [(C, 60, 115, "je-suis-le-roi"), (S, 150, 190, "bouh"), (C, 200, 250, "au-secours"), (S, 290, 358, "vrai-roi")],
        [(0, 360, "plan-fixe"), (200, 215, "tremblement")],
        [(0, "melodie"), (150, "grrr"), (200, "boing"), (231, "whoosh")],
        "souris-terrible", "petit_plus_fort")
    return [e1, e2, e3]

def main():
    OUT.mkdir(exist_ok=True)
    kit_raw = F.canonical(KIT); (OUT / "kit.json").write_bytes(kit_raw)
    kit = F.verifier_kit(kit_raw)
    shas = []
    for n, ep in enumerate(episodes(kit.sha), 1):
        raw = F.canonical(ep); (OUT / f"episode-{n}.json").write_bytes(raw); shas.append(F.empreinte(raw))
        print(f"episode-{n}.json  {F.empreinte(raw)}  {F.verifier_resultat_episode(raw, kit)['verdict']}")
    lot = {"version": 1, "lot_id": "lot-exemple-1", "kit_sha": kit.sha, "episodes": shas, "max_videos": len(shas),
           "cree_le": "2026-11-21T13:00:00Z", "expire_le": "2026-11-22T01:00:00Z"}
    (OUT / "lot.json").write_bytes(F.canonical(lot))
    print(f"kit.json  {kit.sha}")
    print(f"lot.json  {F.empreinte(F.canonical(lot))}")

if __name__ == "__main__":
    main()
