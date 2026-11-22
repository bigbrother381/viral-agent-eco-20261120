# VIRAL AGENT V1 — Phase A1 : rapport final (20/11/2026)

Décideur : Billel · Coordinateur : Akira · Auditeur : Claude · Exécutant : Claude Code
Copie de travail : C:\dev\viral-agent-eco-20261120 · Preuves : PREUVES\a1-20261120\

**real_render_enabled = false. Aucun encodage réel, aucun encodeur restauré ni exécuté, test_25 NON EXÉCUTÉ,
aucun PIN personnel configuré ni demandé, aucune installation, aucun commit.** Les simulations ne valident pas un
rendu réel.

## 0. Avant modification
- Les quatre constats de l'audit sont confirmés dans le code :
  - (a) pipe_controller accepte arm, start, confirm… sur son entrée, et confirm fabrique un jeton signé fictif ;
  - (b) inspect_h264 vérifie STOP, exclusivité et époque, mais ni la RAM ni la cadence ;
  - (c) FixtureTree est public et sans contrôle ; test_24 et test_25 l'appellent directement ;
  - (d) policy refuse min_start_interval_seconds < 7200.
  Aucune divergence.
- Copies « avant » : `avant\` (14 fichiers) ; empreintes : `etat\empreintes-avant.txt` ; instantané : `etat\eco-avant-a1.json`.
- Campagne de référence, une suite à la fois : **107/107 réussis**, test_25 non exécuté (`tests\reference-avant\`).

## 1. Fichiers modifiés et créés (diffs complets : `diffs\*.diff`)
| Fichier | Lignes | Objet |
|---|---|---|
| adaptive.py | +45 −10 | paramètres `settings`, `pin_store` et `instance` ; tables A1 ; annulation à la fermeture ; `issue_render_grant`, `consume_render_grant`, `require_real_render`, `reset_pin_lock` ; inspect_h264 désactivé, puis RAM et PIN ; tickets de lancement dans `_run_one` |
| quiz_guards.py | +5 −5 | chemin réel : `require_real_render` puis consommation de l'autorisation dans la transaction d'admission |
| h264_native.py | +6 −3 | `require_render_authorization` refuse tant que real_render_enabled est false |
| worker_tree.py | +54 −1 | VA-014 : tickets de lancement (moteur et test), contrôles nommés, usage unique, délai de 30 s |
| pilot.py | +30 −2 | commande `authorize` (PIN), messages ; le jeton n'est jamais affiché ; oubli au STOP et en cas d'incident |
| pipe_controller.py | +4 −1 | `authorize` accepté par le tube anonyme, jamais réaffiché |
| eco_mode.py | +10 | `load_flags` stricte (refus par défaut) ; validation booléenne des indicateurs |
| eco_config.json | +2 | `real_render_enabled: false`, `diagnostic_h264_enabled: false` |
| rest_state.py | +2 | `interrupt_all` (STOP, incident, démarrage) annule toute autorisation non consommée |
| Pilotage.cs | +20 −2 | champ PIN masqué (sans copier-coller), bouton « Autoriser », un seul envoi, champ vidé immédiatement |
| test_failures.py, test_va009.py, test_quiz_guards.py | +6 −2 / +7 −3 / +2 −1 | adaptation aux tickets VA-014, sans retirer de vérification (test_24 : ticket de test, mode fictif) |
| **Nouveaux** : owner_pin.py, real_auth.py, configure_pin.py (**non exécuté**), test_a1_auth.py, Pilotage-A1.exe | — | Pilotage-A1.exe est compilé avec csc de .NET Framework ; **Pilotage.exe n'est pas modifié** (3cca7900…) ; interface non exécutée |

Empreintes « après » : `etat\empreintes-apres.txt`. Inventaire complet : 13 fichiers modifiés, 5 nouveaux, aucun disparu,
aucune base de test existante modifiée.

## 2. Ce qui est implémenté
**B2 — autorisation par PIN (le moteur vérifie tout) :**
- **PIN** : 6 à 12 chiffres. Empreinte scrypt salée, n=2^14, r=8, p=1, soit 16 Mio et environ 0,2 s par vérification sur ce PC.
  Jamais en clair sur disque ; jamais dans un journal, un argument de commande, une erreur ou l'état affiché.
- **Usage** : un PIN par action, aucune session.
- **Autorisation** : jeton aléatoire de 256 bits ; seule son empreinte est en base, et les journaux n'en gardent que 12
  caractères. Elle est liée à une tentative, un cycle, un manifeste, une époque STOP, une instance de contrôleur,
  l'empreinte des réglages (policy.json + eco_config.json) et un lot fermé de taille 1 (limite imposée en base).
  Validité : 120 s sur l'horloge **monotone**. Consommée une seule fois, dans la transaction d'admission, avec la RAM,
  le STOP, la cadence et l'exclusivité.
- **Annulation** : STOP GLOBAL, incident, fermeture, redémarrage ou blocage du PIN annulent toute autorisation non
  consommée.
- **Blocage** : 3 PIN faux consécutifs bloquent le PIN, et le blocage survit au redémarrage. Le réarmement se fait
  **uniquement** par `configure_pin.py reset-lock` : outil local, contrôleur fermé, au moins 900 s après le blocage,
  avec le bon PIN. Aucune commande du contrôleur n'y mène.
- **Refus par défaut** : sans PIN configuré, tout est refusé. Les jetons fictifs restent refusés par le chemin réel.
  real_render_enabled=false entraîne un refus, même avec un PIN valide.

**VA-012 — inspect_h264 :**
- désactivé par défaut (`diagnostic_h264_enabled=false`) ;
- si réactivé : RAM vérifiée au démarrage, autorisation par PIN « diagnostic » (hors cadence), STOP et exclusivité
  conservés, ticket délivré par le moteur.

**VA-014 — FixtureTree :**
- un ticket à usage unique (dossier, mode, 30 s) est obligatoire avant toute création de processus ;
- modes réels : ticket du moteur, lié à une tentative admise ;
- ticket de test limité aux modes fictifs.

## 3. Tests (une suite à la fois ; travailleurs fictifs ; PIN de TEST aléatoire créé dans le dossier du test)
Campagne après A1 (`tests\apres-A1\`) :

| Suite | Lancés | Réussis | Échoués | Ignorés | Non exécutés | RAM libre avant → après |
|---|---|---|---|---|---|---|
| Pilotage | 18 | 18 | 0 | 0 | 0 | 615 → 625 Mio |
| Finalisation | 11 | 11 | 0 | 0 | 0 | 626 → 637 Mio |
| « Échecs » | 14 | 12 | **2** (erreurs) | 0 | 0 | 637 → 607 Mio |
| « Verrous » | 25 | 25 | 0 | 0 | **1 (test_25)** | 607 → 1 069 Mio |
| Correction VA-001 | 2 | 2 | 0 | 0 | 0 | 1 072 → 1 102 Mio |
| Mode économique | 20 | 20 | 0 | 0 | 0 | 1 103 → 1 291 Mio |
| VA-009 | 12 | 12 | 0 | 0 | 0 | 1 292 → 1 294 Mio |
| E1 PAUSE | 5 | 5 | 0 | 0 | 0 | 1 284 → 1 272 Mio |
| **A1 autorisation** | **24** | **24** | 0 | 0 | 0 | 1 274 → 1 287 Mio |

**Les 2 erreurs de la suite « échecs »** :
- test_08 : verrou STOP levé en cours de test ;
- test_09 : le sous-processus a dépassé son délai de 12 s.

Elles sont apparues pendant une période de forte lenteur de la machine (pilotage : 55 s au lieu de 5 s ; « échecs » :
108 s). Le contrôleur se bloque par sécurité (STOP) si la base SQLite ne répond pas dans le délai d'une seconde.
**Relancée seule deux fois : 14/14 et 14/14** (`PREUVES\tests\test_failures-A1-relance-isolee*.txt`).
Hypothèse : erreurs intermittentes dues à la charge. Point à surveiller.

**Tests négatifs A1 (test_a1_auth.py) :**
- aucun PIN (t01) ;
- PIN faux et compteur (t02) ;
- 3 PIN faux, blocage qui survit au redémarrage, réarmement par l'outil seulement et après le délai (t03) ;
- contrôleur lancé par un script avec commandes injectées, PIN jamais réaffiché (t04) ;
- PIN valide mais rendu réel refusé, puis STOP qui annule (t05) ;
- diagnostic désactivé (t06) ;
- aucune trace du PIN ni du jeton dans la base brute, les journaux, l'état ou les erreurs (t07) ;
- paramètres scrypt et formats (t08) ;
- tickets : absent, forgé, de test sur un mode réel, mauvais mode, mauvais dossier, périmé, réutilisé (t09) ;
- lot fermé, lot de 5 refusé (t10) ;
- autorisation absente, malformée, fictive ou destinée à une autre tentative (a01) ;
- réutilisation (a02) ;
- délai écoulé, et horloge Windows avancée sans prolongation (a03) ;
- redémarrage et autre instance (a04) ;
- STOP entre l'autorisation et le lancement (a05) ;
- fermeture (a06) ;
- 12 demandes simultanées, une seule admise (a07) ;
- RAM insuffisante, sans consommer ni l'autorisation ni la cadence (a08) ;
- réglages modifiés (a09) ;
- blocage (a10) ;
- tâche hors du lot (a11) ;
- chaque contrôle refuse sous son propre nom (a12) ;
- STOP refuse la délivrance (a13) ;
- diagnostic réactivé sans mesure, avec RAM basse ou sans autorisation (d01).

**Mutations** (`tests\mutations.txt`) : **31/31 détectées**. Chaque vérification retirée en mémoire fait échouer au moins
un test. Une première version de a02 masquait la mutation « usage unique », car la clé unique de quiz_admission bloquait
déjà la réutilisation. Le test exige maintenant que le refus vienne de l'autorisation elle-même.

## 4. Preuve que le rendu réel est refusé par défaut (`tests\preuve-rendu-reel-refuse.txt`)
- `real_render_enabled = False` et `diagnostic_h264_enabled = False`.
- `require_render_authorization()` lève `PermissionError : Real render locked`.
- Aucun PIN personnel configuré.
- Tests t05 et a01 à a13 : sans l'indicateur, même un PIN valide ne permet aucune admission réelle.

## 5. Limites (noir sur blanc)
- **Même compte Windows** : un programme qui tourne sous le même compte peut espionner la frappe ou simuler une action.
  Règle V1 : les autorisations et les rendus réels sont faits **uniquement par Billel, IA fermées**.
- **Mémoire de Python** : rien ne garantit l'effacement du PIN en mémoire (chaînes immuables). La même limite vaut pour
  le TextBox de Pilotage.
- **Tickets de FixtureTree** : ils protègent contre les erreurs, **pas contre un attaquant**. Tout code Python du même
  processus peut demander un ticket au moteur.
- Le réarmement du banc (`arm`) reste une confirmation fictive, sans PIN. A1 ne protège que l'autorisation de rendu réel.
- Aucune commande « rendre » n'est branchée dans l'interface : une autorisation accordée ne peut servir à rien tant que
  real_render_enabled est false.
- test_25 appelle FixtureTree sans ticket : il échouerait aussi pour cette raison s'il était exécuté.
- owner_auth.py n'est plus utilisé par le chemin réel (le PIN le remplace) ; il est conservé tel quel.
- Pilotage-A1.exe : compilé, **non exécuté**. Ses modes de preuve écraseraient les captures PILOTAGE-*.png existantes.
- Les valeurs choisies (validité de 120 s, délai de réarmement de 900 s, ticket de 30 s) sont à valider par Billel.

## 6. Intégrité
viral-agent 40/40, sauvegarde 4/4, finalisation 207/207 : SHA-256 identiques. DARKMATTER inchangé (90 fichiers,
dernière écriture 14:20). CLAUDE.md = AGENTS.md. BigBrother non lu.

## 7. Recommandations
1. Billel configure lui-même son PIN avec `configure_pin.py set`, toutes les IA fermées, puis vérifie Pilotage-A1.exe.
2. Décider si `arm` doit aussi exiger le PIN.
3. Surveiller les erreurs intermittentes de la suite « échecs » sous forte charge.
4. Phases suivantes (décisions provisoires, non implémentées) : récupération de 5 minutes minimum, plafond d'un lot de 5
   par jour, validité maximale d'un lot de 6 heures.

**ARRÊT.** J'attends une nouvelle autorisation de Billel pour la phase suivante.
