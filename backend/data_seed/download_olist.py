"""Download the real-world Olist Brazilian E-Commerce dataset into data/raw/olist."""

import shutil
from pathlib import Path

import kagglehub
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_OLIST_DIR = PROJECT_ROOT / "data" / "raw" / "olist"
DATASET_SLUG = "olistbr/brazilian-ecommerce"


def download_and_inspect() -> None:
    """Download Olist CSVs via kagglehub, copy to data/raw/olist, and print summary."""
    RAW_OLIST_DIR.mkdir(parents=True, exist_ok=True)
    cached_dir = Path(kagglehub.dataset_download(DATASET_SLUG))
    print(f"Downloaded Olist dataset cache: {cached_dir}")

    csv_files = sorted(cached_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {cached_dir}")

    print(f"\nCopying {len(csv_files)} CSV files to {RAW_OLIST_DIR}:")
    for src in csv_files:
        dst = RAW_OLIST_DIR / src.name
        shutil.copy2(src, dst)
        df = pd.read_csv(dst)
        print(f"  - {dst.name}: {len(df):,} rows x {len(df.columns)} cols | {list(df.columns)}")


if __name__ == "__main__":
    download_and_inspect()
