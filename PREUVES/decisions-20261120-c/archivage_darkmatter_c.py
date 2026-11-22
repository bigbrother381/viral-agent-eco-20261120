"""Archivage limité (décision 3 de Billel) : fiche VA-014, complément daté VA-009 (12/12), nouvel index daté.
Usage : archivage_darkmatter_c.py --a-blanc | --ecrire. Écriture en mode exclusif ; aucun fichier existant touché."""
import datetime, hashlib, json, os, re, sys
E = r"C:\dev\viral-agent-eco-20261120"; DM = r"C:\dev\darkmatter"; INC = os.path.join(DM, "incidents"); IDX = os.path.join(DM, "index")
INDEX_NAME = "PROVENANCE-INCIDENTS-20261120-VA014-VA009.json"
sha = lambda b: hashlib.sha256(b).hexdigest()
SOURCES = {  # rel -> empreinte attendue (None = créé pendant cette mission)
  r"PREUVES\decisions-20261120-b\incidents\VA-014-travailleurs-hors-controle-central.md": "49703c08da429f81d3eee05aef29a73d211e36c905cbeccc48659475fbe6faad",
  r"PREUVES\decisions-20261120-c\VA-014-AUDIT-PRODUCTION.md": None,
  r"PREUVES\decisions-20261120-c\VA-009-COMPLEMENT-FAUX-TRAVAILLEUR.md": None,
}
PLAN = [
  ("VA-014", "VA-014-travailleurs-hors-controle-central.md",
   [r"PREUVES\decisions-20261120-b\incidents\VA-014-travailleurs-hors-controle-central.md", r"PREUVES\decisions-20261120-c\VA-014-AUDIT-PRODUCTION.md"]),
  ("VA-009", "VA-009-20261120-faux-travailleur.md", [r"PREUVES\decisions-20261120-c\VA-009-COMPLEMENT-FAUX-TRAVAILLEUR.md"]),
]
SECRETS = [(n, re.compile(p, re.I)) for n, p in [
  ("mot_de_passe", r"pass(word|wd)\s*[:=]|mot de passe\s*[:=]"), ("cle_api", r"api[_-]?key\s*[:=]|secret[_-]?key\s*[:=]"),
  ("jeton", r"bearer\s+[a-z0-9._-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|\bsk-(ant-)?[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}"),
  ("cle_privee", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), ("jwt", r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.")]]
PERSO = [(n, re.compile(p, re.I)) for n, p in [
  ("courriel", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), ("compte_windows", r"C:\\Users\\[^\\\s]+|\bFATEN\b|LAPTOP-[A-Z0-9]+"),
  ("prenoms", r"\b(Billel|Akira)\b"), ("telephone", r"(?<![\w.])(?:\+33\s?|0)[1-9](?:[\s.-]?\d{2}){4}(?![\w.])")]]

def main(write):
    before_inc = {n: sha(open(os.path.join(INC, n), "rb").read()) for n in sorted(os.listdir(INC))}
    before_idx = {n: sha(open(os.path.join(IDX, n), "rb").read()) for n in sorted(os.listdir(IDX))}
    print(f"inventaire: {len(before_inc)} fiches, {len(before_idx)} index")
    src = {}
    for rel, exp in SOURCES.items():
        b = open(os.path.join(E, rel), "rb").read(); h = sha(b)
        if exp and h != exp: raise SystemExit(f"ARRET provenance: {rel} {h} != {exp}")
        src[rel] = (b.decode("utf-8"), h); print(f"source {h[:16]} {'conforme' if exp else 'creee cette mission'} {rel}")
    if os.path.exists(os.path.join(IDX, INDEX_NAME)): raise SystemExit("ARRET: index existe deja")
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds"); rows = []
    for vid, name, rels in PLAN:
        if os.path.exists(os.path.join(INC, name)): raise SystemExit(f"ARRET: {name} existe deja")
        same = [n for n in before_inc if n.startswith(vid + "-")]
        if vid == "VA-009":
            old = open(os.path.join(INC, same[0]), encoding="utf-8").read() if same else ""
            if "12/12" in old or "FakeTree" in old: raise SystemExit("ARRET: doublon sans information nouvelle")
        head = (f"# {vid} — version du 20/11/2026 (extraits mot pour mot)\n\n> Versée par Claude Code le {now[:10]}. "
                + (f"Complète, sans la remplacer, la fiche existante {', '.join(same)}. " if same else "")
                + f"Provenance et empreintes : index\\{INDEX_NAME}.\n")
        content = head + "".join(f"\n<!-- source: {r} | sha256: {src[r][1]} -->\n{src[r][0].rstrip()}\n" for r in rels)
        sec = [f"{n}: {m.group(0)[:40]}" for n, rx in SECRETS for m in rx.finditer(content)]
        per = sorted({f"{n}: {m.group(0)}" for n, rx in PERSO for m in rx.finditer(content)})
        if sec: raise SystemExit(f"ARRET secrets: {sec}")
        if any(p.startswith(("courriel", "compte_windows", "telephone")) for p in per): raise SystemExit(f"ARRET donnees personnelles: {per}")
        rows.append(dict(id=vid, fichier=name, fiches_meme_id=same, sha256=sha(content.encode("utf-8")),
                         sources=[dict(source=r, sha256=src[r][1]) for r in rels], donnees_personnelles=per, contenu=content))
        print(f"{vid} -> {name} | meme_id={same} | perso={per} | sha256={rows[-1]['sha256'][:16]}")
    if not write: print("A BLANC : rien n'a ete ecrit."); return
    for r in rows:
        with open(os.path.join(INC, r["fichier"]), "x", encoding="utf-8", newline="\n") as f: f.write(r["contenu"])
        r["verif_apres_copie"] = sha(open(os.path.join(INC, r["fichier"]), "rb").read()) == r["sha256"]
    for n, h in before_inc.items(): assert sha(open(os.path.join(INC, n), "rb").read()) == h, n
    for n, h in before_idx.items(): assert sha(open(os.path.join(IDX, n), "rb").read()) == h, n
    doc = dict(mission="Decisions Billel 20/11/2026 (suite) - point 3", date=now, executant="Claude Code",
               fiches_existantes_inchangees=before_inc, index_existants_inchanges=before_idx,
               versees=[{k: v for k, v in r.items() if k != "contenu"} for r in rows],
               note_confidentialite="Prenom du decideur present (role) ; a anonymiser avant tout partage externe (index\\CONFIDENTIALITE.md).")
    with open(os.path.join(IDX, INDEX_NAME), "x", encoding="utf-8") as f: json.dump(doc, f, indent=1, ensure_ascii=False)
    print(f"ECRIT: {len(rows)} fiches (verif {sum(r['verif_apres_copie'] for r in rows)}/{len(rows)}) + index {INDEX_NAME} ; existants inchanges")

main("--ecrire" in sys.argv)
