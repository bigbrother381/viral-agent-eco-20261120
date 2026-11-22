# VIRAL AGENT — Étude de la future publication YouTube

**Statut : étude documentaire, 20 novembre 2026.** Rien n'est implémenté : pas de code de publication, pas de file
de publication, pas d'OAuth, pas de dépendance installée, pas de connexion à YouTube, pas d'appel à un service externe
(hors consultation de pages publiques d'aide pour cette étude). Ce document n'est **pas** une conformité juridique certifiée.

---

## 1. Architecture future, en cinq étages séparés

Chaque étage a son propre verrou et ne peut pas déclencher l'étage suivant tout seul.

| # | Étage | Rôle | Entrée → sortie | Verrous déjà prévus ou à prévoir |
|---|---|---|---|---|
| 1 | Fabrication | Encoder une vidéo à partir de poses originales approuvées | Poses + manifeste → MP4 candidat | Mode économique (1 vidéo, 2 h, file FIFO), RAM ≥ 1 024 Mio, STOP GLOBAL, autorisation réelle de Billel (non installée) |
| 2 | Validation du vrai MP4 | Prouver que le fichier est conforme | MP4 candidat → preuve de décodage + SHA-256 | Validateur existant : piste vidéo unique, 540 images, 30 i/s, 1080 × 1920, comparaison aux poses ; seul état autorisé à devenir `COMPLETE` |
| 3 | Stockage sur SSD | Conserver la vidéo validée hors Temp et hors OneDrive | MP4 validé → copie durable + empreinte | Destination à choisir par Billel ; copie sans écrasement ; vérification de l'empreinte après copie |
| 4 | Gestion de la publication | Préparer les métadonnées et la liste de vérification | Vidéo stockée → dossier de publication | Liste de vérification (section 3.10), validation humaine de Billel pour **chaque** vidéo, journal d'audit |
| 5 | Publication YouTube | Envoyer la vidéo approuvée | Dossier approuvé → vidéo en ligne | Compte, OAuth et API **non créés** ; autorisation explicite de Billel par envoi ; arrêt possible par STOP GLOBAL |

Principes : une vidéo à la fois, une preuve à la fois, une décision à la fois. Les étages 4 et 5 ne lisent que des
vidéos à l'état `COMPLETE`, que seul l'étage 2 peut attribuer. Aujourd'hui, aucune vidéo n'a cet état.

## 2. Risques, prérequis et décisions à prendre

**Prérequis avant toute publication**
1. Validation complète du mode économique, y compris test_25 avec l'encodeur réel (aujourd'hui NON EXÉCUTÉ).
2. Un essai d'encodage réel autorisé, mesuré en RAM (le PC a aujourd'hui moins de 1 024 Mio libres).
3. Le choix du SSD de stockage.
4. Un authentificateur réel du propriétaire (Windows Hello ou FIDO2) : non enrôlé, à décider par Billel.
5. La création et la sécurisation du compte YouTube et des accès API : hors périmètre, à décider.

**Risques principaux**
- Démonétisation de toute la chaîne si les vidéos paraissent produites en masse ou répétitives (section 3.2).
- Réclamations de droits (musique, visuels de jeux, marques) : section 3.1.
- Mauvaise classification du public : section 3.8.
- Publication involontaire : impossible tant que les étages 4 et 5 n'existent pas, mais à verrouiller dès leur conception.
- Fuite d'identifiants : les jetons OAuth devront être gardés hors des dépôts, des preuves et de DARKMATTER.

**Décisions qui reviennent à Billel** : ligne éditoriale finale, classification de chaque vidéo, choix du SSD,
choix de l'authentificateur, création du compte et de l'accès API, choix des sources sonores, et chaque publication.

---

## 3. Conformité éditoriale, juridique et plateforme

**Avertissement.** Cette section résume des pages publiques consultées le 20 novembre 2026. Les règles changent
souvent. Elle ne remplace pas un avis juridique. Tout point marqué « À VÉRIFIER — source non consultée » ne doit
pas être considéré comme un fait.

### Sources consultées

