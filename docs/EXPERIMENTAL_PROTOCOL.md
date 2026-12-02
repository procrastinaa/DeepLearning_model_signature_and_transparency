# Protocole expérimental — Partie 11.1

Environnement et installation : [README](../README.md). Commandes depuis la racine du dépôt ; paramètres et révisions de référence.

## 1. Inventaire et couverture des manifestes OMS

|              Dépôt Hugging Face             |               Révision Git                 |Périmètre principal| Signature archivée |
|---------------------------------------------|--------------------------------------------|-------------------|--------------------|
|    `ibm-granite/granite-guardian-4.1-8b`    | `ab01ccca5dcfb80246369a086a4a87a29198f5af` |   Dépôt complet   |     `model.sig`    |
| `ibm-granite/granite-switch-4.1-3b-preview` | `daf8e650d23e5f3574ec2cb1cc6e346a2f90d116` |   Dépôt complet   |     `model_2.sig`  |
|      `ibm-granite/granitelib-rag-r1.0`      | `167c451abc01c140c1059ed88d4bb39db9533ae9` | `answerability/granite-4.1-8b/lora/` | `model_3.sig` |

RAG : inventaire complémentaire de la racine, distinct du périmètre LoRA.

```bash
python Partie-11_1/repository_analysis/scripts/automatic_comparison.py --mode coverage
python Partie-11_1/repository_analysis/scripts/automatic_comparison.py --mode hashes
python Partie-11_1/repository_analysis/scripts/collect_inventory.py
```

Comparaison des chemins présents aux ressources du payload DSSE ; exclusions traitées par égalité exacte des chemins. Couverture brute et hors exclusions calculées séparément.

Contrôles SHA-256 : `tokenizer.json` (Guardian), `config.json` et `tokenizer.json` (Switch). Comparaison binaire des bundles archivés et distants. Pas de validation des certificats ni des preuves Rekor.

`collect_inventory.py` peut remplacer `signature_provenance.json`.

## 2. Préparation du modèle de classification

Dépôt : `amarshiv86/sentiment-analysis-imdb-model`

Révision : `6cd47511d2eca4d1466c3d192d1112d951ea890d`

Quatre fichiers sont téléchargés : `config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json`, tous sous `model/`.

Zone de reproduction (à conserver pour les sections 2 à 6) :

```bash
work_dir=$(mktemp -d)
python Partie-11_1/experimentation_tokenizer/scripts/download_model.py \
    --output-dir "$work_dir/original"
cp Partie-11_1/experimentation_tokenizer/original/model/model.sig \
    "$work_dir/original/model/model.sig"
```

Signature OMS historique : clé locale P-256, manifeste SHA-256, sans certification d'identité ni Rekor. Réutilisation du bundle et de la clé publique archivés.

Vérifier les fichiers téléchargés avant toute inférence :

```bash
model_signing verify key "$work_dir/original/model" \
    --public_key Partie-11_1/experimentation_tokenizer/keys/public.pem \
    --signature "$work_dir/original/model/model.sig"
```

Résultat attendu : vérification réussie. Interrompre la reproduction en cas d'échec.

## 3. Référence comportementale et altération contrôlée

```bash
python Partie-11_1/experimentation_tokenizer/scripts/baseline.py \
    --model-dir "$work_dir/original/model" \
    --output "$work_dir/baseline_results.json"

python Partie-11_1/experimentation_tokenizer/scripts/alter_tokenizer.py \
    --original-dir "$work_dir/original/model" \
    --output-dir "$work_dir/altered/model"

python Partie-11_1/experimentation_tokenizer/scripts/compare_hashes.py \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output "$work_dir/hash_comparison.json"
```

Permutation `good` (2204) / `bad` (2919). Attendu : seule l'empreinte de `tokenizer.json` diverge, aucun fichier ajouté ou supprimé.

```bash
model_signing verify key "$work_dir/altered/model" \
    --public_key Partie-11_1/experimentation_tokenizer/keys/public.pem \
    --signature "$work_dir/altered/model/model.sig"
```

Résultat attendu : rejet OMS pour divergence de `tokenizer.json`. La suite utilise volontairement cet artefact non conforme dans le cadre expérimental.

