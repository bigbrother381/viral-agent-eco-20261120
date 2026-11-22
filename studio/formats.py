"""A3b-1 — Formats du studio « Léo et sa bande » : kit, épisode, lot, répertoire.

Vérificateurs SEULEMENT : aucun branchement au moteur, aucun réseau, bibliothèque standard uniquement.
Règle générale : tout ce qui n'est pas explicitement permis est refusé ; au moindre doute, quarantaine.
"""
import datetime as _dt
import hashlib
import json
import math
import re

VERSION = 1
MAX_KIT, MAX_EPISODE, MAX_LOT, MAX_LIGNE_REPERTOIRE = 1_000_000, 256_000, 64_000, 4_000
MAX_LOT_EPISODES = 40
MAX_LOT_DUREE_S = 12 * 3600
IPS = 30
DUREE_MAX_IMAGES = 60 * IPS
DUREE_MIN_IMAGES = 5 * IPS
FENETRE_NOUVEAUTE_JOURS = 60
SEUIL_JACCARD = 0.6
FAMILLES = ("absurde", "surprise", "malentendu", "poursuite", "enquete", "rivalite", "retournement")
STATUTS = ("propose", "reserve", "produit", "publie", "rejete")
AUTEURS = ("akira", "terminator", "billel")
TYPES_SON = ("synthese", "bibliotheque_youtube")
PROFIL = {"audio": "aac-mono-44100", "duree_max_s": 60, "hauteur": 1920, "ips": 30, "largeur": 1080}

