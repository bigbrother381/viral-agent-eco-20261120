# VIRAL AGENT V1 — Phase A1.1 (durcissement) : rapport final (20/11/2026)

Décideur : Billel · Coordinateur : Akira · Auditeur : Claude · Exécutant : Claude Code
Copie de travail : C:\dev\viral-agent-eco-20261120 · Preuves : PREUVES\a1-1-20261120\

**real_render_enabled = false. Aucun rendu réel, aucun encodeur, test_25 NON EXÉCUTÉ, aucun PIN personnel configuré
ni demandé, configure_pin.py jamais exécuté, aucune modification de CLAUDE.md ni d'AGENTS.md, aucune installation,
aucun commit.**

## 0. Avant modification
- La copie est identique au rapport A1 : 20 fichiers comparés, 0 écart. Pas de dossier `config` ; 1 165 Mio libres.
- Copies « avant » : `avant\` (10 fichiers) ; empreintes : `etat\empreintes-avant.txt` ; instantané : `etat\eco-avant-a1-1.json`.
- Campagne de référence : **131/131 réussis**, test_25 non exécuté (`tests\reference-avant\`).

## 1. Fichiers (diffs complets : `diffs\*.diff`)
| Fichier | Lignes | Objet |
|---|---|---|
| real_auth.py | +188 −42 | H1 : registre du fichier du PIN, contrôle nommé `pin_store`, incident journalisé, `set` refusé si un PIN a existé, `replace` avec l'ancien PIN, historique (PIN et real_render_enabled). M1 : verrou d'exclusivité, essai réservé en BEGIN IMMEDIATE avant tout scrypt, refus sans scrypt dès 3 essais ou en cas de blocage, un PIN correct ne débloque jamais, un échec de réarmement du PIN relance le délai. M2 : autorisation « arm » |
| adaptive.py | +28 | `configure_owner_pin`, `replace_owner_pin`, `issue_arm_grant`, `rearm`, `security_summary`, suivi des réglages au démarrage |
| pilot.py | +28 −8 | `arm` exige le PIN ; la confirmation consomme l'autorisation « arm » ; l'état affiche `security` et `security_incident` ; messages d'incident |
| configure_pin.py | +28 −37 | `set`, `replace` et `reset-lock` passent par le moteur et inscrivent l'empreinte au journal ; contrôleur fermé obligatoire (**non exécuté**) |
| Pilotage.cs → Pilotage-A1.exe | +15 −3 | ligne « Sécurité » (PIN configuré le … ; rendu réel …), incident en rouge, réarmement avec le PIN saisi masqué ; recompilé (77c15551…), **non exécuté** ; Pilotage.exe inchangé (3cca7900…) |
| test_pilot.py | +6 −2 | fixture : PIN de TEST aléatoire, enregistré par le moteur dans le dossier temporaire ; `arm` présente le PIN |
| test_a1_auth.py | +22 −15 | adaptation à `arm` avec PIN (t01, t03, t04, t06, d01, a13) ; t03 vérifie qu'un échec de réarmement relance le délai |
| **test_a1_1.py** (nouveau) | — | 13 tests H1, M1, M2 |

Empreintes « après » : `etat\empreintes-apres.txt`. Inventaire : 8 fichiers modifiés, 1 nouveau, aucun disparu, aucune
base de test existante modifiée.

## 2. Tests (une suite à la fois ; PIN de TEST aléatoires dans des dossiers temporaires)
Campagne après A1.1 (`tests\apres-A1-1\`) — **144/144 réussis, 0 échoué, 0 ignoré, 1 non exécuté (test_25)** :

| Suite | Lancés | Réussis | RAM libre avant → après |
|---|---|---|---|
| Pilotage | 18 | 18 | 1 080 → 1 093 Mio |
| Finalisation | 11 | 11 | 1 092 → 1 089 Mio |
| « Échecs » | 14 | 14 | 1 091 → 939 Mio |
| « Verrous » (test_25 non exécuté) | 25 | 25 | 941 → 941 Mio |
| Correction VA-001 | 2 | 2 | 942 → 947 Mio |
| Mode économique | 20 | 20 | 944 → 935 Mio |
| VA-009 | 12 | 12 | 937 → 938 Mio |
| E1 PAUSE | 5 | 5 | 939 → 945 Mio |
| A1 autorisation | 24 | 24 | 942 → 950 Mio |
| **A1.1 durcissement** | **13** | **13** | 952 → 952 Mio |

Nouveaux tests négatifs (test_a1_1.py) :
- h01 : fichier du PIN supprimé → autorisation, réarmement, `set` et réarmement du PIN refusés ; incident journalisé ;
  aucune recréation ; l'état persiste après redémarrage ;
- h02 : fichier modifié hors procédure → autorisation, `replace` et réarmement refusés, sans compter d'essai ;
- h03 : fichier non enregistré → refus ;
- h04 : `replace` uniquement avec l'ancien PIN (même compteur) ;
- h05 : historique affiché sans secret, changement de real_render_enabled journalisé (réglages de TEST) ;
- h06 : autorisation déjà délivrée refusée par le contrôle `pin_store` ;
- m01 : 10 PIN faux simultanés → **au plus 3 scrypt, jamais 2 en même temps**, blocage, 7 refus immédiats ;
- m02 : PIN correct après blocage → refus **sans aucun scrypt** ; le blocage persiste au redémarrage ;
- m03 : blocage apparu pendant une vérification correcte → refus, blocage conservé ;
- m04 : compteur remis à zéro seulement après un PIN correct non bloqué ;
- r01 : `arm` sans PIN ou avec un PIN faux → refus et comptage ; avec le bon PIN → réarmé, aucun cycle, aucune admission ;
- r02 : `arm` refusé si le PIN est bloqué ou si le fichier est modifié ;
- r03 : `rearm` exige une autorisation « arm » valide, annulée par un STOP, à usage unique.

**Mutations :**
- A1.1 (`tests\mutations-A1-1.txt`) : **13/13 détectées**.
- A1 rejouée sur le code A1.1 (`tests\mutations-A1-revalidees.txt`) : 30/32. Les deux mutations non détectées
  s'expliquent :
  - « contrôle pin_store retiré » : contrôle nouveau, que la série A1 ne vise avec aucun test ; détecté par la série
    A1.1 (h06) ;
  - « absence de PIN acceptée » : le refus est désormais d'abord fait par le registre du fichier, qui masque cette
    mutation (double barrière). Une mutation au nouvel emplacement est ajoutée à la série A1.1 et détectée.

## 3. M3 — trois passages de la suite « échecs », au calme (`tests\M3-echecs-x3\`)
| Passage | Résultat | Durée | RAM libre avant → après | Charge CPU avant |
|---|---|---|---|---|
| 1 | 14/14 | 72,4 s | 928 → 936 Mio | 2 % |
| 2 | 14/14 | 74,9 s | 931 → 944 Mio | 0 % |
| 3 | 14/14 | 71,2 s | 938 → 944 Mio | 3 % |

Les 2 erreurs observées en A1 sous forte charge ne se sont pas reproduites.

## 4. Preuve : rendu réel refusé, aucun PIN personnel (`tests\preuve-rendu-reel-refuse.txt`)
- real_render_enabled = False, diagnostic_h264_enabled = False.
- `require_render_authorization()` lève PermissionError : Real render locked.
- Aucun `config\owner_pin.json` ; pas de dossier `config`.

## 5. Règle proposée pour C:\dev\AGENTS.md et C:\dev\CLAUDE.md (NON appliquée : décision de Billel)
```
## VIRAL AGENT — PIN propriétaire et rendu réel (proposition A1.1)
- Aucune IA (Claude Code, Astra, Codex ou autre) ne modifie, ne crée, ne supprime ni ne lit le contenu du
  dossier config de VIRAL AGENT (owner_pin.json compris).
