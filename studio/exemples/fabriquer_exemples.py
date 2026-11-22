"""Fabrique les exemples canoniques (kit, 3 épisodes, lot, répertoire). Relançable : résultat identique."""
import hashlib
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
import formats as F  # noqa: E402

CODE_RENDU_SHA = "eb7fb15dc5f6e8e8ba74af901c85be865a8a0de22e2eeb93da14c31546a3eb35"  # atelier\chat_lion_miroir.py


def son_sha(nom):
    return hashlib.sha256(("synthese:" + nom).encode()).hexdigest()


GESTES = {
    "marcher": {"vitesse": {"min": 0.5, "max": 3}}, "fuir": {"vitesse": {"min": 2, "max": 6}},
    "sauter": {"hauteur": {"min": 20, "max": 160}}, "bomber-le-torse": {}, "gonfler-la-criniere": {"ampleur": {"min": 0, "max": 1}},
    "rugir": {"force": {"min": 0, "max": 1}}, "regarder-la-camera": {}, "cligner-des-yeux": {}, "trembler": {"force": {"min": 0, "max": 1}},
    "porter-un-objet": {},
}

KIT = {
    "version": 1, "kit_id": "leo-pilote-1", "code_rendu_sha": CODE_RENDU_SHA, "profils": F.PROFIL,
    "gestes": [{"nom": n, "parametres": p} for n, p in GESTES.items()],
    "personnages": [
        {"id": "leo", "couleurs": {"corps": "#f4a340", "criniere": "#b8541f"}, "gestes_autorises": list(GESTES)},
        {"id": "mimi", "couleurs": {"corps": "#a7a9b4"}, "gestes_autorises": ["marcher", "fuir", "sauter", "regarder-la-camera", "cligner-des-yeux", "porter-un-objet"]},
        {"id": "coco", "couleurs": {"corps": "#ffffff", "crete": "#e74c3c"}, "gestes_autorises": ["marcher", "sauter", "rugir", "bomber-le-torse", "regarder-la-camera", "cligner-des-yeux"]},
    ],
    "decors": [{"id": "salon"}, {"id": "ferme-cour"}, {"id": "jardin"}],
    "effets": [{"id": "zoom-avant"}, {"id": "tremblement"}, {"id": "etincelles"}],
    "accessoires": [{"id": "miroir", "etats": []}, {"id": "couronne", "etats": ["portee", "envolee"]}, {"id": "cerf-volant", "etats": ["au-sol", "en-vol"]},
                    {"id": "lampe-torche", "etats": ["allumee", "eteinte"]}, {"id": "ballon-de-baudruche", "etats": ["flotte"]}, {"id": "trophee", "etats": []}],
    "gags": [{"id": "roi-du-miroir", "structure": "fanfaron-puni", "famille": "retournement"},
             {"id": "echange-de-voix", "structure": "voix-inversees", "famille": "absurde"},
             {"id": "couronne-en-fuite", "structure": "objet-emporte", "famille": "poursuite"}],
    "phrases": [
        {"id": "p01", "texte": "Je suis le ROI !", "acteurs_autorises": ["leo"]},
        {"id": "p02", "texte": "GRRR... miaou ?", "acteurs_autorises": ["leo"]},
        {"id": "p03", "texte": "Couic !", "acteurs_autorises": ["mimi"]},
        {"id": "p04", "texte": "Le vrai roi, c'est moi.", "acteurs_autorises": ["mimi"]},
        {"id": "p05", "texte": "Je t'apprends à rugir !", "acteurs_autorises": ["coco"]},
        {"id": "p06", "texte": "COCORICO !", "acteurs_autorises": ["leo", "coco"]},
        {"id": "p07", "texte": "Mais non, regarde...", "acteurs_autorises": ["coco"]},
        {"id": "p08", "texte": "miaou", "acteurs_autorises": ["coco", "leo"]},
        {"id": "p09", "texte": "Personne ne dépasse le roi !", "acteurs_autorises": ["leo"]},
        {"id": "p10", "texte": "Même pas le vent ?", "acteurs_autorises": ["mimi"]},
        {"id": "p11", "texte": "Reviens, majesté !", "acteurs_autorises": ["leo"]},
        {"id": "p12", "texte": "Tiens, ta couronne.", "acteurs_autorises": ["mimi"]},
        {"id": "p13", "texte": "!!!", "acteurs_autorises": ["leo", "mimi", "coco"]},
        {"id": "p14", "texte": "...", "acteurs_autorises": ["leo", "mimi", "coco"]},
        {"id": "p15", "texte": "Merci, Mimi.", "acteurs_autorises": ["leo"]},
    ],
    "paires_interdites": [["p01", "p01"], ["p12", "p09"]],
    "sons": [{"id": n, "type": "synthese", "sha256": son_sha(n)} for n in ("pas", "miaou", "couic", "boing", "cocorico")],
}


def b(debut_s, fin_s):
    return round(debut_s * 30), round(fin_s * 30)


def episode(kit_sha, eid, persos, decor, acc, gag, duree_s, presence, scenes, bulles, camera, sons):
    return {
        "version": 1, "episode_id": eid, "kit_sha": kit_sha, "duree_images": int(duree_s * 30),
        "personnages": persos, "decor": decor, "accessoires": acc, "gag": gag,
        "presence": [{"acteur": a, "debut": d, "fin": f} for a, (d, f) in presence],
        "scenes": [{"acteur": a, "geste": g, "debut": d, "fin": f, "parametres": p} for a, g, (d, f), p in scenes],
        "bulles": [{"acteur": a, "phrase_id": ph, "debut": d, "fin": f} for a, ph, (d, f) in bulles],
        "camera": [{"effet": e, "debut": d, "fin": f} for e, (d, f) in camera],
        "sons": [{"son": s, "instant": int(t * 30)} for s, t in sons],
    }


