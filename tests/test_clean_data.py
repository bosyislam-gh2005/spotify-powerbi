"""Unit tests for src/clean_data.py, using a tiny hand-made dataset."""

import pandas as pd
import pytest

from clean_data import FACT_COLUMNS, build_track_genres, clean, mood


def make_raw(rows):
    base = {
        "track_id": "t1", "track_name": "Song", "track_artist": "Artist", "track_popularity": 80,
        "track_album_id": "a1", "track_album_name": "Album", "track_album_release_date": "2019-06-14",
        "playlist_name": "Mix", "playlist_id": "p1", "playlist_genre": "pop", "playlist_subgenre": "dance pop",
        "danceability": 0.7, "energy": 0.8, "key": 1, "loudness": -5.0, "mode": 1, "speechiness": 0.05,
        "acousticness": 0.1, "instrumentalness": 0.0, "liveness": 0.1, "valence": 0.6, "tempo": 120.0,
        "duration_ms": 210000,
    }
    return pd.DataFrame([{**base, **r} for r in rows])


def test_one_row_per_track():
    raw = make_raw([{}, {"playlist_id": "p2", "playlist_genre": "edm", "playlist_subgenre": "big room"}])
    out = clean(raw)
    assert len(out) == 1
    assert out.loc[0, "genre_count"] == 2


def test_release_year_from_partial_dates():
    out = clean(make_raw([{"track_id": "t1", "track_album_release_date": "2012"},
                          {"track_id": "t2", "track_album_release_date": "1987-03"}])).set_index("track_id")
    assert out.loc["t1", "release_year"] == 2012
    assert out.loc["t2", "release_year"] == 1987
    assert out.loc["t2", "release_decade"] == "1980s"


def test_derived_columns():
    out = clean(make_raw([{}]))
    row = out.loc[0]
    assert row["duration_min"] == 3.5
    assert row["key_name"] == "C#"
    assert row["mode_name"] == "Major"
    assert row["popularity_tier"] == "Hit (70-100)"
    assert row["tempo_group"] == "110-129"
    assert row["length_group"] == "3-3.5 min"


def test_zero_tempo_tracks_dropped():
    out = clean(make_raw([{"track_id": "t1"}, {"track_id": "t2", "tempo": 0.0}]))
    assert out["track_id"].tolist() == ["t1"]


@pytest.mark.parametrize("valence, energy, expected", [
    (0.8, 0.8, "Happy & Energetic"), (0.2, 0.9, "Tense & Energetic"),
    (0.7, 0.3, "Calm & Positive"), (0.1, 0.2, "Sad & Calm")])
def test_mood_quadrants(valence, energy, expected):
    assert mood(pd.Series([valence]), pd.Series([energy])).iloc[0] == expected


def test_genre_bridge():
    raw = make_raw([{}, {"playlist_id": "p2"}, {"playlist_genre": "r&b", "playlist_subgenre": "neo soul"}])
    bridge = build_track_genres(raw, clean(raw)["track_id"])
    assert len(bridge) == 2                                   # duplicate (track, genre, subgenre) removed
    assert set(bridge["genre"]) == {"Pop", "R&B"}
    assert "Dance Pop" in set(bridge["subgenre"])


def test_fact_columns():
    assert list(clean(make_raw([{}]))[FACT_COLUMNS].columns) == FACT_COLUMNS