| Réf. | Source | Consultée | Remarques |
|---|---|---|---|
| S1 | YouTube Help, « YouTube channel monetization policies », https://support.google.com/youtube/answer/1311392 | 20/11/2026 | Aucune date de mise à jour affichée. Note datée du 15 juillet 2025 : renommage de la politique « repetitious content » en « inauthentic content ». La section correspondante porte encore le titre « Generic or Repetitive Content ». |
| S2 | YouTube Help, page servie sous le titre « Disclosing use of GenAI content », https://support.google.com/youtube/answer/14328491 | 20/11/2026 | Aucune date de mise à jour affichée. Le titre diffère de l'intitulé prévu par la mission (« contenus modifiés ou synthétiques »). |
| S3 | YouTube Help, « Determining if your content is "made for kids" », https://support.google.com/youtube/answer/9528076 | 20/11/2026 | Aucune date de mise à jour affichée. |
| S4 | Commission européenne, « Regulatory framework for AI », https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai | 20/11/2026 | Page de présentation ; les documents liés n'ont pas été ouverts. |
| S5 | artificialintelligenceact.eu, article 50, https://artificialintelligenceact.eu/article/50/ | 20/11/2026 | **Miroir non officiel.** Le texte officiel EUR-Lex n'a pas pu être lu (réponse vide). |

### 3.1 Droits d'auteur, marques et Content ID
- S1 cite les réclamations Content ID parmi les cas où YouTube peut retenir ou ajuster les revenus, et précise que la
  politique sur les contenus réutilisés est distincte de l'application du droit d'auteur, qui continue de s'appliquer.