def construire():
    kit = F.canonique(KIT)
    ks = F.empreinte(kit)
    eps = {
        "ep-roi-du-miroir": episode(ks, "ep-roi-du-miroir", ["leo", "mimi"], "salon", ["miroir", "couronne"], "roi-du-miroir", 14,
            [("leo", b(0, 10.2)), ("mimi", b(6.3, 14))],
            [("leo", "marcher", b(0, 1.6), {"vitesse": 1.5}), ("leo", "gonfler-la-criniere", b(2, 4.2), {"ampleur": 1}),
             ("leo", "rugir", b(4.3, 6), {"force": 0.4}), ("mimi", "marcher", b(6.3, 7.3), {"vitesse": 2}),
             ("leo", "sauter", b(7.6, 8.7), {"hauteur": 120}), ("leo", "fuir", b(8.7, 10.2), {"vitesse": 5}),
             ("mimi", "regarder-la-camera", b(9.4, 10.4), {})],
            [("leo", "p01", b(2.4, 4.3)), ("leo", "p02", b(4.4, 6.2)), ("mimi", "p03", b(7.2, 8.6)), ("mimi", "p04", b(11.8, 14))],
            [("zoom-avant", b(2, 3)), ("tremblement", b(4.5, 5.4))], [("pas", 0.1), ("miaou", 5.25), ("couic", 7.2), ("boing", 7.6)]),
        "ep-echange-de-voix": episode(ks, "ep-echange-de-voix", ["coco", "leo"], "ferme-cour", [], "echange-de-voix", 15,
            [("coco", b(0, 15)), ("leo", b(0, 15))],
            [("coco", "bomber-le-torse", b(0.5, 3), {}), ("leo", "rugir", b(4, 6), {"force": 1}),
             ("coco", "rugir", b(8, 10), {"force": 0.5}), ("leo", "regarder-la-camera", b(12, 15), {}), ("coco", "regarder-la-camera", b(12, 15), {})],
            [("coco", "p05", b(0.5, 3)), ("leo", "p06", b(4, 6)), ("coco", "p07", b(6.2, 8.2)), ("coco", "p08", b(9, 11))],
            [("zoom-avant", b(12, 13))], [("cocorico", 4.2), ("miaou", 9.1)]),
        "ep-couronne-en-fuite": episode(ks, "ep-couronne-en-fuite", ["leo", "mimi"], "jardin", ["couronne", "cerf-volant"], "couronne-en-fuite", 16,
            [("leo", b(0, 16)), ("mimi", b(0, 16))],
            [("leo", "bomber-le-torse", b(0, 2.5), {}), ("leo", "marcher", b(3, 9), {"vitesse": 3}),
             ("mimi", "porter-un-objet", b(10, 13), {}), ("leo", "trembler", b(13, 16), {"force": 0.3})],
            [("leo", "p09", b(0, 2.5)), ("mimi", "p10", b(3, 5)), ("leo", "p11", b(6, 8.5)), ("mimi", "p12", b(10.5, 13)), ("leo", "p15", b(13.5, 16))],
            [], [("pas", 3), ("boing", 12)]),
    }
    eps_octets = {k: F.canonique(v) for k, v in eps.items()}
    lot = {"version": 1, "lot_id": "lot-exemple-1", "kit_sha": ks, "episodes": sorted(F.empreinte(o) for o in eps_octets.values()),
           "max_videos": 3, "cree_le": "2026-11-21T20:00:00Z", "expire_le": "2026-11-22T08:00:00Z"}
    metas = {
        "ep-roi-du-miroir": dict(id="s-0001", resume="Léo se vante devant le miroir, rate son rugissement et fuit devant Mimi.",
                                 personnages=["leo", "mimi"], situation="devant le miroir du salon", chute="Mimi prend la pose royale",
                                 mots_cles=["miroir", "roi", "rugissement", "souris", "fuite"], cree_le="2026-11-21T12:00:00Z",
                                 auteur="terminator", statut="propose"),
        "ep-echange-de-voix": dict(id="s-0002", resume="Coco apprend à Léo à rugir ; leurs voix s'échangent.",
                                   personnages=["coco", "leo"], situation="leçon de rugissement à la ferme", chute="Coco fait miaou",
                                   mots_cles=["voix", "rugir", "cocorico", "lecon", "ferme"], cree_le="2026-11-21T12:00:00Z",
                                   auteur="terminator", statut="propose"),
        "ep-couronne-en-fuite": dict(id="s-0003", resume="Le vent emporte la couronne de Léo ; Mimi la rattrape sans courir.",
                                     personnages=["leo", "mimi"], situation="coup de vent au jardin", chute="Mimi rend la couronne",
                                     mots_cles=["couronne", "vent", "cerf-volant", "jardin", "poursuite"], cree_le="2026-11-21T12:00:00Z",
                                     auteur="akira", statut="propose"),
    }
    rep = b"".join(F.entree_repertoire(metas[k], eps_octets[k], kit) + b"\n" for k in eps)
    return kit, eps_octets, F.canonique(lot), rep


if __name__ == "__main__":
    kit, eps, lot, rep = construire()
    (ICI / "kit.json").write_bytes(kit)
    for k, o in eps.items():
        (ICI / f"{k}.json").write_bytes(o)
    (ICI / "lot.json").write_bytes(lot)
    (ICI / "repertoire_scenarios.jsonl").write_bytes(rep)
    print("kit", F.empreinte(kit))
    for k, o in eps.items():
        print(k, F.empreinte(o), F.verifier_resultat_episode(o, kit))