- Aucune IA n'exécute configure_pin.py, quel qu'en soit le mode (set, replace, reset-lock).
- Aucune IA ne change real_render_enabled ni diagnostic_h264_enabled, et ne modifie pas les tables
  pin_registry, pin_guard, render_grant ou settings_watch d'un journal réel.
- Aucune IA ne demande, ne saisit ni ne transmet le PIN de Billel.
- Les tests n'utilisent que des PIN de TEST, créés dans des dossiers temporaires.
- Toute anomalie (« INCIDENT : fichier du PIN … ») est signalée à Billel ; aucune IA ne la « répare ».
```

## 6. Limites (noir sur blanc)
- **Même compte Windows** : un programme qui tourne sous le même compte peut espionner la frappe ou simuler une action.
  Règle V1 : autorisations, réarmements et rendus réels faits **uniquement par Billel, IA fermées**.
- **Base modifiable** : un programme capable de modifier la base de données peut aussi effacer ou remplacer l'empreinte
  enregistrée du fichier du PIN, le compteur ou le blocage. Cette protection rend un remplacement **visible et plus
  difficile, pas impossible**.
- **Python** ne garantit pas l'effacement du PIN en mémoire. Même limite pour le champ de saisie de Pilotage-A1.
- **Tickets de FixtureTree** : ils protègent contre les erreurs, **pas contre un attaquant**.
- **API internes** : `Gate.resume` et les méthodes du moteur restent appelables directement par du code Python du même
  processus, ce que font les suites de test du moteur. Seule la **commande** `arm` du contrôleur exige le PIN.
- **Exclusivité** : elle vaut au sein du processus du contrôleur. Un seul contrôleur peut posséder une base (verrou de
  fichier), et `configure_pin.py` exige que ce contrôleur soit fermé.
- **Arrêt brutal** pendant `set` ou `replace` : si l'arrêt survient entre l'écriture du fichier et la validation en
  base, le fichier et l'empreinte enregistrée divergent et tout est refusé, ce qui est sûr. La remise en état
  demanderait alors une décision de Billel.
- **Pilotage-A1.exe** n'a pas été exécuté. Ses modes de preuve (`--preuve-ui` et `--preuve-ram`) ne gèrent pas encore la
  saisie du PIN pour `arm`, et ils écraseraient les captures existantes.
- **Délais** : délai de réarmement du PIN de 900 s, relancé à chaque échec. Validité des autorisations : 120 s.

## 7. Intégrité
viral-agent 40/40, sauvegarde 4/4, finalisation 207/207 : SHA-256 identiques. DARKMATTER inchangé (90 fichiers,
dernière écriture 14:20). CLAUDE.md et AGENTS.md inchangés (25438eb0…). BigBrother non lu.

**ARRÊT.** J'attends la décision de Billel et d'Akira avant A2.
