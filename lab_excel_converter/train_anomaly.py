import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT_DIR = BASE_DIR / "input_test"
MODELS_DIR = BASE_DIR / "models"
MODEL_PATH = MODELS_DIR / "isolation_forest.joblib"
FEATURES_PATH = MODELS_DIR / "isolation_forest_features.json"

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def load_tabular_file(file_path: Path) -> pd.DataFrame:
    """Load a CSV or Excel file into a DataFrame."""
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(file_path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(file_path)
    raise ValueError(f"Unsupported file type: {file_path.suffix}")


def collect_training_dataframe(input_path: Path) -> pd.DataFrame:
    """Load and concatenate all supported files from a file or directory."""
    if input_path.is_file():
        files = [input_path]
    elif input_path.is_dir():
        files = sorted(
            p for p in input_path.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )
    else:
        raise FileNotFoundError(f"Input path does not exist: {input_path}")

    if not files:
        raise FileNotFoundError(
            f"No CSV or Excel files found in {input_path}"
        )

    frames = []
    for file_path in files:
        print(f"Loading training data: {file_path.name}")
        df = load_tabular_file(file_path)
        frames.append(df)

    return pd.concat(frames, ignore_index=True)


def prepare_numeric_features(df: pd.DataFrame) -> pd.DataFrame:
    """Extract numeric columns and impute missing values with column medians."""
    numeric_df = df.apply(pd.to_numeric, errors="coerce")
    # Keep columns that have at least one valid numeric value
    valid_cols = [col for col in numeric_df.columns if numeric_df[col].notna().any()]
    if not valid_cols:
        raise ValueError("No numeric columns with valid data found for training.")

    numeric_df = numeric_df[valid_cols]
    medians = numeric_df.median(numeric_only=True).fillna(0.0)
    return numeric_df.fillna(medians)


def train_isolation_forest(
    input_path: Path,
    n_estimators: int = 200,
    contamination: str | float = "auto",
    random_state: int = 42,
) -> None:
    """Train an IsolationForest model and save model + feature metadata."""
    raw_df = collect_training_dataframe(input_path)
    feature_df = prepare_numeric_features(raw_df)

    model = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=random_state,
    )
    model.fit(feature_df)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)

    metadata = {
        "features": list(feature_df.columns),
        "training_rows": int(len(feature_df)),
        "model": "IsolationForest",
        "n_estimators": n_estimators,
        "contamination": contamination,
    }
    FEATURES_PATH.write_text(json.dumps(metadata, indent=4), encoding="utf-8")

    preds = model.predict(feature_df)
    anomaly_count = int(np.sum(preds == -1))
    print(f"Saved model to: {MODEL_PATH}")
    print(f"Saved features metadata to: {FEATURES_PATH}")
    print(
        f"Training complete: {len(feature_df)} rows, "
        f"{len(feature_df.columns)} features, "
        f"{anomaly_count} flagged anomalies in training set."
    )


def parse_contamination(value: str) -> str | float:
    """Parse contamination argument as 'auto' or float in (0, 0.5]."""
    if value.lower() == "auto":
        return "auto"
    parsed = float(value)
    if not (0.0 < parsed <= 0.5):
        raise argparse.ArgumentTypeError("contamination must be 'auto' or in (0, 0.5]")
    return parsed


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train IsolationForest anomaly detector for lab_excel_converter."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help="Path to a CSV/Excel file or directory of training files (default: input_test/).",
    )
    parser.add_argument(
        "--n-estimators",
        type=int,
        default=200,
        help="Number of trees in IsolationForest (default: 200).",
    )
    parser.add_argument(
        "--contamination",
        type=parse_contamination,
        default="auto",
        help="Expected proportion of outliers or 'auto' (default: auto).",
    )
    args = parser.parse_args()

    train_isolation_forest(
        input_path=args.input,
        n_estimators=args.n_estimators,
        contamination=args.contamination,
    )


if __name__ == "__main__":
    main()
