"""Steps 1-4 of the notebook: load, parse dates, split movies/series, derive fields."""
import io

import pandas as pd
import re


def load_viewing_history(raw: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw))
    if not {"Title", "Date"}.issubset(df.columns):
        raise ValueError("CSV must contain 'Title' and 'Date' columns")
    df = df[["Title", "Date"]].dropna().copy()
    df["Date"] = _parse_dates(df["Date"])
    df = df.dropna(subset=["Date"])
    df["Month"] = df["Date"].dt.month
    df["Year"] = df["Date"].dt.year
    df["Day of week"] = df["Date"].dt.day_of_week  # 0 = Monday
    return df


def _parse_dates(s: pd.Series) -> pd.Series:
    """Netflix exports dd/mm/yyyy or mm/dd/yy depending on account region.
    Try each format on the whole column and keep the one that parses most rows."""
    best, best_ok = None, -1
    for fmt in ("%d/%m/%Y", "%m/%d/%y", "%m/%d/%Y", "%d/%m/%y", "%Y-%m-%d"):
        parsed = pd.to_datetime(s, format=fmt, errors="coerce")
        ok = parsed.notna().sum()
        if ok > best_ok:
            best, best_ok = parsed, ok
    return best


# def split_movies_series(df: pd.DataFrame, year: int):
#     """Titles containing ':' are series episodes; the rest are movies."""
#     selected = df[df["Year"] == year].copy()
#     is_series = selected["Title"].str.contains(":", regex=False)
#     movies = selected[~is_series].copy()
#     series = selected[is_series].copy()
#     series["Show"] = series["Title"].str.split(":").str[0].str.strip()
#     return selected, movies, series

# "Show: "Episode name"", "Show: Season 2: ...", "Show: Episode 3" -> series
EPISODE_HINT = re.compile(r':\s*"|:\s*(?:season|series|episode)\b', re.IGNORECASE)
def split_movies_series(df: pd.DataFrame, year: int):
    """A title with a colon is a series if any of these hold:
    - it has 2+ colons (Show: Season 1: Episode)
    - a quote or Season/Series/Episode follows the colon (Monster: "CHAPTER 25")
    - the text before the colon is shared by 2+ different titles in the whole history
    Everything else is a movie, so "Dune: Part Two" stays a movie."""
    title = df["Title"]
    prefix = title.str.split(":").str[0].str.strip()
    shared = title.groupby(prefix).transform("nunique") >= 2
    is_series_all = title.str.contains(":", regex=False) & (
        (title.str.count(":") >= 2) | title.str.contains(EPISODE_HINT) | shared
    )
    selected = df[df["Year"] == year].copy()
    is_series = is_series_all[selected.index]
    movies = selected[not is_series].copy()
    series = selected[is_series].copy()
    series["Show"] = series["Title"].str.split(":").str[0].str.strip()
    return selected, movies, series