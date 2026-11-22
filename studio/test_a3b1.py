"""Tests A3b-1 (bibliothèque standard ; aucune donnée réelle, tout en mémoire ou en dossier temporaire)."""
import copy
import datetime as dt
import json
import os
import sys
import unittest
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
sys.path.insert(0, str(ICI / "exemples"))
F = __import__(os.environ.get("A3B1_MODULE", "formats"))
import fabriquer_exemples as X  # noqa: E402

X.F = F
MAINTENANT = dt.datetime(2026, 11, 21, 21, 0, tzinfo=dt.timezone.utc)
C = F.canonique


def charge(o):
    return json.loads(o.decode("utf-8"))


class Base(unittest.TestCase):
    def setUp(self):
        self.kit, self.eps, self.lot, self.rep = X.construire()
        self.ep = self.eps["ep-roi-du-miroir"]

    def ep_modifie(self, f, kit=None):
        e = charge(self.ep)
        f(e)
        return C(e)

    def kit_modifie(self, f):
        k = charge(self.kit)
        f(k)
        return C(k)

    def refuse(self, motif, fn, *a):
        with self.assertRaisesRegex(F.Refus, motif):
            fn(*a)

    def resultat(self, octets, kit=None):
        return F.verifier_resultat_episode(octets, kit or self.kit)


class Exemples(Base):
    def test_exemples_acceptes(self):
        F.verifier_kit(self.kit)
        for o in self.eps.values():
            self.assertEqual(self.resultat(o), ("ok", []))
            self.assertTrue(F.verifier_episode_dans_lot(self.lot, o, self.kit, MAINTENANT))
        self.assertEqual(len(F.lire_repertoire(self.rep)), 3)

    def test_fichiers_exemples_sur_disque_identiques(self):
        d = ICI / "exemples"
        self.assertEqual((d / "kit.json").read_bytes(), self.kit)
        self.assertEqual((d / "lot.json").read_bytes(), self.lot)
        self.assertEqual((d / "repertoire_scenarios.jsonl").read_bytes(), self.rep)
        for k, o in self.eps.items():
            self.assertEqual((d / f"{k}.json").read_bytes(), o)


class Refus(Base):
    def test_un_octet_modifie(self):
        mod = self.ep.replace(b'"vitesse":5', b'"vitesse":4')
        self.assertNotEqual(mod, self.ep)
        self.refuse("liste fermée", F.verifier_episode_dans_lot, self.lot, mod, self.kit, MAINTENANT)
        kit2 = self.kit.replace(b"Couic !", b"Couic ?")
        self.refuse("autre kit", F.verifier_episode, self.ep, kit2)

    def test_json_non_canonique(self):
        self.refuse("non canonique", F.verifier_episode, self.ep.replace(b'{"', b'{ "', 1), self.kit)
        self.refuse("non canonique", F.verifier_kit, json.dumps(charge(self.kit), indent=1).encode())

    def test_nan_interdit(self):
        self.refuse("NaN|illisible", F.lire, b'{"a":NaN}', 100)

    def test_trop_gros(self):
        self.refuse("trop gros", F.verifier_episode, self.ep + b" " * 300_000, self.kit)

    def test_geste_absent_du_kit(self):
        self.refuse("geste absent du kit", F.verifier_episode, self.ep_modifie(lambda e: e["scenes"][0].update(geste="voler")), self.kit)

    def test_geste_non_autorise_pour_acteur(self):
        self.refuse("non autorisé pour cet acteur", F.verifier_episode,
                    self.ep_modifie(lambda e: e["scenes"][3].update(geste="rugir", parametres={})), self.kit)

    def test_parametre_hors_bornes(self):
        self.refuse("hors bornes", F.verifier_episode, self.ep_modifie(lambda e: e["scenes"][4]["parametres"].update(hauteur=999)), self.kit)
        self.refuse("paramètre inconnu", F.verifier_episode, self.ep_modifie(lambda e: e["scenes"][4]["parametres"].update(vol=1)), self.kit)

    def test_phrase_absente_ou_non_autorisee(self):
        self.refuse("absente de la banque", F.verifier_episode, self.ep_modifie(lambda e: e["bulles"][0].update(phrase_id="p99")), self.kit)
        self.refuse("non autorisée pour cet acteur", F.verifier_episode, self.ep_modifie(lambda e: e["bulles"][0].update(phrase_id="p03")), self.kit)

    def test_bulle_sans_acteur_a_l_ecran(self):
        def f(e):
            e["bulles"][3].update(acteur="mimi", debut=30, fin=120, phrase_id="p04")
            e["bulles"].sort(key=lambda b: b["debut"])
        self.refuse("sans acteur à l'écran", F.verifier_episode, self.ep_modifie(f), self.kit)

    def test_paire_interdite(self):
        e = charge(self.eps["ep-couronne-en-fuite"])
        e["bulles"][4] = {"acteur": "leo", "phrase_id": "p09", "debut": 405, "fin": 480}
        self.refuse("paire de phrases interdite", F.verifier_episode, C(e), self.kit)

    def test_texte_avec_url_ou_arobase(self):
        for t in ("Va sur www.exemple.com", "Écris à leo@chat", "Appelle 06 12 34 56 78"):
            kit = self.kit_modifie(lambda k: k["phrases"][0].update(texte=t))
            self.refuse("texte refusé", F.verifier_kit, kit)

    def test_identifiants_invalides(self):
        for mauvais in ("..\\leo", "Leo", "a/b", ""):
            self.refuse("identifiant invalide", F.verifier_episode, self.ep_modifie(lambda e: e.update(episode_id=mauvais)), self.kit)

    def test_episode_d_un_autre_kit(self):
        self.refuse("autre kit", F.verifier_episode, self.ep_modifie(lambda e: e.update(kit_sha="0" * 64)), self.kit)

    def test_signature_fournie_refusee(self):
        self.refuse("jamais être fournie", F.verifier_episode, self.ep_modifie(lambda e: e.update(signature_structure="0" * 64)), self.kit)
        self.refuse("jamais être fournie", F.entree_repertoire, {"signature_structure": "x"}, self.ep, self.kit)

    def test_champ_inconnu(self):
        self.refuse("champs attendus", F.verifier_episode, self.ep_modifie(lambda e: e.update(texte_libre="coucou")), self.kit)


