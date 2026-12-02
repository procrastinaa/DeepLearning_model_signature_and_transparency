# Signature et transparence des modèles d’apprentissage automatique

Projet de cryptographie appliquée — Sujet 11 — Prostina Beto YANFU, TD403.

Étude de l’intégrité et de l’authenticité des modèles distribués sur Hugging Face : couverture OMS, transparence Rekor, mesure d’adoption et conception d’un protocole de vérification. Ce dépôt accompagne le rapport scientifique et l’annexe statistique.

## Organisation

| Chemin | Contenu |
|---|---|
| [`Partie-11_1/repository_analysis/`](Partie-11_1/repository_analysis/) | Inventaires, manifestes OMS, comparaison des empreintes |
| [`Partie-11_1/experimentation_tokenizer/`](Partie-11_1/experimentation_tokenizer/) | Altération, inférence, conversion des poids, affinage |
| [`Partie-11_1/statistics/`](Partie-11_1/statistics/) | Traitements statistiques du 11.1, CSV et graphiques |
| [`Partie-11_2/`](Partie-11_2/) | Vérification de Merkle et ECDSA, preuves et traces Rekor |
| [`Partie-11_3/`](Partie-11_3/) | Échantillonnage, collecte, données individuelles et agrégats |
| [`docs/EXPERIMENTAL_PROTOCOL.md`](docs/EXPERIMENTAL_PROTOCOL.md) | Commandes et paramètres expérimentaux du 11.1 |

Le 11.4 est documenté dans le rapport scientifique et dans la section correspondante ci-dessous ; aucune implémentation n’est fournie.

## Environnement

Référence : macOS, Python 3.14.7. Dépendances figées dans `requirements.txt` ; compatibilité multiplateforme non testée. Toutes les commandes partent de la racine du dépôt.

```bash
python3.14 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

Les poids, modèles affinés et clés privées ne sont pas versionnés. La clé publique et la signature OMS expérimentale sont archivées. Les commandes de reproduction utilisent des sorties distinctes lorsque les scripts le permettent ; les traitements statistiques peuvent écraser les agrégats versionnés.

## 11.1 — Couverture OMS et altération du tokenizer

### Inventaire et comparaison

```bash
python Partie-11_1/repository_analysis/scripts/read_signature.py Partie-11_1/repository_analysis/manifests/model.sig
python Partie-11_1/repository_analysis/scripts/automatic_comparison.py --mode all
python Partie-11_1/repository_analysis/scripts/collect_inventory.py
```

Les révisions Git, périmètres et paramètres de l'expérience sont consignés dans le [protocole expérimental](docs/EXPERIMENTAL_PROTOCOL.md), qui fournit aussi la procédure complète de téléchargement, vérification OMS, altération, inférence, conversion et affinage. `collect_inventory.py` préserve `inventory_raw.json` mais peut remplacer `signature_provenance.json`.

### Agrégation hors ligne

```bash
for task in inventory manifest integrity behavioral format fine_tuning; do
    python "Partie-11_1/statistics/generate_${task}_statistics.py"
done
```

Entrées : `repository_analysis/results/`, `experimentation_tokenizer/results/`, manifestes et observations CSV sous `statistics/`, relativement à `Partie-11_1/`. Sorties : sous-dossiers de `Partie-11_1/statistics/`.

**Résultats de référence :** 55 fichiers inventoriés (49 dans les périmètres principaux) ; deux divergences sur trois empreintes distantes contrôlées ; rejet OMS du tokenizer altéré ; exactitude de 6/6 à 4/6 dans les deux formats ; après affinage B, restauration du tokenizer sans retour à l'exactitude de référence (5/6 contre 6/6). Analyse déclarative des manifestes IBM, sans validation complète de leur authenticité. Portée comportementale limitée à un modèle, six phrases de test et un entraînement par condition.

## 11.2 — Vérification manuelle de Rekor

Merkle SHA-256 (`hashlib`), ECDSA P-256/SHA-256 (`cryptography`), sans client officiel. Entrées : `model_3.sig` (RAG LoRA), `model_2.sig` (Switch), preuve de cohérence archivée et clé Rekor v1 épinglée ([source de l’ancre](https://github.com/sigstore/root-signing/blob/main/targets/trusted_root.json)).

```bash
output_dir=$(mktemp -d)
python Partie-11_2/scripts/verify_rekor.py \
    --manifests Partie-11_1/repository_analysis/manifests \
    --proof Partie-11_2/results/consistency_proof.json \
    --output-dir "$output_dir"
