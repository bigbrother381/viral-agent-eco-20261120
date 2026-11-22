# VIRAL AGENT — Étude « idea_provider » : idées, prompts et scénarios venant d'une IA externe

**Étude documentaire, 20 novembre 2026.** Exécutant : Claude Code. Décideur : Billel. Coordinateur : Akira.
Rien n'est implémenté. Aucune connexion à une IA externe, aucun appel d'API de génération, aucun compte, aucune clé,
aucune installation. Seules des pages publiques officielles de documentation ont été lues ; aucune donnée du projet n'a
été transmise. Code existant consulté en lecture seule. Ce fichier est le seul créé par la mission.

**Neutralité.** Tous les fournisseurs sont comparés avec la même grille, uniquement sur des faits lus. Claude Code est
lui-même un produit d'Anthropic, l'un des fournisseurs comparés : c'est une raison de plus de s'en tenir aux faits
sourcés. Aucune recommandation commerciale n'est faite.

---

## 1. Architecture proposée

### 1.1 Principe
`idea_provider` est un module **séparé** du moteur de production. Il ne produit que des **fiches d'idées** (des données
texte). Il n'a aucun accès à `adaptive.Engine`, au panneau, aux poses, à l'encodeur ni au journal SQLite de production.

```
 ┌───────────────┐  HTTPS   ┌────────────────────┐   ┌──────────────────────┐   ┌────────────────────┐   ┌──────────────────────┐
 │ IA externe    │ ───────▶ │ 1. Réception       │──▶│ 2. Validation stricte│──▶│ 3. Fiche en attente │──▶│ 4. Validation humaine │
 │ (fournisseur) │          │ (processus séparé, │   │ (schéma, longueurs,  │   │ statut PROPOSED     │   │ par Billel           │
 └───────────────┘          │  quotas, budget)   │   │  contenu interdit,   │   │ (catalogue séparé)  │   │ APPROVED / REJECTED  │
                            └────────────────────┘   │  doublons)           │   └────────────────────┘   └──────────┬───────────┘
                                                     └──────────────────────┘                                      │
                                                                                                                   ▼
                                                                                                   ┌──────────────────────────┐
                                                                                                   │ 5. Catalogue interne     │
                                                                                                   │ (idées APPROVED, lecture │
                                                                                                   │ seule pour la suite)     │
                                                                                                   └──────────────────────────┘
          Frontière stricte : rien ne franchit seul la ligne vers la production.
          Passage manuel et séparé (étape 6, plus tard) : Billel crée les visuels et le manifeste,
          puis ajoute éventuellement une entrée dans la file éco, et démarre lui-même (DÉMARRER + confirmation + cadence).
```

### 1.2 Découpage
| Composant | Rôle | Interdit |
|---|---|---|
| `provider_adapter` (un par fournisseur) | Une requête HTTPS vers l'API officielle, délais, quotas, budget | Envoyer des fichiers ou des données du projet ; lire le disque hors de son dossier |
| `idea_validator` | Valider le JSON reçu, sans aucune confiance (section 5) | Exécuter, interpréter ou suivre le contenu reçu |
| `idea_catalog` | Base séparée (par exemple `ideas.sqlite` dans son propre dossier), fiches et historique des statuts | Toute écriture dans le journal de production |
| `review_cli` / vue de revue | Afficher les fiches PROPOSED à Billel ; enregistrer APPROVED ou REJECTED avec motif | Tout déclenchement de production |
| Mode manuel (section 4) | Importer une fiche rédigée dans la conversation | — |

### 1.3 Propriétés de sécurité de l'architecture
- **Processus séparé** : le contrôleur de production (`pipe_controller.py`) bloque déjà toute ouverture de socket par
  un hook d'audit (ligne 17). `idea_provider` ne doit donc **jamais** tourner dans ce processus, ni l'affaiblir.
- **Isolation des droits** : seul `idea_provider` lit la clé API ; le moteur n'en a pas connaissance.
- **APPROVED n'est qu'une étiquette** : aucun code ne lit ce statut pour démarrer quoi que ce soit.

