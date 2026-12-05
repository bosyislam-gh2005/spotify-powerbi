"""Generate the report pages and visuals (PBIR) for the Spotify dashboard.

Usage:
    python src/powerbi/build_report.py
Then open SpotifyDashboard.pbip in Power BI Desktop.
"""
import argparse
from pathlib import Path

from pbip import (ROW1_Y, ROW2_Y, Page, chart, column, matrix, measure, min_filter, single_color,
                  table_visual, topn_filter, write_pages)

ROOT = Path(__file__).resolve().parents[2]
NAME = "SpotifyDashboard"
F = "fact_tracks"


def m(name, display=None):
    return (measure(F, name), display) if display else measure(F, name)


GENRE = column("track_genres", "genre")
SUBGENRE = column("track_genres", "subgenre")


def slicers():
    return [(GENRE, "Genre", None), (SUBGENRE, "Subgenre", None),
            (column(F, "release_decade"), "Decade", None)]


def build_pages():
    # ---- Overview -------------------------------------------------------------
    ov = Page("pageOverview", "Overview")
    ov.header("Spotify Songs", m("Report Subtitle"), slicers(), "ov")
    ov.kpis([m("Total Tracks"), m("Artists"), m("Albums"), m("Avg Popularity", "Avg Popularity (0-100)"),
             m("Hit Rate %", "Hit Rate (popularity 70+)"), m("Avg Duration", "Avg Duration (min)")], "ov")
    ov.row(ROW1_Y, [
        (38, "ovGenres", chart("clusteredBarChart", "Tracks by Genre", (GENRE, "Genre"), [m("Total Tracks")],
                               sort=(measure(F, "Total Tracks"), "Descending"), labels=True)),
        (62, "ovReleaseYear", chart("lineChart", "Tracks by Release Year (since 1970)",
                                    (column(F, "release_year"), "Release Year"), [m("Total Tracks")],
                                    sort=(column(F, "release_year"), "Ascending")),
         [min_filter("ovFrom1970", F, "release_year", 1970)]),
    ])
    ov.row(ROW2_Y, [
        (1, "ovPopularityByGenre", chart("clusteredColumnChart", "Average Popularity by Genre", (GENRE, "Genre"),
                                         [m("Avg Popularity")], sort=(measure(F, "Avg Popularity"), "Descending"),
                                         labels=True)),
        (1, "ovTopArtists", chart("clusteredBarChart", "Top 10 Artists by Number of Tracks",
                                  (column(F, "track_artist"), "Artist"), [m("Total Tracks")],
                                  sort=(measure(F, "Total Tracks"), "Descending"), labels=True),
         [topn_filter("ovTopArtistsN", F, "track_artist", 10, F, "Total Tracks")]),
    ])

    # ---- Audio features ---------------------------------------------------------
    au = Page("pageAudio", "Audio Features")
    au.header("Spotify Songs", m("Report Subtitle"), slicers(), "au")
    au.kpis([m("Avg Danceability"), m("Avg Energy"), m("Avg Valence", "Avg Valence (positivity)"),
             m("Avg Tempo", "Avg Tempo (BPM)")], "au")
    features = [m("Avg Danceability", "Danceability"), m("Avg Energy", "Energy"),
                m("Avg Valence", "Valence"), m("Avg Acousticness", "Acousticness")]
    au.row(ROW1_Y, [
        (55, "auProfile", chart("clusteredBarChart", "Audio Profile by Genre", (GENRE, "Genre"), features,
                                sort=(GENRE, "Ascending"))),
        (45, "auMoodMap", chart("scatterChart", "Subgenre Mood Map (valence vs energy)", (SUBGENRE, "Subgenre"),
                                [m("Avg Valence", "Valence")], series=(GENRE, "Genre"),
                                value_role="X", extra_roles={"Y": [m("Avg Energy", "Energy")],
                                                             "Size": [m("Total Tracks")]})),
    ])
    au.row(ROW2_Y, [
        (1.3, "auDecades", chart("lineChart", "How the Sound Changed by Decade",
                                 (column(F, "release_decade"), "Decade"), features,
                                 sort=(column(F, "release_decade"), "Ascending"))),
        (1, "auMood", chart("clusteredBarChart", "Tracks by Mood", (column(F, "mood"), "Mood"), [m("Total Tracks")],
                            sort=(column(F, "mood"), "Ascending"), labels=True)),
        (1, "auTempo", chart("clusteredColumnChart", "Tracks by Tempo (BPM)", (column(F, "tempo_group"), "Tempo"),
                             [m("Total Tracks")], sort=(column(F, "tempo_group"), "Ascending"), labels=True)),
    ])

    # ---- Popularity -----------------------------------------------------------
    po = Page("pagePopularity", "Popularity")
    po.header("Spotify Songs", m("Report Subtitle"), slicers(), "po")
    po.kpis([m("Avg Popularity", "Avg Popularity (0-100)"), m("Hit Rate %", "Hit Rate (popularity 70+)"),
             m("Major Key %", "Tracks in a Major Key"), m("Avg Speechiness")], "po")
    po.row(ROW1_Y, [
        (55, "poTopTracks", table_visual("Top 10 Most Popular Tracks",
                                         [(column(F, "track_name"), "Track"), (column(F, "track_artist"), "Artist"),
                                          m("Max Popularity", "Popularity")],
                                         sort=(measure(F, "Max Popularity"), "Descending")),
         [topn_filter("poTopTracksN", F, "track_name", 10, F, "Max Popularity")]),
        (45, "poTiers", chart("clusteredColumnChart", "Tracks by Popularity Tier",
                              (column(F, "popularity_tier"), "Popularity"), [m("Total Tracks")],
                              sort=(column(F, "popularity_tier"), "Ascending"), labels=True)),
    ])
    po.row(ROW2_Y, [
        (1, "poByMood", chart("clusteredBarChart", "Average Popularity by Mood", (column(F, "mood"), "Mood"),
                              [m("Avg Popularity")], sort=(column(F, "mood"), "Ascending"), labels=True)),
        (1, "poByLength", chart("clusteredColumnChart", "Average Popularity by Song Length",
                                (column(F, "length_group"), "Length"), [m("Avg Popularity")],
                                sort=(column(F, "length_group"), "Ascending"), labels=True)),
        (1, "poByDecade", chart("clusteredColumnChart", "Average Popularity by Decade",
                                (column(F, "release_decade"), "Decade"), [m("Avg Popularity")],
                                sort=(column(F, "release_decade"), "Ascending"), labels=True)),
    ])
    return [ov, au, po]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=ROOT)
    a = ap.parse_args()
    write_pages(a.root / f"{NAME}.Report", build_pages())


if __name__ == "__main__":
    main()
