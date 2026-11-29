
"""Comparaison comportementale avec les poids au format PyTorch.

Réutilise le protocole d'évaluation SafeTensors afin de
maintenir des conditions expérimentales identiques.
"""

from compare_predictions import (
    BASE_DIR,
    RESULTS_DIR,
    run_comparison,
)


PYTORCH_PATH = BASE_DIR / "pytorch" / "model"


def main():
    run_comparison(
        default_model_path=PYTORCH_PATH,
        default_output=RESULTS_DIR / "prediction_comparison_pytorch_reproduced.json",
        use_safetensors=False,
    )


if __name__ == "__main__":
    main()
