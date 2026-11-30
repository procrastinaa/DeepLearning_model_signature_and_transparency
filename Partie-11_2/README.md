# 11.2 — Vérification manuelle de Rekor

## Objectif

Vérifier les preuves d'inclusion et la cohérence de deux états historiques d'un même arbre Rekor v1, sans client officiel de vérification. Les calculs de Merkle sont implémentés dans `scripts/verify_rekor.py` avec `hashlib` ; `cryptography` fournit la primitive ECDSA P-256/SHA-256. Le script utilise les signatures OMS archivées en partie 11.1, sans charger ni télécharger les poids des modèles.

## Prérequis et données

Utiliser l'environnement virtuel et les dépendances du `requirements.txt` à la racine du projet (environnement expérimental : Python 3.14.7 sous macOS). Les bibliothèques externes utilisées par ce script sont `cryptography` et `certifi`.

Entrées : `Partie-11_1/repository_analysis/manifests/model_3.sig` (RAG LoRA) et `model_2.sig` (Switch). La clé publique Rekor v1 est épinglée dans le script ; sa source est le [référentiel Sigstore](https://github.com/sigstore/root-signing/blob/main/targets/trusted_root.json). La validation TUF de cette clé n'est pas implémentée.

## Exécution

Depuis la racine du projet, avec le venv activé :

```bash
python Partie-11_2/scripts/verify_rekor.py
```

Cette commande récupère la preuve de cohérence auprès de l'API publique Rekor. Elle écrit les trois fichiers ci-dessous dans `Partie-11_2/results/` si les chemins par défaut ont été adaptés à cette arborescence.

Pour reproduire les calculs hors ligne sans écraser les résultats archivés :

```bash
output_dir=$(mktemp -d)
python Partie-11_2/scripts/verify_rekor.py \
    --manifests Partie-11_1/repository_analysis/manifests \
    --proof Partie-11_2/results/consistency_proof.json \
    --output-dir "$output_dir"
```

Le mode hors ligne est prévu par le code ; il n'a pas fait l'objet d'un nouveau test de bout en bout dans l'expérimentation rapportée. Le champ `source` du résultat de cohérence diffère en mode hors ligne.

## Fichiers produits

| Fichier | Contenu |
|---|---|
| `inclusion_results.json` | Empreintes des bundles, indices, feuilles, traces de reconstruction et résultats de validation des checkpoints |
| `consistency_proof.json` | Réponse brute de l'API, avec les 26 empreintes de cohérence |
| `consistency_results.json` | Tailles, racines de référence et reconstruites, traces et résultat de cohérence |

Les chemins d'inclusion de RAG LoRA et Switch comportent respectivement 22 et 19 empreintes. Les deux inclusions et les deux signatures de checkpoints ont été validées. Les états de tailles 1 315 822 017 et 1 315 828 707 ont été reconnus cohérents (6 690 feuilles supplémentaires).

## Périmètre et limites

Le script contrôle les indices locaux, l'identifiant du journal, la correspondance entre la racine reconstruite et le checkpoint signé, ainsi que l'identité de l'arbre pour la cohérence. Une erreur de validation interrompt l'exécution. Des fichiers intermédiaires peuvent néanmoins déjà avoir été écrits en cas d'échec : la présence d'un JSON ne suffit pas à établir la réussite globale.

La preuve de cohérence utilise les racines des deux checkpoints authentifiés, et non le champ `rootHash` supplémentaire de la réponse API. Cette implémentation expérimentale n'est pas un validateur Sigstore complet : elle ne vérifie ni la signature DSSE du manifeste OMS, ni son lien avec le corps de l'entrée, ni le certificat du producteur, ni la fraîcheur ou l'unicité globale de la vue du journal. Les résultats ne constituent donc pas une autorisation de charger les modèles.

## Références techniques

- [RFC 9162, sections 2.1.3.2 et 2.1.4.2](https://www.rfc-editor.org/rfc/rfc9162.html)
- [Spécification Rekor](https://github.com/sigstore/architecture-docs/blob/main/rekor-spec.md)
- [API Rekor v1](https://github.com/sigstore/rekor/blob/main/openapi.yaml)
- [Format de note signée Rekor](https://github.com/sigstore/rekor/blob/main/pkg/util/signed_note.go)
