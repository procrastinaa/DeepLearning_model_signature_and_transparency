# Protocole expérimental — Partie 11.1

Toutes les commandes sont exécutées depuis la racine du dépôt, dans l'environnement Python décrit dans le README. Les révisions et paramètres ci-dessous sont ceux de l'expérience de référence. Les commandes de reproduction privilégient un dossier temporaire afin de ne pas écraser les artefacts historiques

## 1. Inventaire et couverture des manifestes OMS

|              Dépôt Hugging Face             |               Révision Git                 |Périmètre principal| Signature archivée |
|---------------------------------------------|--------------------------------------------|-------------------|--------------------|
|    `ibm-granite/granite-guardian-4.1-8b`    | `ab01ccca5dcfb80246369a086a4a87a29198f5af` |   Dépôt complet   |     `model.sig`    |
| `ibm-granite/granite-switch-4.1-3b-preview` | `daf8e650d23e5f3574ec2cb1cc6e346a2f90d116` |   Dépôt complet   |     `model_2.sig`  |
|      `ibm-granite/granitelib-rag-r1.0`      | `167c451abc01c140c1059ed88d4bb39db9533ae9` | `answerability/granite-4.1-8b/lora/` | `model_3.sig` |

Pour RAG, les fichiers à la racine sont également inventoriés, séparément du périmètre LoRA

```bash
python repository_analysis/scripts/automatic_comparison.py --mode coverage
python repository_analysis/scripts/automatic_comparison.py --mode hashes
python repository_analysis/scripts/collect_inventory.py
```

L'API Hugging Face fournit les chemins présents aux révisions précises. Le payload DSSE des signatures est décodé pour extraire les ressources et les exclusions déclarées. Les chemins sont comparés au périmètre étudié, les exclusions étant traitées séparément. La couverture brute rapporte le nombre de chemins communs au nombre de fichiers présents ; la couverture hors exclusions rapporte les chemins communs non exclus aux fichiers présents non exclus

Trois empreintes sont contrôlées : `tokenizer.json` pour Guardian, `config.json` et `tokenizer.json` pour Switch. Les signatures archivées sont aussi comparées octet par octet aux fichiers distribués aux révisions étudiées. Une divergence d'empreinte ne permet pas, à elle seule, de déterminer sa cause ou de conclure à une attaque. Les tests de cette section ne vérifient ni la chaîne de certificats ni les preuves Rekor

## 2. Préparation du modèle de classification

Dépôt : `amarshiv86/sentiment-analysis-imdb-model`

Révision : `6cd47511d2eca4d1466c3d192d1112d951ea890d`

Quatre fichiers sont téléchargés : `config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json`, tous sous `model/`.

Créer une zone de travail indépendante, dans le même terminal pour l'ensemble des commandes suivantes :

```bash
work_dir=$(mktemp -d)
echo "$work_dir"
python experimentation_tokenizer/scripts/download_model.py \
    --output-dir "$work_dir/original"
cp experimentation_tokenizer/original/model/model.sig \
    "$work_dir/original/model/model.sig"
```

La signature expérimentale existante a été produite avec une clé EC P-256 locale. Elle utilise un manifeste de fichiers SHA-256 et repose ni sur une identité certifiée ni sur une inscription Rekor. La clé privée est exclue du dépôt. La reproduction utilise la signature archivée, sans générer une nouvelle paire de clés ni signer de nouveau le modèle

Vérifier les fichiers téléchargés avant toute inférence :

```bash
model_signing verify key "$work_dir/original/model" \
    --public_key experimentation_tokenizer/keys/public.pem \
    --signature "$work_dir/original/model/model.sig"
```

La vérification du modèle original doit réussir. Si elle échoue, arrêter la reproduction et examiner les écarts

## 3. Référence comportementale et altération contrôlée

```bash
python experimentation_tokenizer/scripts/baseline.py \
    --model-dir "$work_dir/original/model" \
    --output "$work_dir/baseline_results.json"

python experimentation_tokenizer/scripts/alter_tokenizer.py \
    --original-dir "$work_dir/original/model" \
    --output-dir "$work_dir/altered/model"

python experimentation_tokenizer/scripts/compare_hashes.py \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output "$work_dir/hash_comparison.json"
```