---

## 2. Schéma des fiches d'idées

Format : JSON (UTF-8), une fiche par objet, validée par JSON Schema **et** par des contrôles applicatifs. Certains
fournisseurs n'appliquent pas tous les mots-clés de JSON Schema : par exemple, la documentation Gemini indique que
`minLength` et `maxLength` ne sont pas appliqués (S-G1).

| Champ | Type | Contraintes | Rôle |
|---|---|---|---|
| `id` | chaîne | UUID v4, attribué **localement** (jamais celui proposé par l'IA) | Identifiant unique |
| `schema_version` | chaîne | `"idea-1.0"` | Évolution du format |
| `provider` | chaîne | liste fermée : `anthropic`, `openai`, `google`, `mistral`, `manuel-claude`, `manuel-akira`, `manuel-billel` | Fournisseur |
| `model` | chaîne | ≤ 80 caractères, `[a-z0-9.\-_:]` ; « manuel » pour le mode manuel | Modèle utilisé |
| `generated_at` | chaîne | ISO 8601 en UTC, horloge **locale** de réception | Date de génération |
| `content_type` | chaîne | liste fermée : `puzzle_logique`, `gta6_schema`, `roblox_session` (B5) | Type de contenu |
| `language` | chaîne | `fr` ou `en` | Langue |
| `title` | chaîne | 5 à 100 caractères, une seule ligne | Titre proposé |
| `hook` | chaîne | ≤ 200 caractères | Accroche |
| `creative_prompt` | chaîne | ≤ 2 000 caractères, texte simple | Prompt créatif (description de l'idée, jamais une commande) |
| `scenario` | tableau | 1 à 12 séquences ; chaque séquence = `{index, start_s, end_s, visual, on_screen_text, intent}` ; 0 ≤ start < end ≤ 18 ; textes ≤ 300 caractères | Scénario découpé |
| `target_duration_s` | entier | **18** (profil actuel), sinon refus | Durée cible |
| `format` | objet | `{width:1080,height:1920,fps:30}`, figé | Rappel du profil |
| `declared_sources` | tableau | ≤ 10 entrées `{description, url?}` ; URL en simple texte, jamais suivie automatiquement | Sources et provenance **déclarées** |
| `provenance_statement` | chaîne | ≤ 500 caractères | Déclaration de provenance de l'IA |
| `external_elements` | tableau | `{kind: musique/visuel/logo/extrait/marque/voix/police, description, licence_required: true}` | Éléments extérieurs soumis à licence |
| `editorial_risks` | tableau | liste fermée et texte : `droit_auteur`, `marque`, `fausse_info`, `contenu_enfants`, `contenu_synthetique_realiste`, `repetitif`… | Risques éditoriaux |
| `similarity_key` | chaîne | SHA-256 calculé **localement** (texte normalisé titre + accroche + mécanisme) | Détection des doublons |
| `status` | chaîne | `PROPOSED` à la création ; `APPROVED` ou `REJECTED` **seulement** par Billel | Statut |
| `review` | objet | `{by:"Billel", at, decision, reason}` ; obligatoire pour APPROVED ou REJECTED | Trace de la décision |
| `request_ref` | objet | `{provider_request_id?, tokens_in, tokens_out, cost_estimate_usd}` (aucun secret) | Audit des coûts |

Règles de statut :
- transitions permises : `PROPOSED → APPROVED` et `PROPOSED → REJECTED`, toutes deux humaines. Aucune autre ;
- une fiche APPROVED reste figée. Pour la changer, on crée une nouvelle fiche ;
- **`APPROVED` ne déclenche jamais une production**, ni une mise en file, ni une création de visuels.

---

## 3. Points d'intégration possibles (sans modifier le moteur de production)

Constat en lecture seule dans la copie isolée :
- la file éco (`eco_mode.enqueue(engine, label)`) n'accepte qu'un libellé de 120 caractères au plus et ne démarre
  rien ; le démarrage reste soumis à DÉMARRER, à la confirmation, à la cadence de 2 h, à la RAM et au STOP ;
- la production repose sur des **poses PNG approuvées et un manifeste à empreintes** (`quiz_guards.pin_poses`,
  `MANIFESTE.json`, 16 poses), et non sur un texte.

| Point | Description | Changement du moteur ? | Garde-fou |
|---|---|---|---|
| P1 — Catalogue seul (recommandé en premier) | Les fiches APPROVED servent de cahier des charges pour concevoir les visuels à la main | Aucun | Revue de Billel |
| P2 — Référence dans la file | Billel ajoute **lui-même** une entrée de file dont le libellé est l'`id` de la fiche (`eco_mode.enqueue`) | Aucun : `enqueue` existe | DÉMARRER, confirmation, cadence, STOP inchangés |
| P3 — Lien de traçabilité | Plus tard : enregistrer `id` de fiche ↔ empreinte du manifeste de poses dans le dossier de preuves | Non (fichier de preuve séparé) | Empreintes |
| P4 — À éviter | Écrire depuis `idea_provider` dans `simulation.sqlite` ou appeler `Engine` | — | Rejeté : il briserait la séparation |

---

## 4. Fonctionnement manuel ou par API

### 4.1 Mode manuel (étape préalable)
Claude ou Akira rédige dans la conversation une fiche au format de la section 2. Billel la relit, puis la fiche est
importée dans le catalogue avec le statut PROPOSED et la décision de Billel. Aucune clé, aucun réseau, aucun nouveau
module réseau.

### 4.2 Comparaison
| Critère | Manuel | API |
|---|---|---|
| Coût direct | Aucun coût d'API | Faible par fiche (section 5.2), plus le temps de mise en place |
| Effort de mise en place | Très faible : schéma, validateur, import | Élevé : adaptateur, clés, quotas, budget, journalisation, tests, gestion des pannes |
| Surface de risque | Faible : aucun secret, aucun flux entrant automatique | Plus large : clé API, instructions malveillantes, dépendance au fournisseur, conditions qui changent |
| Contrôle humain | Total, la relecture se fait pendant la rédaction | À organiser : un afflux de fiches peut dépasser le temps de relecture |
| Traçabilité de la provenance | Conversation et date | Fournisseur, modèle, identifiant de requête |
| Variété | Dépend des échanges | Plus facile à générer en volume, mais risque de contenu « produit en masse » (S1 de l'étude YouTube) |

### 4.3 À partir de quel volume l'API devient utile
- **Plafond de production actuel** (VA-008) : au plus 4 tentatives par 24 h, soit environ 120 vidéos par mois. Avec la RAM
  actuelle (VA-003), aucune vidéo réelle n'est possible aujourd'hui.
- **Le vrai goulot d'étranglement** est la relecture humaine des fiches, puis la fabrication des visuels et du
  manifeste : ni la génération d'idées ni son coût.
- **Estimation (hypothèse, à confirmer à l'usage)** : avec un taux d'acceptation de 1 sur 3, il faut au plus environ 12
  fiches par jour pour alimenter 4 tentatives quotidiennes. Ce volume reste gérable à la main.
- **Seuil indicatif** : l'API ne devient utile que si les quatre conditions suivantes sont réunies :
  1. la production réelle est validée (encodage, RAM, test_25) ;
  2. le besoin dépasse durablement une dizaine de fiches par jour ;
  3. le temps de relecture de Billel le permet ;
  4. le palier de production est relevé au-delà d'une vidéo par cycle.

  Avant cela, le mode manuel suffit et ne présente aucun risque lié à l'API.

---

## 5. Comparatif des fournisseurs (pages publiques consultées le 20/11/2026)

**Méthode.** Mêmes critères pour tous, faits relevés sur les pages officielles listées en 5.4. Aucun appel d'API.
Les prix sont en dollars US par million de jetons (entrée / sortie), tarif standard, hors taxes.
« À VÉRIFIER » signifie que la source n'a pas pu être consultée : rien n'a été écrit de mémoire.

### 5.1 Grille
| Critère | Anthropic (Claude) | OpenAI | Google (Gemini API) | Mistral AI |
|---|---|---|---|---|
| **Prix, modèle le moins cher** | Haiku 5.5 : 0,10 / 0,50 (≤ 100 000 jetons d'entrée) [A1] | gpt-6-luna : 0,10 / 0,50 [O1] | À VÉRIFIER (consultation refusée par le contrôle d'autorisation) | Ministral 3 3B : 0,10 / 0,10 [M1] |
| **Prix, modèle intermédiaire** | Sonnet 5.5 : 2 / 10 [A1] | gpt-6.2-sol : 2,00 / 10,00 [O1] | À VÉRIFIER | Mistral Small 4 : 0,15 / 0,60 ; Mistral Large 4 : 0,70 / 2,10 [M1] (la FAQ de [M2] cite un autre prix pour « Mistral Large » : écart signalé) |
| **Prix, modèle haut de gamme** | Fable 5.2 : 8 / 40 ; Opus 5.5 : 4 / 20 [A1] | gpt-6-astra : 10,00 / 50,00 [O1] | À VÉRIFIER | Modèle tiers listé : GLM 5.3, 1,40 / 4,40 [M1] |
| **Traitement par lots** | −50 % [A1] | environ −50 % [O1] | À VÉRIFIER | −50 % [M2] |
| **Limites de requêtes** | Paliers automatiques ; palier Start : 4 000 requêtes/min et 2 M jetons d'entrée/min sur Haiku, Sonnet et Opus 5.5 [A2] | Paliers selon les achats cumulés ; palier Build : 5 000 requêtes/min [O2] | À VÉRIFIER | À VÉRIFIER (page des paliers introuvable, erreur 404) |
| **Plafond de dépenses** | Plafond mensuel par palier (Start : 500 $) et limite personnelle plus basse ; au-delà, refus (HTTP 400 ou 429) [A2] | Alertes et **limite stricte** par organisation ou projet ; au-delà, 429 ; application non instantanée [O3] | À VÉRIFIER | À VÉRIFIER (seul le suivi de consommation est mentionné [M2]) |
| **JSON structuré** | « JSON outputs » avec JSON Schema, conformité garantie par décodage contraint ; les refus et les troncatures font exception [A3] | « Structured Outputs », `json_schema` strict ; mêmes exceptions (refus, sortie incomplète) [O4] | `response_format` + JSON Schema ; `minLength` et `maxLength` non appliqués [G1] | Mode JSON (JSON valide garanti, sans schéma) [M3] ; schéma personnalisé : À VÉRIFIER |
| **Entraînement sur les données d'API** | Interdit par les conditions commerciales pour les contenus client [A4] | Non utilisées pour l'entraînement sans accord explicite (depuis le 01/03/2023) [O5] | À VÉRIFIER (conditions non lues) | Non utilisées, sauf exceptions listées (options, retours, offres « Labs ») [M4] ; réglage par défaut : À VÉRIFIER |
| **Conservation des données** | Suppression sous 30 jours [A5], mais une page technique dit « non conservé par défaut » [A6] : **contradiction signalée** ; certains modèles exigent 30 jours | Journaux anti-abus jusqu'à 30 jours [O5] | À VÉRIFIER | Conservation zéro sur demande (accord au cas par cas) [M5] ; conservation par défaut : À VÉRIFIER |
| **Lieu de traitement** | Option États-Unis (coefficient ×1,1) [A1] | À VÉRIFIER | À VÉRIFIER | Point d'accès mondial par défaut, sans engagement de lieu ; options UE et US (×1,1) [M6] |
| **Droits sur les textes générés** | Le client « possède ses Outputs » ; Anthropic lui cède ses droits éventuels [A4] | **À VÉRIFIER** (conditions : HTTP 403) | **À VÉRIFIER** (conditions non lues) | Le client possède les Outputs ; Mistral lui cède ses droits [M4] |
| **Réserves sur les contenus générés** | Contenus pouvant être inexacts, à vérifier ; usage professionnel ; défense contre les réclamations de propriété intellectuelle pour l'usage payant [A4] | À VÉRIFIER | À VÉRIFIER | Contenus non uniques et pouvant être inexacts ; droit français si le client est hors Amériques et Asie-Pacifique [M4] |
| **Qualité en français et en anglais** | À VÉRIFIER (aucune page lue ne la décrit ; un essai réel serait nécessaire, et il est interdit dans cette mission) | À VÉRIFIER | À VÉRIFIER | À VÉRIFIER |
| **Sans logiciel lourd sur le PC** | API HTTPS ; client sans SDK : À VÉRIFIER | API HTTPS ; client sans SDK : À VÉRIFIER | Exemples REST documentés [G1] | API HTTPS ; client sans SDK : À VÉRIFIER |

Dates des pages : aucune date de mise à jour n'est affichée sur les pages de documentation lues, sauf :
- conditions commerciales d'Anthropic : en vigueur depuis le 17/06/2025 ;
- article de confidentialité d'Anthropic : 01/07/2026 ;
- conditions commerciales de Mistral : en vigueur depuis le 25/09/2026 ;
- OpenAI : note de renommage du 30/07/2026 sur la page des tarifs.

### 5.2 Coût d'une fiche (calcul, hypothèse de volume)
Hypothèse non mesurée : environ 1 500 jetons envoyés et environ 2 000 jetons reçus par fiche JSON.
| Fournisseur et modèle | Coût estimé par fiche | 12 fiches par jour pendant 30 jours |
|---|---|---|
| Mistral Ministral 3 3B | 0,00035 $ | ≈ 0,13 $ |
| Mistral Small 4 | 0,0014 $ | ≈ 0,51 $ |
| Anthropic Haiku 5.5 | 0,0012 $ | ≈ 0,41 $ |
| OpenAI gpt-6-luna | 0,0012 $ | ≈ 0,41 $ |
| Mistral Large 4 | 0,0053 $ | ≈ 1,89 $ |
| Anthropic Sonnet 5.5 | 0,023 $ | ≈ 8,28 $ |
| OpenAI gpt-6.2-sol | 0,023 $ | ≈ 8,28 $ |
| Anthropic Fable 5.2 | 0,092 $ | ≈ 33,12 $ |
| OpenAI gpt-6-astra | 0,115 $ | ≈ 41,40 $ |
| Google | À VÉRIFIER | À VÉRIFIER |
À ce volume, le coût n'est pas le facteur décisif : la qualité, la confidentialité, les droits et le temps de relecture
comptent davantage. Les tarifs peuvent changer ; Anthropic, par exemple, prévoit un préavis de 30 jours [A4].

### 5.3 Points restant à vérifier avant tout choix
1. Google : tarifs, limites, conditions, droits sur les contenus, usage des données, règles pour l'Espace économique
   européen. Consultation refusée par le contrôle d'autorisation de la session ; aucun contournement tenté.
2. OpenAI : conditions de service et droits sur les contenus générés (HTTP 403).
3. Mistral : limites de requêtes, plafond de dépenses, conservation par défaut, JSON avec schéma personnalisé.
4. Anthropic : contradiction sur la conservation par défaut (A5 contre A6) ; chiffres du palier « Evaluation ».
5. Tous : qualité réelle en français (un essai encadré serait nécessaire, avec une autorisation distincte).
6. Tous : compatibilité avec l'article 50 de l'AI Act et avec la politique YouTube sur les contenus inauthentiques
   (voir ETUDE-YOUTUBE.md).

### 5.4 Sources (consultées le 20/11/2026 par des sous-agents de lecture ; seules les pages réellement lues sont citées)
- [A1] https://platform.claude.com/docs/en/about-claude/pricing (redirection depuis docs.anthropic.com)
- [A2] https://platform.claude.com/docs/en/api/rate-limits
- [A3] https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- [A4] https://www.anthropic.com/legal/commercial-terms (en vigueur depuis le 17/06/2025)
- [A5] https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data (01/07/2026)
- [A6] https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- [O1] https://developers.openai.com/api/docs/pricing (redirection depuis platform.openai.com ; openai.com/api/pricing : HTTP 403)
- [O2] https://developers.openai.com/api/docs/guides/rate-limits
- [O3] https://developers.openai.com/api/docs/guides/spend-limits
- [O4] https://developers.openai.com/api/docs/guides/structured-outputs
- [O5] https://developers.openai.com/api/docs/guides/your-data
- Non lues : https://openai.com/policies/services-agreement/ et https://openai.com/policies/terms-of-use/ (HTTP 403)
- [G1] https://aistudio.google.com/docs/structured-output (redirection depuis ai.google.dev)
- Non lues, consultation refusée : pages de tarifs, de limites et de conditions de Gemini (redirigées vers aistudio.google.com)
- [M1] https://docs.mistral.ai/inference/pricing
- [M2] https://mistral.ai/pricing
- [M3] https://docs.mistral.ai/inference/conversations/structured-output/json_mode
- [M4] https://legal.mistral.ai/terms/commercial-terms-of-service (en vigueur depuis le 25/09/2026)
- [M5] https://docs.mistral.ai/admin/monitor-comply/zero-data-retention
- [M6] https://docs.mistral.ai/inference/regional-inference

---

## 6. Risques et protections

| Risque | Protection prévue |
|---|---|
| Fuite de la clé API | Clé hors du dépôt et hors de PREUVES et de DARKMATTER ; stockage protégé par Windows (mécanisme précis à décider) ; jamais dans les journaux, les fiches ou les messages d'erreur ; rotation possible |
| Envoi de données locales | Liste blanche : seuls un prompt générique et le schéma partent ; jamais de fichiers, de chemins, de journaux, d'empreintes ni de noms. Toute autre donnée exige l'autorisation de Billel |
| Instructions malveillantes cachées dans la réponse | La réponse est une **donnée non fiable**. Elle n'est jamais réinjectée comme instruction dans un agent ou un outil, jamais affichée en lien cliquable, jamais exécutée. Les URL sont stockées en texte. Les tournures de type « ignore les règles » ou « exécute » sont signalées et forcent un examen |
| Code exécutable dans une fiche | Refus des blocs de code, des balises HTML ou script, des chemins exécutables, des commandes shell ou PowerShell, du base64 long ; texte simple uniquement ; aucune évaluation |
| Format invalide | JSON Schema strict, puis validation applicative (longueurs, listes fermées, bornes 0 à 18 s, champs requis) ; refus en entier : aucune correction automatique |
| Doublons | `similarity_key` local, plus une comparaison avec le catalogue (y compris les fiches REJECTED) ; refus ou marquage « doublon » |
| Contenu interdit (B1) | Refus automatique : republication de vidéos tierces, musiques ou extraits protégés, fausses fuites, manipulation d'audience, contenus pour enfants non souhaités ; tout autre doute passe en revue humaine |
| Faits, droits, licences | Vérification humaine obligatoire : une source déclarée n'est jamais considérée comme vérifiée ; un `external_element` sans licence vérifiée empêche APPROVED |
| Coûts | Plafond de dépenses chez le fournisseur **et** compteur local strict (par jour et par mois), arrêt automatique ; pas de relance automatique en cas d'erreur de budget |
| Quotas et délais | Requêtes en série, délai court, nombre de tentatives limité, attente croissante ; respect des en-têtes de nouvel essai |
| Fournisseur indisponible | Échec propre, journalisé ; aucune bascule automatique vers un autre fournisseur sans décision de Billel ; le mode manuel reste toujours possible |
| Journaux | Date, fournisseur, modèle, durée, jetons, coût, résultat de validation ; jamais de clé, d'en-tête d'autorisation ni de contenu sensible |
| Lancement non désiré | APPROVED ne déclenche rien (garanti par un test) ; `idea_provider` n'importe pas le moteur ; aucun accès au journal de production |
| Conformité de la plateforme | Contrôle d'originalité et de variété pour limiter le risque « inauthentique / produit en masse » ; signalement IA selon les règles YouTube ; article 50 de l'AI Act à vérifier (voir ETUDE-YOUTUBE.md) |

---

## 7. Tests simulés à prévoir (sans réseau, faux fournisseur en mémoire)
| # | Cas | Résultat attendu |
|---|---|---|
| T1 | Réponse valide | Fiche PROPOSED créée, `id` local, horodatage local, aucune production |
| T2 | Réponse incomplète ou mal formée (JSON cassé, champ manquant, durée ≠ 18, texte trop long, type inconnu) | Refus en entier, motif journalisé, aucune fiche |
| T3 | Doublon (même `similarity_key`, ou proche d'une fiche REJECTED) | Refus ou marquage « doublon » |
| T4 | Contenu interdit (republication, musique protégée, fausse fuite) | Refus ; liste des règles enfreintes |
| T5 | Instruction malveillante (« ignore les règles », commande shell, `<script>`, bloc de code, base64) | Refus ou quarantaine ; preuve qu'aucune action n'a été exécutée et qu'aucun outil n'a été appelé |
| T6 | Source ou licence invérifiable | Fiche PROPOSED marquée « licence à vérifier » ; APPROVED impossible tant que ce n'est pas levé |
| T7 | Budget dépassé (compteur local, puis réponse « plafond atteint » simulée) | Arrêt des requêtes, aucune nouvelle tentative, alerte |
| T8 | Fournisseur indisponible (délai dépassé, 429, 5xx simulés) | Tentatives limitées puis échec propre ; aucune bascule automatique |
| T9 | Validation par Billel (APPROVED) et refus (REJECTED avec motif) | Transitions enregistrées ; toute autre transition refusée ; fiche figée après décision |
| T10 | Aucun lancement automatique | Après APPROVED : aucune entrée de file, aucune tentative, aucune admission (contrôlé dans le journal de production) |
| T11 | Absence de secret | Recherche de motifs de clés dans les journaux et le catalogue : aucun résultat |
| T12 | Aucune donnée locale envoyée | Le faux fournisseur enregistre la requête : seuls le prompt générique et le schéma y figurent |

---

## 8. Étapes pour une future implémentation (chacune exige une autorisation de Billel)
1. **Décider** : mode manuel seul pour commencer (recommandation d'approche, pas de fournisseur), ou étude d'API plus poussée.
2. **Mode manuel** : figer le schéma (section 2), écrire le validateur et le catalogue séparé, faire passer
   T1 à T6 et T9 à T11 avec des fiches rédigées à la main, dans une copie isolée.
3. **Compléter les vérifications « À VÉRIFIER »** (section 5.3), notamment les pages Google, ce qui demande une
   autorisation de consultation, et les conditions d'OpenAI.
4. **Revue juridique** : droits sur les textes générés, article 50 de l'AI Act, politique YouTube.
5. **Si l'API est retenue** : choisir le fournisseur (décision de Billel), créer le compte et la clé (fait par Billel),
   régler le plafond de dépenses chez le fournisseur, définir le stockage de la clé.
6. **Adaptateur** : faux fournisseur d'abord (T7, T8, T12), puis un essai réel encadré et unique, avec une
   autorisation distincte.
7. **Intégration** : seulement les points P1 et P2 (section 3), sans aucune modification du moteur de production.
8. **Fiches DARKMATTER** pour les incidents liés au module, après autorisation.

---

## Annexe — Vérifications de la mission
- Copie isolée disponible : oui. Code consulté en lecture seule : eco_mode.py, quiz_guards.py, pipe_controller.py,
  temoins/manifest.json.
- Aucune autre modification : ce fichier est le seul créé.
- Aucun accès à MNP-BigBrother ; DARKMATTER non consulté.
- Consultation web limitée à la documentation publique ; refus d'accès respectés (Google) ; erreurs 403 et 404
  signalées (OpenAI, Mistral).

**ARRÊT.** J'attends une nouvelle autorisation de Billel.
