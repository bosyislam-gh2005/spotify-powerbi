"""Generate the Power BI semantic model (TMDL) for the Spotify dashboard.

Usage:
    python src/powerbi/build_model.py                       # data folder = this repo's data/processed
    python src/powerbi/build_model.py --data-folder "D:\\data\\"
"""
import argparse
import os
from pathlib import Path

from pbip import Col, Rel, Table, measures_from_script, write_model, write_skeleton

ROOT = Path(__file__).resolve().parents[2]
NAME = "SpotifyDashboard"


def tables(measures: str) -> list[Table]:
    order = dict(summarize="none", hidden=True, dtype="int64")
    feat = dict(dtype="double", summarize="none", fmt="0.000")
    return [
        Table("fact_tracks", [
            Col("track_id"), Col("track_name"), Col("track_artist"),
            Col("track_popularity", "int64", "none"),
            Col("popularity_tier", sort_by="popularity_tier_order"), Col("popularity_tier_order", **order),
            Col("track_album_id", hidden=True), Col("track_album_name"),
            Col("release_year", "int64", "none"), Col("release_decade"),
            Col("duration_min", "double", "none", fmt="0.00"),
            Col("length_group", sort_by="length_group_order"), Col("length_group_order", **order),
            Col("danceability", **feat), Col("energy", **feat), Col("loudness", **feat),
            Col("speechiness", **feat), Col("acousticness", **feat), Col("instrumentalness", **feat),
            Col("liveness", **feat), Col("valence", **feat), Col("tempo", **feat),
            Col("tempo_group", sort_by="tempo_group_order"), Col("tempo_group_order", **order),
            Col("key_name"), Col("mode_name"),
            Col("mood", sort_by="mood_order"), Col("mood_order", **order),
            Col("genre_count", "int64", "none"),
        ], measures_tmdl=measures),
        Table("track_genres", [Col("track_id", hidden=True), Col("genre"), Col("subgenre")]),
    ]


RELATIONSHIPS = [
    # bridge: filter both ways so a genre slicer filters the tracks
    Rel("track_genres.track_id", "fact_tracks.track_id", both_directions=True),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=ROOT, help="where the .pbip project lives")
    ap.add_argument("--data-folder", default=str(ROOT / "data" / "processed") + os.sep)
    a = ap.parse_args()
    measures = measures_from_script(ROOT / "powerbi" / "measures.tmdl", NAME)
    write_skeleton(a.root, NAME, ROOT / "powerbi" / "theme.json")
    write_model(a.root / f"{NAME}.SemanticModel", NAME, tables(measures), RELATIONSHIPS, a.data_folder)
    print("model written:", a.root / f"{NAME}.SemanticModel")


if __name__ == "__main__":
    main()