- Fonctionnement détaillé de Content ID, des réclamations et des contestations : **À VÉRIFIER — source non consultée**
  (page liée : https://support.google.com/youtube/answer/6013276).
- Marques (logos, noms de jeux, personnages) et règles des éditeurs (Rockstar/Take-Two, Roblox) : **À VÉRIFIER — source non consultée.**
- Règle interne B1 : uniquement du contenu original ; tout élément extérieur exige l'accord écrit de Billel, avec licence et provenance vérifiées.

### 3.2 Contenus inauthentiques, répétitifs ou produits en masse (S1, 20/11/2026)
- Ne sont pas monétisables les contenus produits en masse, génériques ou répétitifs, notamment ceux qui semblent
  faits à partir d'un modèle, ou qui paraissent répétitifs quand on regarde plusieurs vidéos de la chaîne à la suite.
- Exemples refusés cités : contenus similaires avec peu de valeur éducative, peu de commentaire ou de récit et une
  variation minimale ; diaporamas, scénarios sur modèle ou textes défilants avec peu ou pas de récit ; contenus
  générés par IA à partir de modèles génériques donnant une impression de production en masse.
- Exemples acceptés cités : même introduction et même conclusion, si l'essentiel de chaque vidéo est différent ; séries
  avec des personnages récurrents, si chaque épisode a son propre concept.
- L'usage d'outils automatisés ou de modèles est accepté si le résultat montre une vision créative propre.
- **Conséquence pour VIRAL AGENT :** c'est le risque n° 1 d'une production de puzzles en série. Il faut varier vraiment
  le mécanisme de résolution, le thème, l'accroche, l'animation et la révélation (ligne éditoriale, priorité 1).
  Changer seulement les couleurs ne suffit pas. Le mode économique, une vidéo toutes les deux heures au plus, réduit
  le volume mais ne garantit pas l'originalité.

### 3.3 Contenus réutilisés (S1, 20/11/2026)
- Définition : reprendre des contenus déjà présents sur YouTube ou ailleurs, sans commentaire original important,
  sans modification substantielle et sans valeur éducative ou divertissante ajoutée.
- La politique s'applique à la chaîne entière et vaut **même avec la permission** du créateur d'origine.
- Refusés selon S1 : compilations venant d'autres réseaux sociaux, contenus téléchargés sans modification
  substantielle, chansons modifiées en hauteur ou en vitesse, entre autres.
- Ces cas sont déjà exclus par la règle B1.

### 3.4 Signalement des contenus synthétiques ou modifiés (S2, 20/11/2026)
- Un signalement est obligatoire pour un contenu réaliste créé ou modifié par IA qui :
  - fait dire ou faire à une personne réelle ce qu'elle n'a pas dit ou fait ;
  - modifie des images d'un lieu ou d'un événement réel ;
  - génère une scène réaliste qui n'a pas eu lieu ;
  - crée une musique qui est l'élément principal de la vidéo.
- Pas de signalement requis, selon S2, pour :
  - les contenus manifestement irréalistes ou animés ;
  - les retouches mineures ;
  - l'aide à la production (plan, script, miniature, titre, infographie) ;
  - le clonage de **sa propre** voix pour une voix off ;
  - les séquences de jeu vidéo.
- Le signalement se fait dans YouTube Studio, rubrique « AI use », au moment de l'envoi. YouTube peut aussi poser une
  étiquette automatiquement, par exemple grâce aux métadonnées C2PA. Ne jamais signaler alors que c'est requis expose
  à une étiquette imposée, au retrait de contenus ou à la suspension du Programme Partenaire. Le signalement seul ne
  réduit ni l'audience ni la monétisation.
- **Lecture pour VIRAL AGENT (hypothèse à valider)** : des puzzles géométriques animés et manifestement non réalistes
  ne devraient pas exiger de signalement. Une voix synthétique qui n'est pas celle de Billel, ou une musique générée
  par IA au premier plan, pourrait l'exiger. Point à revérifier avant la première vidéo de chaque type.

### 3.5 AI Act, transparence (article 50)
- Date d'application : la Commission (S4, 20/11/2026) indique que le règlement est applicable depuis le 2 août 2026,
  avec des exceptions, et que les règles de transparence s'appliquent depuis août 2026. Le texte de l'article 113 n'a
  **pas** été lu dans sa version officielle : **À VÉRIFIER — source non consultée (EUR-Lex)**.
- Lignes directrices : la Commission (S4) liste au **20-07-2026** des lignes directrices sur les obligations de
  transparence des fournisseurs et des déployeurs de certains systèmes d'IA. Cette date est relevée sur la page de
  liste ; le document lui-même n'a pas été ouvert. La Commission cite aussi un code de bonnes pratiques sur le
  marquage et l'étiquetage des contenus générés par IA, dont la date de publication n'est **pas** confirmée, et un
  avis de la Commission listé au 09-07-2026.
- Contenu de l'article 50, d'après le miroir **non officiel** (S5, à revérifier sur le texte officiel) :
  - **Fournisseurs** de systèmes d'IA générant des contenus de synthèse : marquage dans un format lisible par machine.
  - **Déployeurs** de systèmes produisant des « hypertrucages » (images, audio, vidéo) : obligation de signaler leur
    caractère artificiel. Pour les œuvres manifestement artistiques, créatives, satiriques ou fictionnelles,
    l'obligation est allégée : signaler l'existence du contenu de façon appropriée, sans gêner l'œuvre.
  - **Textes** publiés pour informer le public sur des questions d'intérêt public : signalement, sauf contrôle
    éditorial humain avec responsabilité éditoriale.
- La Commission (S4) mentionne un « AI Omnibus », entré en vigueur le 27 juillet 2026, qui modifie des dates
  concernant les systèmes à haut risque. Son effet éventuel sur l'article 50 : **À VÉRIFIER — source non consultée.**
- **Questions juridiques ouvertes** : VIRAL AGENT est-il « déployeur » au sens de l'article 50 quand il utilise un outil
  d'IA ? Des visuels de puzzles abstraits sont-ils hors du champ des hypertrucages ? Des textes sur GTA 6
  relèveraient-ils de l'« intérêt public » ? Ces points sont à faire valider par un juriste.

### 3.6 Provenance et licence de chaque élément extérieur
Pour chaque élément qui n'a pas été créé par le projet : source exacte, titulaire des droits, licence (copie
conservée), usages permis (commercial ou non, plateformes, durée, territoire), obligation d'attribution, date de
vérification, empreinte SHA-256 du fichier, et accord écrit de Billel. Sans cela, l'élément n'est pas utilisé.

### 3.7 Droit d'utiliser ≠ droit de monétiser
- Avoir le droit d'utiliser un élément ne rend pas la vidéo monétisable : S1 précise que la politique sur les contenus
  réutilisés s'applique même avec permission, et que les vidéos peuvent être refusées pour un caractère répétitif ou
  produit en masse, sans aucun problème de droits.