class Lot(Base):
    def lot_mod(self, **chg):
        l = charge(self.lot)
        l.update(chg)
        return C(l)

    def test_lot_expire_ou_futur(self):
        self.refuse("expiré", F.verifier_lot, self.lot, F.empreinte(self.kit), MAINTENANT + dt.timedelta(days=1))
        self.refuse("expiré", F.verifier_lot, self.lot, F.empreinte(self.kit), MAINTENANT - dt.timedelta(days=1))

    def test_validite_plus_de_12h(self):
        self.refuse("durée de validité", F.verifier_lot, self.lot_mod(expire_le="2026-11-22T09:00:00Z"), F.empreinte(self.kit), MAINTENANT)

    def test_lot_vide_ou_trop_grand(self):
        self.refuse("vide ou trop grand", F.verifier_lot, self.lot_mod(episodes=[], max_videos=0), F.empreinte(self.kit), MAINTENANT)
        grand = [f"{i:064x}" for i in range(41)]
        self.refuse("vide ou trop grand", F.verifier_lot, self.lot_mod(episodes=grand, max_videos=41), F.empreinte(self.kit), MAINTENANT)

    def test_doublon(self):
        l = charge(self.lot)
        eps = l["episodes"] + l["episodes"][:1]
        self.refuse("doublon", F.verifier_lot, self.lot_mod(episodes=eps, max_videos=4), F.empreinte(self.kit), MAINTENANT)

    def test_episode_hors_liste(self):
        l = charge(self.lot)
        reste = [s for s in l["episodes"] if s != F.empreinte(self.ep)]
        lot2 = self.lot_mod(episodes=reste, max_videos=2)
        self.refuse("liste fermée", F.verifier_episode_dans_lot, lot2, self.ep, self.kit, MAINTENANT)

    def test_rendu_exige_resultat_ok(self):
        e = charge(self.ep)
        e["bulles"][0]["fin"] = e["bulles"][0]["debut"] + 20  # bulle trop courte : quarantaine
        ep_q = C(e)
        self.assertEqual(self.resultat(ep_q)[0], "quarantaine")
        l = charge(self.lot)
        l["episodes"] = sorted(set(l["episodes"]) - {F.empreinte(self.ep)} | {F.empreinte(ep_q)})
        self.refuse("non « ok »", F.verifier_episode_dans_lot, C(l), ep_q, self.kit, MAINTENANT)

    def test_lot_autre_kit(self):
        self.refuse("autre kit", F.verifier_lot, self.lot, "0" * 64, MAINTENANT)

    def test_max_videos_incoherent(self):
        self.refuse("max_videos", F.verifier_lot, self.lot_mod(max_videos=40), F.empreinte(self.kit), MAINTENANT)