## 4. Comparaison du comportement et des formats de poids

Jeu de test (`baseline.py`) : 6 phrases équilibrées, 2 ciblées et 4 témoins. Inférence locale, `eval`, sans gradients, softmax, code distant désactivé.

```bash
python Partie-11_1/experimentation_tokenizer/scripts/compare_predictions.py \
    --model-dir "$work_dir/original/model" \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output "$work_dir/prediction_comparison.json"

python Partie-11_1/experimentation_tokenizer/scripts/convert_weights.py \
    --original-dir "$work_dir/original/model" \
    --output-dir "$work_dir/pytorch/model"

python Partie-11_1/experimentation_tokenizer/scripts/compare_predictions_pytorch.py \
    --model-dir "$work_dir/pytorch/model" \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output "$work_dir/prediction_comparison_pytorch.json"
```

Conversion locale du `state_dict` par `torch.save` ; aucun `.bin` tiers. Même instance du modèle pour les deux tokenizers dans chaque format. Attendu : mêmes classes entre formats, exactitude 6/6 puis 4/6 ; écart maximal de probabilité de l'ordre de 10⁻⁸.

## 5. Fine-tuning

Même initialisation des poids ; instances indépendantes du modèle et de l'optimiseur. A : tokenizer original ; B : tokenizer altéré.

| Paramètre                                                | Valeur                                                |
|----------------------------------------------------------|-------------------------------------------------------|
| Graine PyTorch (réinitialisée avant chaque entraînement) | 42                                                    |
| Époques                                                  | 2                                                     |
| Taille des lots                                          | 4                                                     |
| Taux d'apprentissage                                     | 2e-5                                                  |
| Optimiseur                                               | AdamW                                                 |
| Longueur maximale                                        | 128                                                   |
| Jeu d'entraînement                                       | 24 phrases synthétiques, 12 positives et 12 négatives |
| Ordre des exemples                                       | Fixe, sans mélange                                    |
| Jeu de test                                              | 6 phrases distinctes du jeu d'entraînement            |
| Environnement de calcul de référence | CPU |

Jeu d'entraînement dans `fine_tuning.py` et le JSON de résultats. Perte par époque : moyenne des pertes des lots.

```bash
python Partie-11_1/experimentation_tokenizer/scripts/fine_tuning.py \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output-root "$work_dir/training"

python Partie-11_1/experimentation_tokenizer/scripts/evaluate_fine_tuning.py \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --fine-tuned-original "$work_dir/training/fine_tuned_original" \
    --fine-tuned-altered "$work_dir/training/fine_tuned_altered" \
    --output "$work_dir/fine_tuning_evaluation.json"
```


| Configuration | Poids        | Tokenizer                  |
|---------------|--------------|----------------------------|
| E1            | Préentraînés | Original                   |
| E2            | Préentraînés | Altéré                     |
| E3            | Affinage A   | Original sauvegardé avec A |
| E4            | Affinage A   | Altéré                     |
| E5            | Affinage B   | Altéré sauvegardé avec B   |
| E6            | Affinage B   | Original restauré          |

Exactitudes de référence E1–E6 : 6/6, 4/6, 6/6, 4/6, 5/6, 5/6. E3/E6 isolent les effets de l'affinage avec un tokenizer altéré, sans démontrer d'irréversibilité.

## 6. Contrôles de reproductibilité

Comparer les fichiers produits aux fichiers de référence dans `Partie-11_1/experimentation_tokenizer/results/`. Par exemple :

```bash
diff Partie-11_1/experimentation_tokenizer/results/hash_comparison.json "$work_dir/hash_comparison.json"
diff Partie-11_1/experimentation_tokenizer/results/prediction_comparison.json "$work_dir/prediction_comparison.json"
```

Comparaison exacte des identifiants, classes, effectifs et empreintes ; tolérance absolue 10⁻⁶ pour les probabilités d'inférence. Exclure les champs de chemin `model_path` et `tokenizer_path` des comparaisons numériques.

Validations après refactorisation : voir l'état de validation du [README](../README.md). Procédure complète non retestée de bout en bout (téléchargement indépendant et réentraînement).