L'altération échange les identifiants de `good` (2204) et `bad` (2919) dans le vocabulaire de `tokenizer.json`. Le modèle original est copié, y compris la signature, et aucun poids n'est volontairement modifié. La comparaison SHA-256 doit identifier un seul fichier modifié (`tokenizer.json`), sans ajout ni suppression

```bash
model_signing verify key "$work_dir/altered/model" \
    --public_key experimentation_tokenizer/keys/public.pem \
    --signature "$work_dir/altered/model/model.sig"
```

L'échec de cette vérification avec une divergence d'empreinte de `tokenizer.json` est attendu. Dans un système de production, ce modèle doit être rejeté. Les commandes suivantes poursuivent délibérément l'expérience sur cet artefact local afin de mesurer l'effet de l'altération

## 4. Comparaison du comportement et des formats de poids

Le jeu de test commun, défini dans `baseline.py`, comprend six phrases : trois positives et trois négatives. Deux contiennent les mots ciblés et quatre servent de contrôles non ciblés. Les modèles sont en mode évaluation (`eval`), sans calcul de gradients, et utilisent le même calcul softmax. Le code personnalisé distant est désactivé ; le chargement est local

```bash
python experimentation_tokenizer/scripts/compare_predictions.py \
    --model-dir "$work_dir/original/model" \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output "$work_dir/prediction_comparison.json"

python experimentation_tokenizer/scripts/convert_weights.py \
    --original-dir "$work_dir/original/model" \
    --output-dir "$work_dir/pytorch/model"

python experimentation_tokenizer/scripts/compare_predictions_pytorch.py \
    --model-dir "$work_dir/pytorch/model" \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output "$work_dir/prediction_comparison_pytorch.json"
```

La conversion PyTorch sauvegarde localement la configuration et le `state_dict` avec `torch.save`. Aucun fichier `.bin` tiers n'est chargé. Pour chaque format, les deux tokenizers sont évalués avec une seule et même instance du modèle et le même jeu de test. Il ne s'agit pas d'une démonstration d'identité de tous les tenseurs ou d'une garantie générale de sûreté du format PyTorch

## 5. Fine-tuning

Les deux entraînements partent des mêmes poids préentraînés, avec des instances indépendantes du modèle et de l'optimiseur. Seul le tokenizer utilisé pendant l'entraînement diffère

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

Le jeu complet est défini dans `fine_tuning.py` et enregistré dans le JSON d'entraînement. La loss par époque est la moyenne des losses des lots. La fixation de la graine ne garantit pas une reproductibilité bit à bit sur tous les environnements.

```bash
python experimentation_tokenizer/scripts/fine_tuning.py \
    --original-dir "$work_dir/original/model" \
    --altered-dir "$work_dir/altered/model" \
    --output-root "$work_dir/training"

python experimentation_tokenizer/scripts/evaluate_fine_tuning.py \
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
| E6            | Affinage B.  | Original restauré          |

E6 teste si la restauration du tokenizer suffit à retrouver les performances observées avec l'affinage A. Le protocole ne démontre pas une irréversibilité de l'altération.

## 6. Contrôles de reproductibilité

Comparer les fichiers produits aux fichiers de référence dans `experimentation_tokenizer/results/`. Par exemple :

```bash
diff experimentation_tokenizer/results/hash_comparison.json "$work_dir/hash_comparison.json"
diff experimentation_tokenizer/results/prediction_comparison.json "$work_dir/prediction_comparison.json"
```

Comparer les identifiants de tokens, classes, nombres de prédictions modifiées et accuracy exactement. Pour les probabilités d'inférence, le seuil absolu de comparaison retenu est 1e-6. Les champs `model_path` et `tokenizer_path` dans l'évaluation du fine-tuning peuvent différer lorsque les modèles sont reproduits hors du dépôt ; ils décrivent leur emplacement et doivent être distingués des résultats numériques. Les empreintes des fichiers originaux et altérés doivent être comparées sans tolérance.

Les tests effectués après refactorisation ont déjà reproduit l'inventaire, la provenance des signatures, l'altération, les empreintes, la baseline, les comparaisons des deux formats et l'évaluation des modèles affinés existants. Le téléchargement dans une installation indépendante et le réentraînement complet avec les scripts refactorisés restent à tester. Les commandes de reproduction intégrale ci-dessus n'ont donc pas encore été validées de bout en bout.