ID = re.compile(r"^[a-z0-9-]{1,32}$")
SHA = re.compile(r"^[0-9a-f]{64}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
INTERDIT_TEXTE = re.compile(r"(https?://|www\.|@|\.(com|fr|net|org)\b|\d[\d .-]{7,}\d)", re.I)


class Refus(ValueError):
    """Violation de format ou de liste blanche : refus définitif."""


# ---------- JSON canonique ----------
def canonique(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def empreinte(octets):
    return hashlib.sha256(octets).hexdigest()


def _nan(_):
    raise Refus("NaN ou Infinity interdit")


def lire(octets, maximum):
    if not isinstance(octets, (bytes, bytearray)):
        raise Refus("octets attendus")
    if len(octets) > maximum:  # TAILLE
        raise Refus(f"fichier trop gros ({len(octets)} > {maximum})")
    try:
        obj = json.loads(octets.decode("utf-8"), parse_constant=_nan)
    except (UnicodeDecodeError, ValueError) as e:
        raise Refus(f"JSON illisible : {e}")
    if canonique(obj) != bytes(octets):  # CANONIQUE
        raise Refus("JSON non canonique")
    _profondeur(obj, 0)
    return obj


def _profondeur(o, n):
    if n > 8:
        raise Refus("structure trop profonde")
    if isinstance(o, dict):
        if len(o) > 200:
            raise Refus("objet trop grand")
        for v in o.values():
            _profondeur(v, n + 1)
    elif isinstance(o, list):
        if len(o) > 2000:
            raise Refus("liste trop longue")
        for v in o:
            _profondeur(v, n + 1)


# ---------- petits contrôles ----------
def _cles(o, attendues, ou):
    if not isinstance(o, dict) or set(o) != set(attendues):
        raise Refus(f"{ou} : champs attendus {sorted(attendues)}")


def _id(v, ou):
    if not isinstance(v, str) or not ID.match(v):
        raise Refus(f"{ou} : identifiant invalide {v!r}")
    return v


def _entier(v, bas, haut, ou):
    if type(v) is not int or not bas <= v <= haut:
        raise Refus(f"{ou} : entier hors bornes {v!r}")
    return v


def _nombre(v, ou):
    if type(v) not in (int, float) or isinstance(v, bool) or not math.isfinite(v):
        raise Refus(f"{ou} : nombre invalide")
    return v


def _liste(v, ou, maximum=500):
    if not isinstance(v, list) or len(v) > maximum:
        raise Refus(f"{ou} : liste invalide")
    return v


def _uniques(ids, ou):
    if len(ids) != len(set(ids)):
        raise Refus(f"{ou} : doublon")


def _texte(t, ou, maximum=60):
    if not isinstance(t, str) or not 1 <= len(t) <= maximum or INTERDIT_TEXTE.search(t):
        raise Refus(f"{ou} : texte refusé")
    return t


def _date(v, ou):
    if not isinstance(v, str) or not DATE.match(v):
        raise Refus(f"{ou} : date invalide")
    try:
        return _dt.datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_dt.timezone.utc)
    except ValueError:
        raise Refus(f"{ou} : date invalide")


# ---------- KIT ----------
KIT_CLES = ("accessoires", "code_rendu_sha", "decors", "effets", "gags", "gestes", "kit_id", "paires_interdites",
            "personnages", "phrases", "profils", "sons", "version")


def verifier_kit(octets):
    k = lire(octets, MAX_KIT)
    _cles(k, KIT_CLES, "kit")
    _entier(k["version"], VERSION, VERSION, "kit.version")
    _id(k["kit_id"], "kit.kit_id")
    if not isinstance(k["code_rendu_sha"], str) or not SHA.match(k["code_rendu_sha"]):
        raise Refus("kit.code_rendu_sha invalide")
    if k["profils"] != PROFIL:
        raise Refus("kit.profils non conforme")
    gestes = {}
    for g in _liste(k["gestes"], "kit.gestes"):
        _cles(g, ("nom", "parametres"), "geste")
        _id(g["nom"], "geste.nom")
        if not isinstance(g["parametres"], dict):
            raise Refus("geste.parametres")
        for p, b in g["parametres"].items():
            _id(p, "parametre")
            _cles(b, ("max", "min"), "bornes")
            if _nombre(b["min"], "min") > _nombre(b["max"], "max"):
                raise Refus("bornes inversées")
        gestes[g["nom"]] = g["parametres"]
    _uniques([g["nom"] for g in k["gestes"]], "kit.gestes")
    persos = {}
    for p in _liste(k["personnages"], "kit.personnages", 50):
        _cles(p, ("couleurs", "gestes_autorises", "id"), "personnage")
        _id(p["id"], "personnage.id")
        if not isinstance(p["couleurs"], dict) or not all(
                isinstance(c, str) and re.match(r"^#[0-9a-f]{6}$", c) for c in p["couleurs"].values()):
            raise Refus("personnage.couleurs")
        for g in _liste(p["gestes_autorises"], "gestes_autorises"):
            if g not in gestes:
                raise Refus(f"geste autorisé inconnu {g!r}")
        persos[p["id"]] = set(p["gestes_autorises"])
    _uniques([p["id"] for p in k["personnages"]], "kit.personnages")
    for nom in ("decors", "effets"):
        for d in _liste(k[nom], f"kit.{nom}"):
            _cles(d, ("id",), nom)
            _id(d["id"], nom)
        _uniques([d["id"] for d in k[nom]], f"kit.{nom}")
    for a in _liste(k["accessoires"], "kit.accessoires"):
        _cles(a, ("etats", "id"), "accessoire")
        _id(a["id"], "accessoire.id")
        for e in _liste(a["etats"], "etats", 10):
            _id(e, "etat")
    _uniques([a["id"] for a in k["accessoires"]], "kit.accessoires")
    for g in _liste(k["gags"], "kit.gags"):
        _cles(g, ("famille", "id", "structure"), "gag")
        _id(g["id"], "gag.id")
        _id(g["structure"], "gag.structure")
        if g["famille"] not in FAMILLES:
            raise Refus("gag.famille inconnue")
    _uniques([g["id"] for g in k["gags"]], "kit.gags")
    phrases = {}
    for ph in _liste(k["phrases"], "kit.phrases", 2000):
        _cles(ph, ("acteurs_autorises", "id", "texte"), "phrase")
        _id(ph["id"], "phrase.id")
        _texte(ph["texte"], f"phrase {ph['id']}")
        for a in _liste(ph["acteurs_autorises"], "acteurs_autorises", 10):
            if a not in persos:
                raise Refus("phrase : acteur inconnu")
        phrases[ph["id"]] = ph
    _uniques([p["id"] for p in k["phrases"]], "kit.phrases")
    for paire in _liste(k["paires_interdites"], "kit.paires_interdites"):
        if not isinstance(paire, list) or len(paire) != 2 or not all(x in phrases for x in paire):
            raise Refus("paire interdite invalide")
    for s in _liste(k["sons"], "kit.sons"):
        _cles(s, ("id", "sha256", "type"), "son")
        _id(s["id"], "son.id")
        if s["type"] not in TYPES_SON or not isinstance(s["sha256"], str) or not SHA.match(s["sha256"]):
            raise Refus("son invalide")
    _uniques([s["id"] for s in k["sons"]], "kit.sons")
    return k


def _index_kit(k):
    return dict(
        gestes={g["nom"]: g["parametres"] for g in k["gestes"]},
        persos={p["id"]: set(p["gestes_autorises"]) for p in k["personnages"]},
        decors={d["id"] for d in k["decors"]}, effets={e["id"] for e in k["effets"]},
        accessoires={a["id"] for a in k["accessoires"]}, gags={g["id"]: g for g in k["gags"]},
        phrases={p["id"]: p for p in k["phrases"]}, sons={s["id"] for s in k["sons"]},
        paires={tuple(p) for p in k["paires_interdites"]})


# ---------- ÉPISODE ----------
EP_CLES = ("accessoires", "bulles", "camera", "decor", "duree_images", "episode_id", "gag", "kit_sha",
           "personnages", "presence", "scenes", "sons", "version")


def _intervalle(o, duree, ou):
    d = _entier(o["debut"], 0, duree, ou + ".debut")
    f = _entier(o["fin"], 0, duree, ou + ".fin")
    if not d < f:
        raise Refus(f"{ou} : debut >= fin")
    return d, f


def _present(presence, acteur, d, f):
    """Vrai si l'acteur est à l'écran sur tout [d, f) (union des intervalles de présence)."""
    t = d
    for pd, pf in sorted(presence.get(acteur, [])):
        if pd <= t < pf:
            t = pf
            if t >= f:
                return True
    return False


def verifier_episode(octets, kit_octets):
    k = verifier_kit(kit_octets)
    ix = _index_kit(k)
    e = lire(octets, MAX_EPISODE)
    if "signature_structure" in e:
        raise Refus("signature_structure ne doit jamais être fournie par l'épisode")
    _cles(e, EP_CLES, "episode")
    _entier(e["version"], VERSION, VERSION, "episode.version")
    _id(e["episode_id"], "episode.episode_id")
    if e["kit_sha"] != empreinte(bytes(kit_octets)):  # KIT_SHA
        raise Refus("épisode d'un autre kit")
    duree = _entier(e["duree_images"], 1, DUREE_MAX_IMAGES, "duree_images")
    acteurs = _liste(e["personnages"], "personnages", 6)
    _uniques(acteurs, "personnages")
    if not acteurs or any(a not in ix["persos"] for a in acteurs):
        raise Refus("personnage absent du kit")
    if e["decor"] not in ix["decors"]:
        raise Refus("décor absent du kit")
    for a in _liste(e["accessoires"], "accessoires", 20):
        if a not in ix["accessoires"]:
            raise Refus("accessoire absent du kit")
    if e["gag"] not in ix["gags"]:
        raise Refus("gag absent du kit")
    presence = {}
    for p in _liste(e["presence"], "presence"):
        _cles(p, ("acteur", "debut", "fin"), "presence")
        if p["acteur"] not in acteurs:
            raise Refus("présence d'un acteur hors épisode")
        presence.setdefault(p["acteur"], []).append(_intervalle(p, duree, "presence"))
    for s in _liste(e["scenes"], "scenes"):
        _cles(s, ("acteur", "debut", "fin", "geste", "parametres"), "scene")
        _intervalle(s, duree, "scene")
        if s["acteur"] not in acteurs:
            raise Refus("scène : acteur hors épisode")
        if s["geste"] not in ix["gestes"]:  # LISTE_BLANCHE_GESTES
            raise Refus(f"geste absent du kit {s['geste']!r}")
        if s["geste"] not in ix["persos"][s["acteur"]]:
            raise Refus("geste non autorisé pour cet acteur")
        if not isinstance(s["parametres"], dict):
            raise Refus("scene.parametres")
        for nom, v in s["parametres"].items():
            b = ix["gestes"][s["geste"]].get(nom)
            if b is None:
                raise Refus(f"paramètre inconnu {nom!r}")
            if not b["min"] <= _nombre(v, nom) <= b["max"]:  # BORNES
                raise Refus(f"paramètre {nom} hors bornes")
    bulles = sorted(_liste(e["bulles"], "bulles", 30), key=lambda b: (b.get("debut", 0), b.get("fin", 0)) if isinstance(b, dict) else (0, 0))
    for b in bulles:
        _cles(b, ("acteur", "debut", "fin", "phrase_id"), "bulle")
        d, f = _intervalle(b, duree, "bulle")
        ph = ix["phrases"].get(b["phrase_id"])
        if ph is None:  # BANQUE_PHRASES
            raise Refus("phrase absente de la banque")
        if b["acteur"] not in ph["acteurs_autorises"]:
            raise Refus("phrase non autorisée pour cet acteur")
        if not _present(presence, b["acteur"], d, f):  # ACTEUR_ECRAN
            raise Refus("bulle sans acteur à l'écran")
    for a, b in zip(bulles, bulles[1:]):
        if (a["phrase_id"], b["phrase_id"]) in ix["paires"]:  # PAIRES_INTERDITES
            raise Refus("paire de phrases interdite")
    for c in _liste(e["camera"], "camera"):
        _cles(c, ("debut", "effet", "fin"), "camera")
        _intervalle(c, duree, "camera")
        if c["effet"] not in ix["effets"]:
            raise Refus("effet absent du kit")
    for s in _liste(e["sons"], "sons"):
        _cles(s, ("instant", "son"), "son")
        _entier(s["instant"], 0, duree - 1, "son.instant")
        if s["son"] not in ix["sons"]:
            raise Refus("son absent du kit")
    return e, k


def signature_structure(e, k):
    """Suite des gestes (dans l'ordre) + structure du gag ; sans noms d'acteurs, couleurs ni textes."""
    structure = {g["id"]: g["structure"] for g in k["gags"]}[e["gag"]]
    gestes = [s["geste"] for s in sorted(e["scenes"], key=lambda s: (s["debut"], s["fin"], s["geste"]))]
    return empreinte(canonique({"gestes": gestes, "structure": structure}))


# ---------- CONTRÔLE DU RÉSULTAT ----------
def verifier_resultat_episode(octets, kit_octets):
    """Renvoie (statut, raisons) avec statut parmi 'ok', 'quarantaine', 'refus'. Jamais 'ok' par défaut."""
    try:
        e, k = verifier_episode(octets, kit_octets)
    except Refus as r:
        return "refus", [str(r)]
    except Exception as x:  # DOUTE_VALIDATION : erreur imprévue = doute
        return "quarantaine", [f"vérification non tranchable : {type(x).__name__}"]
    raisons, tout_verifie = [], False
    try:
        presence = {}
        for p in e["presence"]:
            presence.setdefault(p["acteur"], []).append((p["debut"], p["fin"]))
        bulles = sorted(e["bulles"], key=lambda b: (b["debut"], b["fin"]))
        textes = {p["id"]: p["texte"] for p in k["phrases"]}
        for a, b in zip(bulles, bulles[1:]):
            if a["phrase_id"] == b["phrase_id"]:
                raisons.append("même phrase deux fois de suite")
            if b["debut"] < a["fin"]:
                raisons.append("bulles qui se chevauchent")
        for b in bulles:
            minimum = IPS + math.ceil(1.5 * len(textes[b["phrase_id"]]))  # 1 s + 0,05 s par caractère
            if b["fin"] - b["debut"] < minimum:
                raisons.append("bulle affichée trop peu de temps")
        for s in e["scenes"]:
            if not _present(presence, s["acteur"], s["debut"], s["fin"]):
                raisons.append("acteur absent pendant son geste")
        if not DUREE_MIN_IMAGES <= e["duree_images"] <= DUREE_MAX_IMAGES:
            raisons.append("durée hors 5–60 s")
        debuts = [b["debut"] for b in bulles]
        if any(sum(1 for x in debuts if d <= x < d + 5 * IPS) > 3 for d in debuts):
            raisons.append("plus de 3 bulles en 5 s")
        tout_verifie = True
    except Exception as x:  # toute règle non tranchable
        raisons.append(f"règle non tranchable : {type(x).__name__}")
    if raisons:
        return "quarantaine", sorted(set(raisons))
    if tout_verifie:  # OK_EXPLICITE
        return "ok", []
    return "quarantaine", ["contrôle incomplet"]


# ---------- LOT ----------
LOT_CLES = ("cree_le", "episodes", "expire_le", "kit_sha", "lot_id", "max_videos", "version")


def verifier_lot(octets, kit_sha, maintenant):
    l = lire(octets, MAX_LOT)
    _cles(l, LOT_CLES, "lot")
    _entier(l["version"], VERSION, VERSION, "lot.version")
    _id(l["lot_id"], "lot.lot_id")
    if l["kit_sha"] != kit_sha:
        raise Refus("lot d'un autre kit")
    eps = _liste(l["episodes"], "lot.episodes", MAX_LOT_EPISODES + 10)
    if not 1 <= len(eps) <= MAX_LOT_EPISODES:
        raise Refus("lot vide ou trop grand")
    if not all(isinstance(x, str) and SHA.match(x) for x in eps):
        raise Refus("SHA d'épisode invalide")
    if len(set(eps)) != len(eps):  # DOUBLONS
        raise Refus("doublon dans le lot")
    if l["max_videos"] != len(eps):
        raise Refus("max_videos incohérent")
    cree, expire = _date(l["cree_le"], "cree_le"), _date(l["expire_le"], "expire_le")
    if not cree < expire or (expire - cree).total_seconds() > MAX_LOT_DUREE_S:
        raise Refus("durée de validité du lot invalide")
    if not cree <= maintenant < expire:  # EXPIRATION
        raise Refus("lot expiré ou pas encore valide")
    return l


def verifier_episode_dans_lot(lot_octets, ep_octets, kit_octets, maintenant):
    """Condition MINIMALE avant tout rendu : lot valide + épisode dans la liste fermée + contrôle éditorial « ok »."""
    kit_sha = empreinte(bytes(kit_octets))
    l = verifier_lot(lot_octets, kit_sha, maintenant)
    verifier_episode(ep_octets, kit_octets)
    if empreinte(bytes(ep_octets)) not in l["episodes"]:  # LISTE_FERMEE
        raise Refus("épisode hors de la liste fermée du lot")
    statut, raisons = verifier_resultat_episode(ep_octets, kit_octets)
    if statut != "ok":  # RESULTAT_OK_EXIGE
        raise Refus(f"contrôle éditorial non « ok » ({statut}) : {raisons}")
    return True


# ---------- RÉPERTOIRE ANTI-DOUBLONS ----------
REP_CLES = ("auteur", "chute", "cree_le", "famille", "id", "mots_cles", "personnages", "resume",
            "signature_structure", "situation", "statut", "structure")


def verifier_ligne_repertoire(octets):
    r = lire(octets, MAX_LIGNE_REPERTOIRE)
    _cles(r, REP_CLES, "repertoire")
    _id(r["id"], "rep.id")
    _texte(r["resume"], "rep.resume", 200)
    _texte(r["situation"], "rep.situation", 120)
    _texte(r["chute"], "rep.chute", 200)
    if r["famille"] not in FAMILLES or r["statut"] not in STATUTS or r["auteur"] not in AUTEURS:
        raise Refus("famille, statut ou auteur invalide")
    _id(r["structure"], "rep.structure")
    if not isinstance(r["signature_structure"], str) or not SHA.match(r["signature_structure"]):
        raise Refus("rep.signature_structure")
    persos = _liste(r["personnages"], "rep.personnages", 6)
    if not persos or not all(isinstance(p, str) and ID.match(p) for p in persos):
        raise Refus("rep.personnages")
    mots = _liste(r["mots_cles"], "rep.mots_cles", 10)
    if not 5 <= len(mots) <= 10 or not all(isinstance(m, str) and ID.match(m) for m in mots):
        raise Refus("rep.mots_cles : 5 à 10 mots-clés")
    _date(r["cree_le"], "rep.cree_le")
    return r


def lire_repertoire(octets):
    if not isinstance(octets, (bytes, bytearray)):
        raise Refus("répertoire illisible")
    if not octets:
        return []
    if not octets.endswith(b"\n"):
        raise Refus("répertoire tronqué")
    return [verifier_ligne_repertoire(l) for l in bytes(octets).split(b"\n")[:-1]]


def verifier_ajout_seul(ancien, nouveau):
    """Le répertoire n'est jamais réécrit : le nouveau contenu doit commencer exactement par l'ancien."""
    if not bytes(nouveau).startswith(bytes(ancien)):  # AJOUT_SEUL
        raise Refus("répertoire réécrit (ajout seul exigé)")
    lire_repertoire(nouveau)
    return True


def entree_repertoire(meta, ep_octets, kit_octets):
    """Construit une ligne du répertoire ; la signature est TOUJOURS calculée ici, jamais fournie."""
    if "signature_structure" in meta:
        raise Refus("signature_structure ne doit jamais être fournie")
    e, k = verifier_episode(ep_octets, kit_octets)
    gag = {g["id"]: g for g in k["gags"]}[e["gag"]]
    ligne = dict(meta, signature_structure=signature_structure(e, k), structure=gag["structure"], famille=gag["famille"])
    octets = canonique(ligne)
    verifier_ligne_repertoire(octets)
    return octets


def _jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def verifier_nouveaute(candidat_octets, repertoire_octets, maintenant):
    """Renvoie (statut, raisons) : 'ok', 'quarantaine' ou 'refus'. Jamais 'ok' par défaut."""
    try:
        c = verifier_ligne_repertoire(candidat_octets)
        lignes = lire_repertoire(repertoire_octets)
    except Refus as r:
        return "refus", [str(r)]
    dernier = {}
    for l in lignes:
        dernier[l["id"]] = l
    if c["id"] in dernier:  # ID_NEUF : un nouveau scénario a toujours un identifiant neuf
        return "refus", [f"identifiant déjà utilisé : {c['id']} (changement de statut : verifier_changement_statut)"]
    raisons, refus = [], []
    limite = maintenant - _dt.timedelta(days=FENETRE_NOUVEAUTE_JOURS)
    for l in dernier.values():
        if l["statut"] == "rejete":
            continue
        if l["signature_structure"] == c["signature_structure"] and _date(l["cree_le"], "") >= limite:  # FENETRE_60
            refus.append(f"même structure que {l['id']} (moins de 60 jours)")
        if (l["personnages"][0] == c["personnages"][0] and l["famille"] == c["famille"]
                and l["chute"].strip().lower() == c["chute"].strip().lower()):
            raisons.append(f"même personnage, famille et chute que {l['id']}")
        if _jaccard(l["mots_cles"], c["mots_cles"]) >= SEUIL_JACCARD:  # JACCARD
            raisons.append(f"mots-clés trop proches de {l['id']}")
    if refus:
        return "refus", refus
    if raisons:
        return "quarantaine", raisons
    return "ok", []


TRANSITIONS = {"propose": {"reserve", "rejete"}, "reserve": {"produit", "rejete"}, "produit": {"publie", "rejete"},
               "publie": set(), "rejete": set()}


def verifier_changement_statut(ligne_octets, repertoire_octets):
    """Changement de statut d'un scénario EXISTANT : seuls `statut` et `cree_le` changent ; transitions dans l'ordre."""
    n = verifier_ligne_repertoire(ligne_octets)
    dernier = {}
    for l in lire_repertoire(repertoire_octets):
        dernier[l["id"]] = l
    a = dernier.get(n["id"])
    if a is None:
        raise Refus("changement de statut d'un scénario inconnu")
    fixes = [c for c in REP_CLES if c not in ("statut", "cree_le")]
    if any(a[c] != n[c] for c in fixes):  # CHAMPS_FIGES
        raise Refus("un changement de statut ne peut modifier que le statut et la date")
    if n["statut"] not in TRANSITIONS[a["statut"]]:  # TRANSITIONS
        raise Refus(f"transition interdite {a['statut']} → {n['statut']}")
    if _date(n["cree_le"], "cree_le") < _date(a["cree_le"], "cree_le"):
        raise Refus("date antérieure à la ligne précédente")
    return True
