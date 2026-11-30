"""Vérification manuelle de Rekor v1 : inclusion, checkpoints et cohérence

Les calculs Merkle sont implémentés ici (RFC 9162, §2.1.3.2 et
§2.1.4.2, construction RFC 6962). Toutefois la primitive ECDSA est déléguée
à cryptography. Aucun client Sigstore/Rekor de vérification n'est utilisé
"""

import argparse
import base64
import hashlib
import json
import ssl
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import certifi
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = ROOT / "Partie-11_1" / "repository_analysis" / "manifests"
RESULTS = ROOT / "Partie-11_2" / "results"
REKOR_URL = 'https://rekor.sigstore.dev'
# Clé Rekor v1, publiée indépendamment des preuves dans le dépôt Sigstore :
# https://github.com/sigstore/root-signing/blob/main/targets/trusted_root.json
# Ancre de confiance épinglée pour cette expérience, sans validation TUF.
KEY_B64 = ('MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE2G2Y+2tabdTV5BcGiBIx0a9fAFwrk'
           'BbmLSGtks4L3qX6yYY0zufBnhC8Ur/iy55GhWP/9A/bY2LhC30M9+RYtw==')
LOG_ID_B64 = 'wNI9atQGlz+VWfO6LRygH4QUfY/8W4RFwiT5i5WRgB0='


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decode64(value):
    return base64.b64decode(value, validate=True)


def sha256(data):
    return hashlib.sha256(data).digest()


def leaf_hash(body):
    #Distingue le domaine des feuilles de celui des nœuds internes
    return sha256(b'\x00' + body)


def node_hash(left, right):
    require(len(left) == len(right) == 32, 'Nœud SHA-256 de taille incorrecte')
    return sha256(b'\x01' + left + right)


def inclusion_root(leaf, index, size, path):
    #Reconstruction la racine à partir de la feuille et du chemin d'audit
    require(0 <= index < size, 'Indice de feuille hors de l’arbre')
    require(len(leaf) == 32, 'Empreinte de feuille invalide')
    fn, sn = index, size - 1
    root, trace = leaf, []
    for step, sibling in enumerate(path, 1):
        require(sn != 0, 'Chemin d’inclusion trop long')
        before = root
        old_fn, old_sn = fn, sn
        if fn & 1 or fn == sn:
            side = 'left'
            root = node_hash(sibling, root)
            # Arbre non parfait : remonter les niveaux sans frère.
            while fn != 0 and not (fn & 1):
                fn >>= 1
                sn >>= 1
        else:
            side = 'right'
            root = node_hash(root, sibling)
        fn >>= 1
        sn >>= 1
        trace.append({'step': step, 'fn': old_fn, 'sn': old_sn,
                      'sibling_side': side, 'sibling': sibling.hex(),
                      'before': before.hex(), 'after': root.hex()})
    require(sn == 0, 'Chemin d’inclusion incomplet')
    return root, trace


def consistency_roots(first, second, first_root, path):
    #Reconstrucition des deux racines selon l'algorithme de la RFC 9162
    require(0 < first < second, 'Les tailles doivent satisfaire 0 < m < n')
    require(path and all(len(h) == 32 for h in path), 'Preuve de cohérence invalide')
    fn, sn = first - 1, second - 1
    while fn & 1:
        fn >>= 1
        sn >>= 1

    if first & (first - 1) == 0:
        fr = sr = first_root
        rest = path
        start = 'ancienne racine signée'
    else:
        fr = sr = path[0]
        rest = path[1:]
        start = 'premier élément de la preuve'
    trace = [{'step': 0, 'fn': fn, 'sn': sn, 'operation': start,
              'first_root': fr.hex(), 'second_root': sr.hex()}]
    for step, sibling in enumerate(rest, 1):
        require(sn != 0, 'Preuve de cohérence trop longue')
        old_fn, old_sn = fn, sn
        if fn & 1 or fn == sn:
            fr = node_hash(sibling, fr)
            sr = node_hash(sibling, sr)
            operation = 'left_both'
            while fn != 0 and not (fn & 1):
                fn >>= 1
                sn >>= 1
        else:
            sr = node_hash(sr, sibling)
            operation = 'right_second'
        fn >>= 1
        sn >>= 1
        trace.append({'step': step, 'fn': old_fn, 'sn': old_sn,
                      'operation': operation, 'sibling': sibling.hex(),
                      'first_root': fr.hex(), 'second_root': sr.hex()})
    require(sn == 0, 'Preuve de cohérence incomplète')
    return fr, sr, trace


def verify_checkpoint(envelope, size, expected_root, key_der):
    #Vérifie une note signée Rekor v1, y compris son LF terminal
    note, separator, signatures = envelope.partition('\n\n')
    
    require(bool(separator), 'Séparateur de note signée absent')
    message = (note + '\n').encode('utf-8')
    lines = note.split('\n')
    
    require(len(lines) >= 3, 'Checkpoint incomplet')
    origin, size_text, root_text = lines[:3]
    require(origin.startswith('rekor.sigstore.dev - '), 'Origine inattendue')
    tree_id = origin.rsplit(' - ', 1)[1]
    require(tree_id.isdecimal(), 'Identifiant d’arbre invalide')
    require(int(size_text) == size, 'Taille non liée au checkpoint')
    require(decode64(root_text) == expected_root, 'Racine non liée au checkpoint')
    key = serialization.load_der_public_key(key_der)
    require(isinstance(key, ec.EllipticCurvePublicKey)
            and isinstance(key.curve, ec.SECP256R1), 'Clé P-256 attendue')
    hint = sha256(key_der)[:4]
    for line in signatures.splitlines():
        fields = line.split(' ')
        require(len(fields) == 3 and fields[0] == '—', 'Ligne de signature invalide')
        if fields[1] != 'rekor.sigstore.dev':
            continue
        raw = decode64(fields[2])
        if raw[:4] != hint or len(raw) <= 4:
            continue
        try:
            key.verify(raw[4:], message, ec.ECDSA(hashes.SHA256()))
        except InvalidSignature:
            continue
        return {'origin': origin, 'tree_id': tree_id, 'tree_size': size,
                'root_hex': expected_root.hex(), 'key_hint_hex': hint.hex(),
                'signed_message_sha256': sha256(message).hex(),
                'signature_valid': True}
    raise ValueError('Aucune signature de checkpoint Rekor valide')


