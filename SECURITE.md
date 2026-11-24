# SÉCURITÉ — ViralAgent

## À ne jamais commiter
- `config/` (dont `owner_pin.json`), toute archive `.zip` pouvant le contenir, les bases `.sqlite`,
  les clés d'API (YouTube, Pixabay, etc.), le PIN et le code de secours.
- Les inventaires d'un autre projet (par exemple `*mnp-stat*.json`).

## Protections en place
- `.gitignore` couvre ces fichiers.
- Hook `.githooks/pre-commit` : refuse les fichiers sensibles et les motifs de clés d'API.
  Activation, une fois par copie : `git config core.hooksPath .githooks`
- À activer côté GitHub : Settings > Code security > Secret scanning + Push protection.

## Clés d'API
- Jamais dans le code, les rapports, les journaux ni les preuves.
- Variables d'environnement ou stockage protégé Windows, hors dépôt.
- Une clé qui a été commitée est considérée comme compromise : la révoquer chez le fournisseur et en créer une nouvelle.

## Incident d'assainissement (24/11/2026)
- `config/owner_pin.json` et `FINALISATION-ISOLEE.zip` avaient été commités dans l'historique initial.
  Ils sont retirés du suivi sur la branche `assainissement`, mais l'historique de `main` les contient encore
  tant qu'il n'a pas été purgé ou le dépôt recréé.
- À faire par le propriétaire : changer le PIN, le code de secours et toute clé d'API concernée ;
  purger l'historique (ou recréer le dépôt avec un premier commit propre).
- Les fichiers locaux n'ont pas été touchés.
