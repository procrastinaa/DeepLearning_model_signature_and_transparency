# Partie 11.4 — Protocole de distribution et de vérification

## Statut

Proposition conceptuelle, sans implémentation ni validation formelle. Le rapport scientifique (`partie4.tex`) contient la spécification détaillée et les trois diagrammes de séquence. Aucun résultat expérimental ni script supplémentaire n'est produit pour cette partie.

## Hypothèses et périmètre

Miroir potentiellement malveillant, rejeu et substitution de fichiers, compromission d'une clé. Client, horloge, stockage et ancres initiales fiables ; seuil de confiance non compromis. La disponibilité, la sûreté comportementale et la provenance complète ne sont pas garanties.

## Métadonnées proposées

| Type | Rôle | Autorisation |
|---|---|---|
| `root.json` | Clés, seuils, identités OMS, ancres Rekor, version et expiration | 2/3 clés racines |
| `release.json` | Modèle, version, révision Git, empreinte du bundle OMS, dépendances et politique | 2/3 clés de publication indépendantes |
| `timestamp.json` | Référence exacte à la release, version monotone, expiration et politique | Clé de fraîcheur distincte |

Ces fichiers sont des structures conceptuelles, non des formats OMS ou TUF compatibles. Le protocole prévoit des objets signés canoniquement (JCS) avec séparation de domaines ; il ne définit pas un format binaire interopérable complet.

## Ordre de vérification

1. Actualiser la racine depuis l'ancre locale, dans l'ordre des versions, avec les seuils ancien et nouveau lors d'une rotation.
2. Vérifier fraîcheur, signatures, versions monotones, absence de changement à version égale et liaison timestamp/release.
3. Télécharger la révision exacte dans une quarantaine ; vérifier le digest du bundle OMS et la signature du producteur autorisé.
4. Vérifier le lien de cette signature avec l'entrée Rekor, l'inclusion et le checkpoint ; vérifier la cohérence avec le checkpoint local si nécessaire, pour le même arbre uniquement.
5. Contrôler tous les fichiers utilisables et les dépendances épinglées ; refuser les chemins ambigus et fichiers exécutables hors couverture.
6. Enregistrer atomiquement les états authentifiés et ne charger que la copie locale protégée. Tout échec interdit le chargement.

## Limites

Les expirations bornent le rejeu mais ne garantissent pas la fraîcheur absolue au premier contact. La révocation nécessite la réception d'une nouvelle politique. Une clé de fraîcheur compromise peut bloquer ou prolonger un état autorisé ; la récupération complète n'est pas spécifiée. La cohérence Rekor ne prévient pas seule les vues divergentes. Les fonctions Snapshot/délégations de TUF et la provenance in-toto ne sont pas intégralement reproduites.

## Références

- [TUF](https://theupdateframework.github.io/specification/v1.0.37/)
- [PEP 458](https://peps.python.org/pep-0458/) et [PEP 480](https://peps.python.org/pep-0480/)
- [PEP 740](https://peps.python.org/pep-0740/)
- [in-toto](https://in-toto.io/docs/getting-started/)
- [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785)