```

Omettre `--proof` pour interroger l’API Rekor. Références historiques dans `Partie-11_2/results/` :

| Fichier | Contenu |
|---|---|
| `inclusion_results.json` | Feuilles, chemins, traces, racines et signatures des checkpoints |
| `consistency_proof.json` | Réponse API archivée |
| `consistency_results.json` | Reconstruction des deux racines et verdict de cohérence |

**Résultats attendus :** deux inclusions et deux signatures de checkpoints valides (22 et 19 empreintes) ; cohérence entre les tailles 1 315 822 017 et 1 315 828 707 (26 empreintes, 6 690 feuilles ajoutées).

Référence algorithmique : [RFC 9162, §2.1.3.2 et §2.1.4.2](https://www.rfc-editor.org/rfc/rfc9162.html). La cohérence est vérifiée contre les racines authentifiées, pas contre le `rootHash` supplémentaire de l’API. Hors périmètre : validation TUF de l’ancre, signature DSSE, liaison entrée/manifeste, certificat producteur, fraîcheur et split-view. Un échec interrompt le script ; des sorties intermédiaires peuvent subsister.

## 11.3 — Adoption des signatures

### Agrégation des données archivées

```bash
python Partie-11_3/scripts/generate_statistics.py
```

Entrées : `Partie-11_3/results/sample.json` et `signature_scan.jsonl`. Le script contrôle l'intégrité de l'échantillon et la cohérence des résultats, puis régénère `Partie-11_3/statistics/` (synthèse JSON, catégories, mécanismes, résultats par dépôt, erreurs, graphique).

### Nouvelle collecte

Base : `cfahlgren1/hub-stats`, `models.parquet`, 3 279 341 identifiants distincts non nuls. Tirage uniforme sans remise, graine 42, collecte historique du 29 novembre 2026. Git protocole v2, filtre serveur `tree:0`.

```bash
scan_dir=$(mktemp -d)
python Partie-11_3/scripts/prepare_sample.py --size 1500 --seed 42 \
    --revision 5a7424d849a75c0611274516c161a009aba505b8 \
    --output "$scan_dir/sample.json"
python Partie-11_3/scripts/scan_signatures.py \
    --sample "$scan_dir/sample.json" --output "$scan_dir/signature_scan.jsonl" --limit 5
python Partie-11_3/scripts/scan_signatures.py \
    --sample "$scan_dir/sample.json" --output "$scan_dir/signature_scan.jsonl"
```

La collecte historique suit ce même schéma pilote/reprise. Le nouvel horodatage modifie l’empreinte du JSON ; les observations peuvent évoluer avec les révisions et droits d’accès. Les agrégats historiques utilisent exclusivement les données archivées.

**Résultats de référence :** 1 500 dépôts ; 0 candidat OMS ; 1 268 dépôts avec en-tête OpenPGP, 202 sans signature détectée, 30 indéterminés ; 38 352 commits avec signature détectée sur 39 534. Détection structurelle, sans validation cryptographique ni attribution du signataire. Inventaire par suffixes OMS, historique accessible depuis la branche par défaut ; non-réponse potentiellement non aléatoire. Comparaison avec Jiang et al. (ICSE 2023) non directement équivalente.

## 11.4 — Protocole proposé

Modèle d’attaquant : distributeur malveillant, substitution, mélange, rollback, blocage et compromission d’une clé ; client, ancres, horloge et état local fiables, seuils non compromis.

| Métadonnée | Engagement | Autorisation |
|---|---|---|
| `root.json` | Domaine, version, expiration, clés, seuils, identités OMS et ancres | 2/3 racine |
| `release.json` | Domaine, modèle, version monotone, expiration, révision, SHA-256 du bundle, dépendances épinglées, version racine | 2/3 publication |
| `timestamp.json` | Domaine, modèle, version monotone, version et empreinte de la publication, expiration, version racine | Clé de fraîcheur distincte |

Sérialisation JCS avec séparation des domaines de signature. Rotation racine séquentielle sous les deux seuils (ancien et nouveau) ; réémission des publications maintenues avec version supérieure après changement de politique. Vérification fail-closed : autorisation et fraîcheur des métadonnées, révision exacte en quarantaine, OMS et identité autorisée, liaison Rekor/inclusion/checkpoint/cohérence dans le même arbre, couverture exhaustive des ressources utilisées et dépendances épinglées (révision et empreinte du bundle). Refus des chemins ambigus, doublons et liens symboliques. Nouveau contrôle des expirations, persistance atomique de l'état monotone, chargement de la copie protégée sans téléchargement implicite. Changements de clé ou d'arbre Rekor soumis à la politique racine.

Limites : rejeu possible au premier contact avant expiration ; révocation après réception de la politique ; compromission de la clé de fraîcheur bornée par l'expiration indépendante de la publication, mais fast-forward et blocage possibles ; récupération non spécifiée. Pas de garantie de disponibilité, de sûreté comportementale, de provenance complète, de cohérence globale entre publications ou d'absence de split-view. Pas de validation formelle ni d'implémentation.

Comparaison : [TUF](https://theupdateframework.github.io/specification/v1.0.37/), [PEP 458](https://peps.python.org/pep-0458/), [PEP 480](https://peps.python.org/pep-0480/), [PEP 740](https://peps.python.org/pep-0740/), [in-toto](https://in-toto.io/docs/getting-started/), [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785). Voir le rapport pour les diagrammes de séquence et l'analyse comparative.

## État de validation

- 11.1 : inventaire, provenance, altération, empreintes, inférences et évaluation des modèles affinés existants reproduits après refactorisation. Téléchargement dans un environnement indépendant et réentraînement complet non retestés.
- 11.2 : vérifications historiques réussies ; mode hors ligne à retester dans l'arborescence finale.
- 11.3 : agrégation des données historiques reproductible hors ligne.