def check_bundle(bundle_path, name):
    #Utilise les octets canoniques inclus dans le bundle OMS
    bundle_bytes = bundle_path.read_bytes()
    bundle = json.loads(bundle_bytes)
    entries = bundle['verificationMaterial']['tlogEntries']
    require(len(entries) == 1, 'Ce protocole attend une seule entrée Rekor par bundle')
    entry = entries[0]
    key_der = decode64(KEY_B64)
    require(sha256(key_der) == decode64(LOG_ID_B64), 'Ancre de confiance incohérente')
    require(decode64(entry['logId']['keyId']) == sha256(key_der), 'Identifiant de journal inattendu')
    body = decode64(entry['canonicalizedBody'])
    proof = entry['inclusionProof']
    index, size = int(proof['logIndex']), int(proof['treeSize'])
    expected = decode64(proof['rootHash'])
    require(len(expected) == 32, 'Racine annoncée invalide')
    path = [decode64(h) for h in proof['hashes']]
    leaf = leaf_hash(body)
    root, trace = inclusion_root(leaf, index, size, path)
    require(root == expected, f'{name} : inclusion invalide')
    checkpoint = verify_checkpoint(proof['checkpoint']['envelope'], size, expected, key_der)
    return {'name': name, 'bundle_sha256': sha256(bundle_bytes).hex(),
            'global_log_index': int(entry['logIndex']), 'leaf_index': index,
            'tree_size': size, 'body_bytes': len(body), 'leaf_hash': leaf.hex(),
            'path_length': len(path), 'computed_root': root.hex(),
            'announced_root': expected.hex(), 'inclusion_valid': True,
            'checkpoint': checkpoint, 'inclusion_trace': trace}


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def fetch_proof(first, second, tree_id):
    params = urlencode({'firstSize': first, 'lastSize': second, 'treeID': tree_id})
    url = f'{REKOR_URL}/api/v1/log/proof?{params}'
    context = ssl.create_default_context(cafile=certifi.where())
    with urlopen(url, context=context, timeout=60) as response:
        return url, json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifests', type=Path, default=MANIFESTS)
    parser.add_argument('--output-dir', type=Path, default=RESULTS)
    parser.add_argument('--proof', type=Path, help='Réutiliser la réponse JSON archivée')
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    records = [check_bundle(args.manifests / 'model_3.sig', 'RAG LoRA'),
               check_bundle(args.manifests / 'model_2.sig', 'Switch')]
    records.sort(key=lambda row: row['tree_size'])
    old, new = records
    for row in records:
        print(f"\n{row['name']} | arbre {row['checkpoint']['tree_id']} | taille {row['tree_size']}")
        print(f"Indice global : {row['global_log_index']} ; indice local : {row['leaf_index']}")
        print(f"Feuille : {row['leaf_hash']} ; chemin : {row['path_length']} nœuds")
        print(f"Racine calculée : {row['computed_root']}")
        print('Inclusion : OK ; signature du checkpoint : OK', flush=True)
    require(old['checkpoint']['origin'] == new['checkpoint']['origin'], 'Checkpoints d’arbres différents')
    require(old['tree_size'] < new['tree_size'], 'Tailles des arbres non croissantes')
    save_json(args.output_dir / 'inclusion_results.json', records)
    first, second = old['tree_size'], new['tree_size']
    tree_id = old['checkpoint']['tree_id']
    if args.proof:
        response = json.loads(args.proof.read_text(encoding='utf-8'))
        source = 'preuve locale archivée'
    else:
        source, response = fetch_proof(first, second, tree_id)
    save_json(args.output_dir / 'consistency_proof.json', response)
    path = [bytes.fromhex(h) for h in response['hashes']]
    old_root, new_root = bytes.fromhex(old['announced_root']), bytes.fromhex(new['announced_root'])
    fr, sr, trace = consistency_roots(first, second, old_root, path)
    result = {'source': source, 'tree_id': tree_id, 'first_size': first,
              'second_size': second, 'added_leaves': second - first,
              'path_length': len(path), 'expected_first_root': old_root.hex(),
              'computed_first_root': fr.hex(), 'expected_second_root': new_root.hex(),
              'computed_second_root': sr.hex(), 'api_root_hash': response.get('rootHash'),
              'consistency_valid': fr == old_root and sr == new_root,
              'consistency_trace': trace}
    save_json(args.output_dir / 'consistency_results.json', result)
    require(result['consistency_valid'], 'Les deux racines historiques ne correspondent pas')
    print(f'\nCohérence {first} -> {second} : OK ({len(path)} nœuds)')
    print(f'Feuilles ajoutées : {second - first}')
    print(f'Résultats : {args.output_dir}')


if __name__ == '__main__':
    main()
