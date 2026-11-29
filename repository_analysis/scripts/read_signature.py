import argparse
import base64
import json
from pathlib import Path

def read_manifest(signature_path: Path) -> dict:

    with signature_path.open("r", encoding="utf-8") as file:
        signature = json.load(file)

    payload = signature["dsseEnvelope"]["payload"]
    decoded_payload = base64.b64decode(payload)

    return json.loads(decoded_payload)


def main():
    parser = argparse.ArgumentParser(description="Lecture du manifeste de signature OMS.")
    parser.add_argument(
        "signature",
        type=Path,
        help="Chemin vers le fichier de signature OMS."
    )

    args = parser.parse_args()
    manifest = read_manifest(args.signature)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()