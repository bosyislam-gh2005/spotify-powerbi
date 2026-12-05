"""Clean the Spotify songs data and build a star schema for Power BI.

The raw file has one row per (track, playlist), so the same track can appear many times.

Input : data/raw/spotify_songs.csv
Output: data/processed/fact_tracks.csv    one row per unique track, with its audio features
        data/processed/track_genres.csv   bridge: track <-> playlist genre / subgenre

Usage:
    python src/clean_data.py
    python src/clean_data.py --input path/to/spotify_songs.csv --output path/to/folder
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "raw" / "spotify_songs.csv"
DEFAULT_OUTPUT = ROOT / "data" / "processed"

GENRE_NAMES = {"edm": "EDM", "rap": "Rap", "pop": "Pop", "r&b": "R&B", "latin": "Latin", "rock": "Rock"}
KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

POPULARITY_BINS = [-1, 24, 49, 69, 100]
POPULARITY_LABELS = ["Low (0-24)", "Medium (25-49)", "High (50-69)", "Hit (70-100)"]

TEMPO_BINS = [-1, 89, 109, 129, 149, np.inf]
TEMPO_LABELS = ["Slow (<90)", "90-109", "110-129", "130-149", "Fast (150+)"]

LENGTH_BINS = [0, 2.5, 3, 3.5, 4, np.inf]
LENGTH_LABELS = ["Under 2.5 min", "2.5-3 min", "3-3.5 min", "3.5-4 min", "4+ min"]

MOOD_ORDER = ["Happy & Energetic", "Tense & Energetic", "Calm & Positive", "Sad & Calm"]

AUDIO_FEATURES = ["danceability", "energy", "loudness", "speechiness", "acousticness",
                  "instrumentalness", "liveness", "valence", "tempo"]


def load_raw(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def mood(valence: pd.Series, energy: pd.Series) -> pd.Series:
    """Russell's circumplex: valence (positive vs negative) x energy (arousal)."""
    return pd.Series(np.select(
        [(valence >= 0.5) & (energy >= 0.5), (valence < 0.5) & (energy >= 0.5), (valence >= 0.5) & (energy < 0.5)],
        ["Happy & Energetic", "Tense & Energetic", "Calm & Positive"],
        default="Sad & Calm"), index=valence.index)


def bucket(values: pd.Series, bins, labels) -> tuple[pd.Series, pd.Series]:
    groups = pd.cut(values, bins, labels=labels).astype("string")
    return groups, groups.map({l: i for i, l in enumerate(labels)}).astype("Int64")


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Return one row per unique track with derived columns."""
    df = df.copy()
    for col in ["track_name", "track_artist", "track_album_name"]:
        df[col] = df[col].astype("string").str.strip().fillna("Unknown")

    # One row per track: the audio features are identical across playlists.
    tracks = df.drop_duplicates(subset="track_id").copy()
    tracks = tracks[tracks["tempo"] > 0]                       # tempo 0 = failed analysis

    release = tracks["track_album_release_date"].astype("string")
    tracks["release_year"] = pd.to_numeric(release.str[:4], errors="coerce").astype("Int64")
    tracks["release_decade"] = (tracks["release_year"] // 10 * 10).astype("string") + "s"
    tracks["duration_min"] = (tracks["duration_ms"] / 60000).round(2)

    tracks["key_name"] = tracks["key"].map(dict(enumerate(KEY_NAMES))).fillna("Unknown")
    tracks["mode_name"] = np.where(tracks["mode"] == 1, "Major", "Minor")
    tracks["mood"] = mood(tracks["valence"], tracks["energy"])
    tracks["mood_order"] = tracks["mood"].map({m: i for i, m in enumerate(MOOD_ORDER)})
    tracks["popularity_tier"], tracks["popularity_tier_order"] = bucket(
        tracks["track_popularity"], POPULARITY_BINS, POPULARITY_LABELS)
    tracks["tempo_group"], tracks["tempo_group_order"] = bucket(tracks["tempo"], TEMPO_BINS, TEMPO_LABELS)
    tracks["length_group"], tracks["length_group_order"] = bucket(tracks["duration_min"], LENGTH_BINS, LENGTH_LABELS)
    tracks["genre_count"] = tracks["track_id"].map(df.groupby("track_id")["playlist_genre"].nunique())
    return tracks.sort_values("track_id").reset_index(drop=True)


FACT_COLUMNS = [
    "track_id", "track_name", "track_artist", "track_popularity", "popularity_tier", "popularity_tier_order",
    "track_album_id", "track_album_name", "release_year", "release_decade",
    "duration_min", "length_group", "length_group_order",
    *AUDIO_FEATURES, "tempo_group", "tempo_group_order",
    "key_name", "mode_name", "mood", "mood_order", "genre_count",
]


def build_track_genres(raw: pd.DataFrame, track_ids: pd.Series) -> pd.DataFrame:
    bridge = raw[["track_id", "playlist_genre", "playlist_subgenre"]].drop_duplicates()
    bridge = bridge[bridge["track_id"].isin(track_ids)]
    bridge = bridge.rename(columns={"playlist_genre": "genre", "playlist_subgenre": "subgenre"})
    bridge["genre"] = bridge["genre"].map(GENRE_NAMES).fillna(bridge["genre"])
    bridge["subgenre"] = bridge["subgenre"].str.title().str.replace("Edm", "EDM").str.replace("R&B", "R&B")
    return bridge.sort_values(["track_id", "genre", "subgenre"]).reset_index(drop=True)


def run(input_path: Path = DEFAULT_INPUT, output_dir: Path = DEFAULT_OUTPUT) -> dict[str, pd.DataFrame]:
    raw = load_raw(input_path)
    tracks = clean(raw)
    tables = {
        "fact_tracks": tracks[FACT_COLUMNS],
        "track_genres": build_track_genres(raw, tracks["track_id"]),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(output_dir / f"{name}.csv", index=False)

    print(f"raw rows     : {len(raw):,} (track x playlist)")
    for name, table in tables.items():
        print(f"{name:<13}: {len(table):,} rows x {table.shape[1]} cols")
    return tables


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    run(args.input, args.output)


if __name__ == "__main__":
    main()
