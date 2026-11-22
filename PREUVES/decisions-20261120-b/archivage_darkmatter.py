"""Archivage des fiches VA-002, VA-003, VA-006 à VA-013 dans C:\\dev\\darkmatter\\incidents (point 3).
Usage : archivage_darkmatter.py --a-blanc | --ecrire
- Provenance : chaque source est comparée à un relevé SHA-256 antérieur ; un écart provoque l'ARRÊT.
- Contenu : sections extraites MOT POUR MOT des fiches sources, précédées d'un en-tête de provenance.
- Jamais d'écrasement (ouverture en mode exclusif) ; un identifiant existant reçoit une version datée -20261120.
- Index : un NOUVEAU fichier de provenance daté ; les index existants ne sont pas touchés."""
import datetime, hashlib, json, os, re, sys
E = r"C:\dev\viral-agent-eco-20261120"; DM = r"C:\dev\darkmatter"; INC = os.path.join(DM, "incidents")
sha = lambda b: hashlib.sha256(b).hexdigest()
def man(path): return json.load(open(path, encoding="utf-8"))["files"]
SOURCES = {
  "reprise": (r"PREUVES\reprise-20261120\incidents\FICHES-DARKMATTER-20261120.md", r"PREUVES\va009-20261120\etat\eco-etat-initial-va009.json"),
  "va009":   (r"PREUVES\va009-20261120\FICHES-DARKMATTER-VA009.md",            r"PREUVES\va009-20261120\etat\eco-etat-final-va009.json"),
  "va013":   (r"PREUVES\decisions-20261120-b\incidents\VA-013-encodeur-original-sans-verrou.md", None),
}
PLAN = {  # identifiant -> (nom, [(source, préfixe de section)])
  "VA-002": ("VA-002-20261120.md", [("reprise", "## VA-002")]),
  "VA-003": ("VA-003-20261120.md", [("reprise", "## VA-003"), ("va009", "## VA-003")]),
  "VA-006": ("VA-006-20261120.md", [("reprise", "## VA-006"), ("va009", "## VA-006")]),
  "VA-007": ("VA-007-ecart-e1-reprise-apres-pause.md", [("reprise", "## VA-007")]),
  "VA-008": ("VA-008-regles-de-cadence-superposees.md", [("reprise", "## VA-008")]),
  "VA-009": ("VA-009-chemins-run-one-run-cycle-hors-cadence.md", [("reprise", "## VA-009"), ("va009", "## VA-009")]),
  "VA-010": ("VA-010-ai-act-texte-officiel-non-consulte.md", [("reprise", "## VA-010")]),
  "VA-011": ("VA-011-anomalie-horloge-effacee-par-le-temps.md", [("va009", "## VA-011")]),
  "VA-012": ("VA-012-inspect-h264-hors-controle-central.md", [("va009", "## VA-012")]),
  "VA-013": ("VA-013-encodeur-original-sans-verrou.md", [("va013", None)]),
}
SECRETS = [(n, re.compile(p, re.I)) for n, p in [
  ("mot_de_passe", r"pass(word|wd)\s*[:=]|mot de passe\s*[:=]"), ("cle_api", r"api[_-]?key\s*[:=]|secret[_-]?key\s*[:=]"),
  ("jeton", r"bearer\s+[a-z0-9._-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|\bsk-(ant-)?[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}"),
  ("cle_privee", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), ("jwt", r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.")]]
PERSO = [(n, re.compile(p, re.I)) for n, p in [
  ("courriel", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), ("compte_windows", r"C:\\Users\\[^\\\s]+|\bFATEN\b|LAPTOP-[A-Z0-9]+"),
  ("prenoms", r"\b(Billel|Akira)\b"), ("telephone", r"(?<![\w.])(?:\+33\s?|0)[1-9](?:[\s.-]?\d{2}){4}(?![\w.])")]]

def section(text, prefix):
    if prefix is None: return text
    lines = text.splitlines(keepends=True); out = []; on = False
    for l in lines:
        if l.startswith(prefix): on = True
        elif on and (l.startswith("## ") or l.strip() == "---"): break
        if on: out.append(l)
    if not out: raise SystemExit(f"ARRET: section {prefix} introuvable")
    return "".join(out).rstrip() + "\n"

def main(write):
    src = {}
    for k, (rel, ref) in SOURCES.items():
        b = open(os.path.join(E, rel), "rb").read(); h = sha(b)
        exp = man(os.path.join(E, ref))[rel]["sha256"] if ref else None
        if exp and exp != h: raise SystemExit(f"ARRET: provenance {rel} : empreinte {h} != releve {exp}")
        src[k] = dict(rel=rel, sha256=h, reference=ref, reference_ok=(exp == h) if exp else "cree pendant cette mission",
                      text=b.decode("utf-8"))
        print(f"source {k}: {h} {'conforme au releve' if exp else '(nouvelle, cette mission)'}")
    existing = {n: sha(open(os.path.join(INC, n), "rb").read()) for n in sorted(os.listdir(INC))}
    print("fiches existantes:", list(existing))
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    rows, alerts = [], []
    for vid, (name, parts) in PLAN.items():
        same_id = [n for n in existing if n.startswith(vid + "-")]
        body = []
        for k, pref in parts:
            s = section(src[k]["text"], pref)
            body.append((k, pref, s, sha(s.encode("utf-8"))))
        if vid == "VA-013":
            content = body[0][2]                              # fiche autonome copiée telle quelle
        else:
            head = (f"# {vid} — fiche du 20/11/2026 (extraits mot pour mot)\n\n"
                    f"> Version versée par Claude Code le {now[:10]}. " +
                    (f"Complète, sans la remplacer, la fiche existante {', '.join(same_id)}. " if same_id else "") +
                    "Provenance et empreintes : index\\PROVENANCE-INCIDENTS-20261120.json.\n")
            content = head + "".join(f"\n<!-- source: {src[k]['rel']} | section: {p} | sha256 extrait: {h} -->\n{s}"
                                     for k, p, s, h in body)
        sec = [f"{n}: {m.group(0)[:40]}" for n, rx in SECRETS for m in rx.finditer(content)]
        per = sorted({f"{n}: {m.group(0)}" for n, rx in PERSO for m in rx.finditer(content)})
        if sec: alerts.append((vid, sec))
        dest = os.path.join(INC, name)
        rows.append(dict(id=vid, fichier=name, existe_deja=os.path.exists(dest), fiches_meme_id=same_id,
                         sha256=sha(content.encode("utf-8")), octets=len(content.encode("utf-8")),
                         extraits=[dict(source=src[k]["rel"], source_sha256=src[k]["sha256"], section=p, extrait_sha256=h) for k, p, _, h in body],
                         secrets=sec, donnees_personnelles=per, contenu=content))
        print(f"{vid:7s} -> {name:52s} {'EXISTE DEJA' if os.path.exists(dest) else 'nouveau'} meme_id={same_id} secrets={len(sec)} perso={per}")
    if alerts: raise SystemExit(f"ARRET: secrets detectes {alerts}")
    if any(r["existe_deja"] for r in rows): raise SystemExit("ARRET: un fichier de destination existe deja")
    if not write: print("A BLANC : rien n'a ete ecrit."); return
    for r in rows:
        dest = os.path.join(INC, r["fichier"])
        with open(dest, "x", encoding="utf-8", newline="\n") as f: f.write(r["contenu"])
        r["verif_apres_copie"] = sha(open(dest, "rb").read()) == r["sha256"]
    for n, h in existing.items():
        assert sha(open(os.path.join(INC, n), "rb").read()) == h, f"fiche existante modifiee: {n}"
    idx = dict(mission="Decisions Billel 20/11/2026 - point 3", date=now, executant="Claude Code",
               sources={k: {x: v[x] for x in ("rel", "sha256", "reference", "reference_ok")} for k, v in src.items()},
               fiches_existantes_inchangees=existing,
               versees=[{k: v for k, v in r.items() if k != "contenu"} for r in rows],
               non_versees=[dict(id="VA-014", motif="hors de la liste du point 3 (VA-002, VA-003, VA-006 a VA-013)"),
                            dict(id="VA-001, VA-004, VA-005", motif="deja presentes ; aucune nouvelle version demandee")],
               note_confidentialite="A anonymiser avant tout partage externe ou envoi sur GitHub (voir index\\CONFIDENTIALITE.md).")
    with open(os.path.join(DM, "index", "PROVENANCE-INCIDENTS-20261120.json"), "x", encoding="utf-8") as f:
        json.dump(idx, f, indent=1, ensure_ascii=False)
    print(f"ECRIT: {len(rows)} fiches, verifications {sum(r['verif_apres_copie'] for r in rows)}/{len(rows)} ; index cree ; fiches existantes inchangees")

main("--ecrire" in sys.argv)
