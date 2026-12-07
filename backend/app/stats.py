"""Steps 5-7 of the notebook: totals, monthly/weekday counts, longest streak, genres."""
import pandas as pd

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def totals(movies: pd.DataFrame, series: pd.DataFrame) -> dict:
    all_dates = pd.concat([movies["Date"], series["Date"]])
    return {
        "views": len(movies) + len(series),
        "days_watched": int(all_dates.dt.normalize().nunique()),
        "movies_watched": len(movies),
        "unique_movies": int(movies["Title"].nunique()),
        "series_episodes": len(series),
        "unique_series": int(series["Show"].nunique()),
    }


def monthly(selected: pd.DataFrame) -> list[dict]:
    counts = selected.groupby("Month").size()
    return [{"month": m, "count": int(counts.get(m, 0))} for m in range(1, 13)]


def weekday(selected: pd.DataFrame) -> list[dict]:
    counts = selected.groupby("Day of week").size()
    return [{"day": DAY_NAMES[d], "count": int(counts.get(d, 0))} for d in range(7)]


def longest_streak(selected: pd.DataFrame) -> dict | None:
    if selected.empty:
        return None
    dates = selected["Date"].dt.normalize().drop_duplicates().sort_values()
    groups = dates.diff().dt.days.ne(1).cumsum()
    streaks = dates.groupby(groups).agg(start_date="min", end_date="max", days="count")
    best = streaks.loc[streaks["days"].idxmax()]
    return {
        "start_date": best["start_date"].date().isoformat(),
        "end_date": best["end_date"].date().isoformat(),
        "days": int(best["days"]),
    }


def top_titles(movies: pd.DataFrame, series: pd.DataFrame, n: int = 5) -> list[dict]:
    """Movies by title, series by show name; ranked by plays, then most recently watched."""
    allv = pd.concat([
        movies.assign(key=movies["Title"], kind="movie"),
        series.assign(key=series["Show"], kind="series"),
    ])
    g = (allv.groupby("key")
         .agg(plays=("Date", "size"), last=("Date", "max"), kind=("kind", "first"))
         .reset_index()
         .sort_values(["plays", "last"], ascending=False)
         .head(n))
    return [{"title": r.key, "plays": int(r.plays), "kind": r.kind,
             "last_watched": r.last.date().isoformat()} for r in g.itertuples()]


def genre_stats(
    movies: pd.DataFrame, series: pd.DataFrame, title_info: dict[str, dict | None]
) -> dict:
    """Notebook counts genres per unique title. Also returns a view-weighted count
    (every episode/movie watched counts once) which is usually what 'most watched' means."""
    views = pd.concat(
        [movies["Title"].rename("key"), series["Show"].rename("key")]
    ).to_frame()
    views["genres"] = views["key"].map(
        lambda k: (title_info.get(k) or {}).get("genres", [])
    )
    by_view = views.explode("genres").dropna(subset=["genres"]).groupby("genres").size()

    unique = pd.DataFrame({"key": list(title_info)})
    unique["genres"] = unique["key"].map(lambda k: (title_info[k] or {}).get("genres", []))
    by_title = unique.explode("genres").dropna(subset=["genres"]).groupby("genres").size()

    def to_list(s):
        return [{"genre": g, "count": int(c)} for g, c in s.sort_values(ascending=False).items()]

    return {
        "by_views": to_list(by_view),
        "by_unique_titles": to_list(by_title),
        "top_genre": by_view.idxmax() if not by_view.empty else None,
        "unmatched_titles": [k for k, v in title_info.items() if v is None],
    }
