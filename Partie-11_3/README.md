# 11.3 — Mesure de l'adoption des signatures

## Périmètre

Tirage uniforme sans remise de 1 500 dépôts parmi les 3 279 341 identifiants distincts non nuls de `cfahlgren1/hub-stats`, fichier `models.parquet`, révision `5a7424d849a75c0611274516c161a009aba505b8`, graine 42. Collecte le 29 novembre 2026. Présence structurelle OMS et présence de signatures dans les objets commits accessibles depuis la révision de la branche par défaut, sans validation cryptographique des signatures.

## Organisation

```text
Partie-11_3/
├── README.md
├── scripts/
│   ├── prepare_sample.py
│   ├── scan_signatures.py
│   └── generate_statistics.py
├── results/
│   ├── sample.json
│   └── signature_scan.jsonl
└── statistics/
    ├── summary.json
    ├── category_counts.csv
    ├── mechanism_counts.csv
    ├── repository_summary.csv
    ├── collection_errors.csv
    └── signature_adoption.png
```

## Reproduire les résultats historiques (hors ligne)

Depuis la racine du dépôt, environnement Python activé, avec `matplotlib` installé :

```bash
python Partie-11_3/scripts/generate_statistics.py
```

Ce script vérifie les identifiants, l'absence de doublons, l'empreinte de `sample.json`, les statuts, les catégories et les effectifs de commits signés. Il régénère les agrégats sans contacter Hugging Face. Les résultats historiques ne sont pas modifiés. Les fichiers dérivés peuvent être écrasés par une nouvelle exécution.

## Reproduire le protocole de collecte (en ligne)

Dépendances : Python, `huggingface_hub`, `pyarrow`, Git avec protocole v2 et prise en charge du filtre `tree:0`. Voir `requirements.txt` à la racine. Pour retrouver le tirage, utiliser la révision figée, la même version des bibliothèques et un nouveau chemin de sortie :

```bash
python Partie-11_3/scripts/prepare_sample.py --size 1500 --seed 42 \
  --revision 5a7424d849a75c0611274516c161a009aba505b8 \
  --output Partie-11_3/results/sample_reproduced.json
```

La date de création du JSON change : son empreinte peut donc différer même si la liste tirée est identique. Ne pas écraser l'échantillon historique. La collecte initiale a été exécutée avec :

```bash
python Partie-11_3/scripts/scan_signatures.py --limit 5
python Partie-11_3/scripts/scan_signatures.py
```

Le deuxième appel reprend les lignes déjà archivées. Les paramètres exacts disponibles sont affichés avec `--help`. Une nouvelle collecte n'est pas une reproduction exacte des observations historiques : les révisions de tête et les droits d'accès évoluent. Conserver les données d'origine.

## Résultats et limites

- 1 500 résultats distincts, correspondant exactement au tirage ; 0 candidat OMS selon les suffixes retenus.
- 1 268 dépôts avec au moins un en-tête de signature OpenPGP, 202 sans signature détectée, 30 indéterminés pour Git (tous à accès restreint).
- 39 534 commits examinés, dont 38 352 avec en-tête OpenPGP.
- Ni le format détecté ni le nombre de signatures ne constituent une validation de l'identité du producteur, de la signature, du modèle ou de la couverture OMS.
- Le taux historique (132/63 182, Jiang et al., ICSE 2023, collecte août 2022) ne permet pas de conclure à une progression causale de l'adoption volontaire : les critères précis, les populations et les dates diffèrent.
- La recherche OMS ne couvre pas les noms non caractéristiques ni tous les formats de signature. Les autres branches Git ne sont pas étudiées. La non-réponse n'est pas supposée aléatoire.
