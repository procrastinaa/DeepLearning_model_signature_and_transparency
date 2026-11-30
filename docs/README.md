# Signature et transparence des modèles d’apprentissage

## Partie 11.1 — Périmètre de signature et intégrité du tokenizer

Ce volet du projet de cryptographie appliquée étudie la couverture des manifestes OpenSSF Model Signing (OMS) sur trois dépôts publics Hugging Face, puis mesure les effets d'une modification isolée du tokenizer d'un modèle de classification de sentiments. Il examine également ces effets avec deux formats de poids et après affinage (fine-tuning).

Les autres volets du projet (journal Rekor, adoption des signatures et proposition de protocole) ne sont pas documentés ici.

## Installation

Environnement de référence : macOS, Python 3.14.7. Les versions installées sont consignées dans `requirements.txt`. La compatibilité avec d'autres plateformes n'a pas été vérifiée.

Depuis la racine du dépôt :

```bash
python3.14 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

Une connexion Internet est nécessaire pour les collectes Hugging Face et le téléchargement du modèle. Les requêtes portent sur des dépôts publics ; aucun jeton d'accès n'est requis pour les opérations testées. Un jeton personnel peut être utilisé pour limiter les restrictions de débit, sans le placer dans Git.

## Organisation du dépôt

| Chemin | Contenu |
|---|---|
| `repository_analysis/scripts/` | Lecture des manifestes, inventaire, comparaison des fichiers et empreintes |
| `repository_analysis/manifests/` | Trois signatures OMS IBM archivées |
| `repository_analysis/results/` | Inventaire de référence et contrôle de provenance des signatures |
| `experimentation_tokenizer/scripts/` | Préparation, altération, inférence, conversion et fine-tuning |
| `experimentation_tokenizer/original/model/` | Fichiers du modèle original, dont la signature expérimentale |
| `experimentation_tokenizer/altered/model/` | Fichiers du modèle altéré |
| `experimentation_tokenizer/keys/public.pem` | Clé publique de vérification de la signature expérimentale |
| `experimentation_tokenizer/results/` | Résultats expérimentaux de référence |
| `statistics/` | Scripts de traitement, observations, CSV et graphiques |
| `docs/` | Protocole et description des résultats |

Les poids volumineux, les modèles affinés, la clé privée, les caches et les environnements virtuels ne sont pas versionnés. Un clone ne contient donc pas tous les fichiers nécessaires à l'inférence ; il faut reconstituer les poids et les modèles dérivés. La clé publique suffit pour vérifier la signature expérimentale existante, sans disposer de la clé privée.

## Démarrage rapide : analyse OMS

```bash
python repository_analysis/scripts/read_signature.py repository_analysis/manifests/model.sig
python repository_analysis/scripts/automatic_comparison.py --mode all
python repository_analysis/scripts/collect_inventory.py
```

Le premier script décode le manifeste, le deuxième compare son périmètre et certaines empreintes SHA-256 aux fichiers disponibles aux révisions épinglées, le troisième reproduit l'inventaire et compare les signatures archivées aux signatures distantes. Les observations de non-conformité font partie des résultats expérimentaux attendus. Ces scripts ne valident pas à eux seuls l'authenticité cryptographique des signatures IBM.

`collect_inventory.py` conserve `inventory_raw.json` et écrit un inventaire reproduit ainsi qu'un contrôle de provenance. Ce dernier peut remplacer le JSON de provenance déjà présent : exécuter le script dans une copie de travail si l'on souhaite préserver l'intégralité des résultats archivés.

## Reproduction des expérimentations

Voir [le protocole expérimental](docs/EXPERIMENTAL_PROTOCOL.md) pour les commandes complètes, y compris la récupération des poids dans un dossier indépendant, la vérification OMS, l'évaluation des tokenizers, la conversion des poids et les deux entraînements.

Voir [la description des résultats](docs/RESULTS.md) pour les fichiers de référence, les indicateurs et les contrôles de reproductibilité.

## Limites et précautions

Le modèle expérimental est évalué sur un petit jeu de phrases conçu pour mettre en évidence le mécanisme d'altération ; les performances mesurées ne sont pas représentatives de l'ensemble des tâches de classification. Les trois dépôts IBM ne constituent pas un échantillon représentatif de l'ensemble du Hub. Une signature valide ne démontre ni la fiabilité du comportement du modèle, ni la provenance des données d'entraînement. Le chargement du modèle altéré est réalisé volontairement dans le cadre de cette expérience locale, après constat de la non-conformité attendue.