- Certaines licences musicales autorisent la publication mais pas la monétisation, ou déclenchent des réclamations
  Content ID : **À VÉRIFIER — source non consultée** pour chaque fournisseur.

### 3.8 « Conçu pour les enfants » ou non (S3, 20/11/2026)
- Base : accord de YouTube avec la FTC américaine et loi COPPA (enfants de moins de 13 ans aux États-Unis), plus les
  autres lois applicables. La classification relève de la responsabilité légale du créateur, qui ne doit pas s'en
  remettre aux systèmes de YouTube.
- Facteurs cités : sujet de la vidéo, public visé ou réel, enfants à l'écran, personnages ou jouets attirant les
  enfants (y compris animés), langage destiné aux enfants, activités qui les attirent (jeux simples, éveil), chansons
  ou histoires pour enfants, publicité ciblant les enfants. Aucun facteur ne décide seul.
- Un contenu « grand public » qui plaît à tous sans viser spécifiquement les enfants se classe « non conçu pour les
  enfants ». Un public « mixte », qui vise aussi les enfants même de façon secondaire, se classe « conçu pour les enfants ».
- Les conséquences précises d'une mauvaise classification (fonctions désactivées, sanctions) ne figurent pas sur S3 :
  **À VÉRIFIER — source non consultée**. Le droit européen (RGPD, DSA) n'y est pas détaillé : **À VÉRIFIER.**

### 3.9 Validation humaine obligatoire
Aucune vidéo n'est publiée, même en mode privé, sans la validation explicite de Billel pour **cette** vidéo, après
lecture de la liste de vérification. Une validation ne vaut jamais pour une autre vidéo.

### 3.10 Liste de vérification documentaire (pour chaque future vidéo)

**A. Avant la première vidéo d'un nouveau type** (puzzle d'un nouveau genre, GTA 6, Roblox, nouvelle voix, nouvelle musique)
- [ ] Revérifier S1, S2 et S3, et noter la date de consultation.
- [ ] Revérifier l'article 50 sur le texte officiel (EUR-Lex), et les lignes directrices de la Commission.
- [ ] Vérifier les règles de l'éditeur concerné (Rockstar/Take-Two, Roblox) si un jeu est évoqué.

**B. Contenu**
- [ ] Tous les visuels sont originaux (sources et poses listées, empreintes dans le manifeste).
- [ ] Aucune vidéo, musique, logo ou visuel tiers sans licence vérifiée et accord de Billel (B1).
- [ ] La vidéo diffère réellement des précédentes : mécanisme, thème, accroche, animation, révélation.
- [ ] Aucune fausse fuite, aucune fausse information ; pour GTA 6, faits vérifiés séparés des hypothèses.
- [ ] Roblox : noms et identifiants des joueurs tiers masqués.

**C. Son**
- [ ] Voix : origine identifiée (Billel, autre personne avec accord écrit, voix synthétique avec licence).
- [ ] Musique : licence permettant la publication **et** la monétisation, copie de la licence conservée.
- [ ] Volume voix et musique contrôlé.

**D. Fichier**
- [ ] État `COMPLETE` attribué par le validateur (540 images, 30 i/s, 1080 × 1920), empreinte SHA-256 notée.
- [ ] Copie durable sur le SSD choisi, empreinte vérifiée après la copie.

**E. Paramètres de publication**
- [ ] Signalement « AI use » décidé selon S2, avec justification écrite.
- [ ] Audience « conçu ou non conçu pour les enfants » décidée selon S3, avec justification écrite.
- [ ] Titre, description et miniature exacts et non trompeurs ; aucune incitation à manipuler vues ou abonnés.

**F. Décision**
- [ ] Validation explicite de Billel pour cette vidéo, datée.
- [ ] STOP GLOBAL vérifié juste avant l'envoi.

---

## 4. Ligne éditoriale (B5, décision de Billel)
1. **Puzzles de logique** (priorité 1) : vidéos entièrement originales, défis visuels, formes, blocs manquants,
   difficulté progressive. Varier vraiment les façons de résoudre, les thèmes, les accroches, les animations et les
   révélations, pas seulement les couleurs.
