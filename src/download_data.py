"""Download the 30000 Spotify Songs dataset from Kaggle into data/raw/.

Dataset: https://www.kaggle.com/datasets/joebeachcapital/30000-spotify-songs

Credentials (pick one, see README > "Kaggle API setup"):
  * KAGGLE_API_TOKEN environment variable, or
  * KAGGLE_USERNAME + KAGGLE_KEY environment variables, or
  * ~/.kaggle/kaggle.json  (Windows: C:\\Users\\<you>\\.kaggle\\kaggle.json)

Usage:
    python src/download_data.py            # skip if the file already exists
    python src/download_data.py --force    # re-download
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

DATASET_HANDLE = "joebeachcapital/30000-spotify-songs"
FILE_NAME = "spotify_songs.csv"

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"


def download(force: bool = False) -> Path:
    """Download the CSV from Kaggle and copy it to data/raw/. Returns the local path."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = RAW_DIR / FILE_NAME

    if target.exists() and not force:
        print(f"[skip] {target.relative_to(ROOT)} already exists (use --force to re-download)")
        return target

    try:
        import kagglehub
    except ImportError:
        sys.exit("kagglehub is not installed. Run: pip install -r requirements.txt")

    print(f"[download] {DATASET_HANDLE} from Kaggle ...")
    downloaded = Path(kagglehub.dataset_download(DATASET_HANDLE, force_download=force))

    # kagglehub returns the dataset folder; find the CSV inside it.
    source = downloaded if downloaded.is_file() else next(downloaded.rglob(FILE_NAME), None)
    if source is None or not source.exists():
        sys.exit(f"Could not find {FILE_NAME} in {downloaded}")

    shutil.copy2(source, target)
    size_mb = target.stat().st_size / 1_048_576
    print(f"[done] saved {target.relative_to(ROOT)} ({size_mb:.1f} MB)")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="re-download even if the file exists")
    args = parser.parse_args()
    download(force=args.force)


if __name__ == "__main__":
    main()
