# test_25 et les trois versions de encode-block-puzzle.py (A5)

Examen en lecture seule, 20/11/2026. Aucune version copiée dans la copie isolée, aucune exécutée, aucun rendu.
Sources : C:\dev\viral-agent\studio (original, lecture seule), et extraits de VIRAL-AGENT-INTEGRAL.zip vérifiés contre
INVENTAIRE-SHA256.json (copie de travail dans le scratchpad de la session, hors projet).

## Les trois versions
| SHA-256 | Octets | Emplacements connus | Nature |
|---|---|---|---|
| c971040b6d9ea708bb0c40647556b39eb67facb7ec9c7997fe8a9b43f9869f11 | 4 636 | C:\dev\viral-agent\studio (original) ; provenance de la vidéo v02 | **Encodeur réel autonome, sans aucun verrou** : il encode directement 540 images 1080 × 1920 à 30 i/s (4,5 Mbit/s) vers output\…-v02.mp4, sans autorisation, sans STOP et sans contrôle RAM. |
| 260ee149ec032616b7b9f8e0bdd3ee52e37f232226371619e973f5adfd21ecd1 | 3 854 | Temp « échecs », « H264 », « repos » (archivés) | **Entrée supervisée** : modes de contrôle à zéro image (`h264-check`, `h264-stubborn-child`, témoins) et `h264-render-once`, qui passe par `require_render_authorization()` (toujours refusé dans cette étude). Dossier imposé sous `essais`. |
| fa8c5dc5135df7e96aea559f2d3d146f9e34fd8b992171fd496c3fba4bc4969e | 4 762 | Temp « verrous » (archivé, dossier Temp illisible) | La version 260ee149 **plus** un mode `h264-validate-output` : validation seule (verrouillage des poses et du manifeste, `quiz.validate_mp4`, reçu `decoded.json`) ; sortie 71 en cas de refus. Aucun écrivain ni encodeur créé dans ce mode. |

Différence utile : `h264-check` (versions 260ee149 et fa8c5dc5) appelle `inspect_pipeline` avec négociation. Il instancie
donc un écrivain Media Foundation H.264 **en mémoire, sans aucune image**. Ce n'est pas un rendu, mais c'est une
instanciation réelle du composant d'encodage à ne pas lancer sans autorisation.

## Dépendances exactes de test_25
`test_25_production_decoder_worker_rejects_unapproved_inputs` :
1. `worker_tree.FixtureTree(folder, "h264-validate-output")` lance `python -IBS encode-block-puzzle.py <dossier> h264-validate-output`.
2. Ce mode n'existe que dans la version **fa8c5dc5…**.
3. Le script vérifie que le dossier est sous `essais\<racine>\<32 hex>` et qu'il contient `one-shot-trial`.
4. `validation_entry` → `quiz.pin_poses(dossier/../approved-frames, MANIFESTE.json, MANIFEST_SHA)` : ces deux éléments
   sont absents, d'où OSError, puis la sortie 71 attendue.
5. Imports : quiz_guards, mf_decode, h264_native (Media Foundation, GDI+).

## État
**test_25 : NON EXÉCUTÉ — encodeur H.264 réel absent.** Il est exclu par le lanceur
`run_verrous_sans_test25.py`, sans modification de `test_quiz_guards.py`.
Lors d'un passage antérieur, le 20/11/2026 vers 11:58, sans exclusion, il a échoué avec le code 2 (script introuvable)
au lieu de 71.

Aucun test simulé de remplacement n'a été créé : il ne pourrait prouver que la logique de `worker_tree`, pas le
comportement du vrai script. La validation réelle reste obligatoire avant toute intégration destinée à produire des
vidéos (incident VA-006).
