# VIRAL AGENT — Proposition audio pour les prochaines versions

**Statut : proposition écrite, 20 novembre 2026.** Aucune musique téléchargée, aucun moteur vocal installé, aucun son
généré. Les vidéos actuelles n'ont pas de piste audio (profil `noaudio`, `audio_tracks=0` dans le validateur).

## 1. Options de voix
| Option | Avantages | Points de vigilance | Signalement YouTube (S2, consulté le 20/11/2026) |
|---|---|---|---|
| Voix off originale de Billel | Authenticité, aucun droit tiers | Temps d'enregistrement, qualité du micro | Non requis pour une voix réelle non modifiée |
| Voix de Billel clonée par IA | Production plus rapide | Garder le consentement écrit et la licence de l'outil | S2 classe le clonage de **sa propre** voix pour une voix off parmi les cas sans signalement |
| Voix synthétique générique | Aucun enregistrement | Licence commerciale de l'outil ; rendu parfois générique, ce qui aggrave le risque « inauthentique » (S1) | À évaluer selon S2. AI Act art. 50 : **À VÉRIFIER** (rôle de fournisseur ou de déployeur) |
| Voix d'une autre personne | Variété | Accord écrit, droit à l'image et à la voix | Si elle est clonée : non couvert par l'exemple de S2 ; **À VÉRIFIER** |

Recommandation : commencer par la voix originale de Billel, ou par des vidéos sans voix avec des textes à l'écran
(déjà le cas aujourd'hui), puis tester une seule autre option à la fois.

## 2. Musique
- Seulement une musique sous licence qui permet **la publication et la monétisation** sur YouTube, avec une copie de la
  licence et une empreinte du fichier conservées.
- Pistes à étudier : bibliothèque audio de YouTube, musique commandée à un compositeur avec cession écrite, musique
  composée en interne. Les conditions précises de chacune : **À VÉRIFIER — source non consultée.**
- Musique générée par IA au premier plan : S2 en exige le signalement.
- À exclure : morceaux commerciaux, extraits de bandes-annonces (GTA 6), musiques accélérées ou transposées. S1 cite les
  chansons modifiées en vitesse ou en hauteur parmi les contenus non monétisables.

## 3. Réglage du volume et de l'équilibre
- Pour les futurs essais, fixer un niveau cible de loudness intégré et un plafond de crête. Les valeurs recommandées
  par YouTube : **À VÉRIFIER — source non consultée.**
- La voix reste au premier plan ; la musique est abaissée pendant la voix (ducking).
- Pas de son brusque à la révélation qui dépasserait le plafond ; vérifier aussi l'écoute sur un téléphone.

## 4. Vérification des droits de chaque élément sonore
Fiche par élément : origine, auteur, licence (copie), usages permis, attribution, empreinte SHA-256, date de
vérification, accord de Billel. Sans fiche complète, l'élément n'est pas utilisé.

## 5. Impact technique à prévoir (non implémenté)
Le validateur actuel exige `audio_tracks=0`. Ajouter du son demandera un nouveau profil, de nouvelles preuves (piste
audio unique, durée de 18 s, codec) et de nouveaux tests, avec une nouvelle autorisation de Billel.