class Quarantaine(Base):
    def q(self, f, motif):
        statut, raisons = self.resultat(self.ep_modifie(f))
        self.assertEqual(statut, "quarantaine", raisons)
        self.assertTrue(any(motif in r for r in raisons), raisons)

    def test_meme_phrase_deux_fois(self):
        self.q(lambda e: e["bulles"][3].update(phrase_id="p03"), "même phrase")

    def test_bulles_qui_se_chevauchent(self):
        self.q(lambda e: e["bulles"][1].update(debut=100), "chevauchent")

    def test_acteur_absent_pendant_geste(self):
        self.q(lambda e: e["scenes"][0].update(debut=320, fin=330), "absent pendant son geste")

    def test_duree_trop_courte(self):
        def f(e):
            e["duree_images"] = 140
            e["presence"] = [{"acteur": "leo", "debut": 0, "fin": 140}]
            e["personnages"] = ["leo"]
            e["scenes"] = [e["scenes"][0]]
            e["bulles"] = [{"acteur": "leo", "phrase_id": "p01", "debut": 60, "fin": 130}]
            e["camera"], e["sons"] = [], []
        self.q(f, "durée")

    def test_plus_de_3_bulles_en_5s(self):
        def f(e):
            e["bulles"] = [{"acteur": "leo", "phrase_id": p, "debut": d, "fin": d + 50}
                           for p, d in (("p13", 0), ("p14", 40), ("p13", 80), ("p14", 120))]
        self.q(f, "plus de 3 bulles")

    def test_bulle_trop_courte(self):
        self.q(lambda e: e["bulles"][0].update(fin=e["bulles"][0]["debut"] + 20), "trop peu de temps")

    def test_doute_jamais_ok_par_defaut(self):
        original = F._present

        def panne(*a):
            raise RuntimeError("règle non tranchable")
        F._present = panne
        try:
            statut, raisons = F.verifier_resultat_episode(self.ep, self.kit)
        except F.Refus:
            statut, raisons = "refus", []
        finally:
            F._present = original
        self.assertEqual(statut, "quarantaine")

    def test_doute_phase_resultat_jamais_ok(self):
        original = F.IPS
        F.IPS = "panne"
        try:
            statut, raisons = F.verifier_resultat_episode(self.ep, self.kit)
        finally:
            F.IPS = original
        self.assertEqual(statut, "quarantaine", raisons)


class Signature(Base):
    def test_identique_si_seules_couleurs_ou_noms_changent(self):
        e1, k1 = F.verifier_episode(self.ep, self.kit)
        kit2 = self.kit_modifie(lambda k: (k["personnages"][0]["couleurs"].update(corps="#123456"), k.update(kit_id="autre-nom")))
        ep2 = self.ep_modifie(lambda e: e.update(episode_id="autre-episode", kit_sha=F.empreinte(kit2)))
        e2, k2 = F.verifier_episode(ep2, kit2)
        self.assertEqual(F.signature_structure(e1, k1), F.signature_structure(e2, k2))

    def test_differente_si_structure_change(self):
        e1, k1 = F.verifier_episode(self.ep, self.kit)
        kit2 = self.kit_modifie(lambda k: k["gags"][0].update(structure="autre-structure"))
        e2, k2 = F.verifier_episode(self.ep_modifie(lambda e: e.update(kit_sha=F.empreinte(kit2))), kit2)
        self.assertNotEqual(F.signature_structure(e1, k1), F.signature_structure(e2, k2))