2. **GTA 6** (priorité 2) : uniquement des schémas et illustrations originaux, avec les informations vérifiées
   séparées des hypothèses. Aucun visuel, extrait, musique ou bande-annonce de Rockstar/Take-Two sans autorisation ou
   exception juridique applicable, évaluée au cas par cas.
3. **Roblox** (priorité 3, plus tard) : séquences originales tirées des propres sessions du projet, en respectant les
   règles applicables (**À VÉRIFIER — source non consultée**), noms et identifiants des joueurs tiers masqués. Aucune
   capture ni publication autorisée aujourd'hui.

Voir aussi : PROPOSITION-AUDIO.md, PUBLIC-CIBLE.md, FEUILLE-DE-ROUTE-DETECTEUR.md.

---

## Addendum YouTube et gestion du stockage — décision du 20 novembre 2026

**Décision de Billel.** Cette politique de suppression des vidéos remplace toute politique de suppression précédente.
**Statut : décision d'architecture, NON implémentée** (voir E).

### A. Suppression automatique après publication
Autorisation permanente, limitée aux **fichiers vidéo publiés du dossier de sortie**. La suppression n'est autorisée
que si **toutes** ces conditions sont remplies :
1. YouTube confirme la publication **et** la fin du traitement, et l'identifiant de la vidéo est enregistré ;
2. la vidéo est **disponible** sur YouTube, et pas seulement envoyée ;
3. au moins **10 minutes** se sont écoulées depuis la publication ;
4. la **fiche de provenance complète** est enregistrée : identifiant YouTube, date, SHA-256 du fichier publié,
   scénario, réglages, origine des visuels, validation de Billel, versions des outils et références des ressources ;
5. l'opération peut être **journalisée de façon fiable**.

En cas de confirmation absente, d'incohérence ou d'erreur : **aucune suppression**, et signalement à Billel.

### B. Corbeille et suppression définitive
- **Phase d'essai** : la suppression automatique envoie les vidéos dans la **corbeille de Windows**.
- **Phase future** : la suppression définitive est envisageable après une période d'observation sans incident,
  **uniquement sur nouvelle autorisation explicite de Billel**. Ce passage n'est **jamais automatique**, quelle que
  soit la durée sans incident.
- Si l'envoi à la corbeille échoue : **arrêt et signalement**. Jamais de suppression définitive en solution de secours.
- Note : la corbeille ne libère pas d'espace disque tant qu'elle n'est pas vidée.

### C. Nettoyage manuel depuis l'interface de pilotage
Deux commandes distinctes :
- **« Supprimer les vidéos publiées »** ;
- **« Tout supprimer, y compris les non publiées »**, avec un avertissement renforcé qui indique le nombre de vidéos
  non publiées qui seront perdues.

Règles :
- résumé préalable (nombre de fichiers, taille totale, publiées et non publiées), puis confirmation explicite en
  **deux temps** ;
- corbeille de Windows obligatoire, sans suppression définitive de secours ;
- commandes **désactivées pendant une fabrication** ; STOP GLOBAL reste prioritaire ;
- déclenchement **uniquement par le clic de Billel**, jamais par une IA.

### D. Protections communes
- **Périmètre strict** : uniquement les fichiers vidéo du dossier de sortie. Les fiches de provenance, les preuves,
  les sauvegardes et DARKMATTER sont toujours exclus.
- Chaque fichier est identifié par son **chemin contrôlé**, son **identifiant interne** et son **SHA-256** ;
  l'empreinte est **revérifiée juste avant la suppression**.
- **Refus** si le fichier est utilisé par un processus, s'il sort du dossier autorisé ou si son statut est incertain.
- Protection contre les **doubles exécutions** et les **interruptions**.
- **Journal obligatoire** : date, fichiers, nombre, empreintes, résultat effectif, échecs et suppressions partielles.
- La reconstruction d'une vidéo supprimée **n'est pas garantie au bit près**. Conserver les versions des outils et
  les références des ressources pour la rendre aussi fidèle que possible.

### E. Statut
- Décision d'architecture, **NON implémentée**.
- **Aucune publication YouTube autorisée. Aucun nettoyage exécuté.**
- L'implémentation et les tests demanderont une autorisation distincte.