class Repertoire(Base):
    def candidat(self, ep_key="ep-roi-du-miroir", **meta):
        base = dict(id="s-0100", resume="Nouvelle histoire de test.", personnages=["mimi"], situation="test",
                    chute="une chute inédite", mots_cles=["alpha", "beta", "gamma", "delta", "epsilon"],
                    cree_le="2026-11-21T20:00:00Z", auteur="terminator", statut="propose")
        base.update(meta)
        return F.entree_repertoire(base, self.eps[ep_key], self.kit)

    def ligne_ancienne(self, jours):
        l = charge(self.rep.split(b"\n")[0])
        date = (MAINTENANT - dt.timedelta(days=jours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        l.update(cree_le=date)
        return C(l) + b"\n"

    def test_meme_structure_moins_de_60_jours_refus(self):
        statut, _ = F.verifier_nouveaute(self.candidat(), self.rep, MAINTENANT)
        self.assertEqual(statut, "refus")

    def test_meme_structure_plus_de_60_jours_ok(self):
        statut, r = F.verifier_nouveaute(self.candidat(), self.ligne_ancienne(61), MAINTENANT)
        self.assertEqual(statut, "ok", r)

    def test_meme_personnage_famille_chute_quarantaine(self):
        c = self.candidat("ep-couronne-en-fuite", id="s-0200", personnages=["leo", "mimi"], chute="MIMI REND LA COURONNE")
        rep = self.rep.split(b"\n")[0] + b"\n"  # seule la ligne s-0001 (autre structure)
        rep2 = F.entree_repertoire(dict(id="s-0300", resume="x histoire", personnages=["leo"], situation="s", chute="Mimi rend la couronne",
                                        mots_cles=["un", "deux", "trois", "quatre", "cinq"], cree_le="2026-11-21T12:00:00Z",
                                        auteur="akira", statut="propose"), self.eps["ep-roi-du-miroir"], self.kit)
        l = charge(rep2)
        l["famille"] = "poursuite"
        statut, r = F.verifier_nouveaute(c, rep + C(l) + b"\n", MAINTENANT)
        self.assertEqual(statut, "quarantaine", r)
        self.assertTrue(any("même personnage" in x for x in r))

    def test_jaccard_quarantaine_et_sous_le_seuil_ok(self):
        rep = self.ligne_ancienne(90)  # structure identique mais trop ancienne : pas de refus
        proches = ["miroir", "roi", "rugissement", "souris", "chat"]  # 4/6 = 0,67 avec la ligne
        statut, r = F.verifier_nouveaute(self.candidat(mots_cles=proches), rep, MAINTENANT)
        self.assertEqual(statut, "quarantaine", r)
        loin = ["miroir", "roi", "plage", "soleil", "glace"]  # 2/8 = 0,25
        statut, r = F.verifier_nouveaute(self.candidat(mots_cles=loin), rep, MAINTENANT)
        self.assertEqual(statut, "ok", r)

    def test_rejetes_ignores(self):
        l = charge(self.ligne_ancienne(1))
        l["statut"] = "rejete"
        statut, r = F.verifier_nouveaute(self.candidat(), C(l) + b"\n", MAINTENANT)
        self.assertEqual(statut, "ok", r)

    def test_repertoire_illisible_refus(self):
        for mauvais in (b"pas du json\n", self.rep[:-1], self.rep.replace(b'{"', b'{ "', 1)):
            statut, _ = F.verifier_nouveaute(self.candidat(), mauvais, MAINTENANT)
            self.assertEqual(statut, "refus")

    def test_ajout_seul(self):
        nouveau = self.rep + self.candidat(id="s-0400", mots_cles=["a1", "b2", "c3", "d4", "e5"]) + b"\n"
        self.assertTrue(F.verifier_ajout_seul(self.rep, nouveau))
        reecrit = nouveau.replace(b"s-0001", b"s-0009")
        self.refuse("réécrit", F.verifier_ajout_seul, self.rep, reecrit)

    def test_identifiant_deja_utilise_refuse(self):
        # même id qu'une entrée existante : ne peut PAS servir à contourner la comparaison
        statut, r = F.verifier_nouveaute(self.candidat(id="s-0001"), self.rep, MAINTENANT)
        self.assertEqual(statut, "refus", r)
        self.assertTrue(any("déjà utilisé" in x for x in r))

    def test_changement_de_statut(self):
        l = charge(self.rep.split(b"\n")[0])
        ok = dict(l, statut="reserve", cree_le="2026-11-21T13:00:00Z")
        self.assertTrue(F.verifier_changement_statut(C(ok), self.rep))
        self.refuse("transition interdite", F.verifier_changement_statut, C(dict(l, statut="publie", cree_le="2026-11-21T13:00:00Z")), self.rep)
        self.refuse("que le statut", F.verifier_changement_statut, C(dict(ok, chute="autre chute")), self.rep)
        self.refuse("inconnu", F.verifier_changement_statut, C(dict(ok, id="s-0999")), self.rep)
        self.refuse("antérieure", F.verifier_changement_statut, C(dict(ok, cree_le="2026-11-20T13:00:00Z")), self.rep)

    def test_mots_cles_5_a_10(self):
        self.refuse("5 à 10", lambda: self.candidat(mots_cles=["a", "b"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
