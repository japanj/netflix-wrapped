// Move the file processing to client side so the csv file won't be uploaded
const DAY_MS = 86400000;
const DAY_NAMES = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const EPISODE_HINT = /:\s*"|:\s*(?:season|series|episode|chapter)\b/i;

const iso = (day) => new Date(day * DAY_MS).toISOString().slice(0, 10);
const uniq = (a) => new Set(a).size;

// ---------- CSV ----------

function parseCsv(text) {
  const rows = [];
  let row = [],
    field = "",
    inQuotes = false;
  text = text.replace(/^\uFEFF/, "");
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else inQuotes = false;
      } else field += c;
    } else if (c === '"') inQuotes = true;
    else if (c === ",") {
      row.push(field);
      field = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field);
      field = "";
      rows.push(row);
      row = [];
    } else field += c;
  }
  if (field !== "" || row.length) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

// ---------- dates (same formats and "most rows parsed wins" rule as the backend) ----------

const FORMAT = { re: /^(\d{1,2})\/(\d{1,2})\/(\d{2}|\d{4})$/, order: "mdy" };

function toDay(y, m, d) {
  const t = Date.UTC(y, m - 1, d);
  const dt = new Date(t);
  return dt.getUTCFullYear() === y &&
    dt.getUTCMonth() === m - 1 &&
    dt.getUTCDate() === d
    ? t / DAY_MS
    : null;
}

function parseWith(fmt, s) {
  const m = fmt.re.exec(s);
  if (!m) return null;
  const [a, b, c] = m.slice(1).map(Number);
  let y, mo, d;
  if (fmt.order === "dmy") [d, mo, y] = [a, b, c];
  else if (fmt.order === "mdy") [mo, d, y] = [a, b, c];
  else [y, mo, d] = [a, b, c];
  if (fmt.order !== "ymd" && m[3].length === 2) y += y < 69 ? 2000 : 1900;
  return toDay(y, mo, d);
}

function dateParts(day) {
  const dt = new Date(day * DAY_MS);
  return {
    day,
    year: dt.getUTCFullYear(),
    month: dt.getUTCMonth() + 1,
    dow: (dt.getUTCDay() + 6) % 7, // 0 = Monday
  };
}

function parseDates(strings) {
  return strings.map((s) => {
    const day = parseWith(FORMAT, s);
    return day === null ? null : dateParts(day);
  });
}

/** Rows stay in CSV order (newest first). */
export function parseHistory(text) {
  const [header, ...body] = parseCsv(text);
  const ti = header ? header.findIndex((h) => h.trim() === "Title") : -1;
  const di = header ? header.findIndex((h) => h.trim() === "Date") : -1;
  if (ti < 0 || di < 0)
    throw new Error("CSV must contain 'Title' and 'Date' columns");

  const raw = body
    .map((r) => ({ title: (r[ti] ?? "").trim(), date: (r[di] ?? "").trim() }))
    .filter((r) => r.title && r.date);
  const dates = parseDates(raw.map((r) => r.date));
  const rows = [];
  raw.forEach((r, i) => dates[i] && rows.push({ title: r.title, ...dates[i] }));
  const bad = raw.length - rows.length;
  if (bad > 0)
    throw new Error(`${bad} of ${raw.length} rows have dates that are not in m/d/yy format.`);
  if (!rows.length) throw new Error("No valid rows found");
  return rows;
}

export const availableYears = (rows) =>
  [...new Set(rows.map((r) => r.year))].sort((a, b) => a - b);

// ---------- movies vs series ----------

function splitYear(rows, year, titleInfo = null) {
  const prefix = (t) => t.split(":")[0].trim();
  const byPrefix = new Map(); // prefix -> distinct titles, over the WHOLE history
  for (const r of rows) {
    const p = prefix(r.title);
    if (!byPrefix.has(p)) byPrefix.set(p, new Set());
    byPrefix.get(p).add(r.title);
  }
  const isSeries = (t) =>
    t.includes(":") &&
    (t.split(":").length - 1 >= 2 ||
      EPISODE_HINT.test(t) ||
      byPrefix.get(prefix(t)).size >= 3);

  const selected = rows
    .filter((r) => r.year === year)
    .map((r) => {
      const heuristicSeries = isSeries(r.title);
      const lookupKey = heuristicSeries ? prefix(r.title) : r.title;
      const mt = titleInfo?.get(lookupKey)?.media_type;
      const kind =
        r.title.startsWith("WWE") ||
        r.title.includes("Royal Rumble") ||
        r.title.includes("Backlash") ||
        mt === "tv"
          ? "series"
          : mt === "movie"
            ? "movie"
            : heuristicSeries
              ? "series"
              : "movie";
      const key =
        kind === "series" && r.title.includes(":")
          ? prefix(r.title)
          : lookupKey;
      return { ...r, kind, key, lookupKey };
    });
  return {
    selected,
    movies: selected.filter((r) => r.kind === "movie"),
    series: selected.filter((r) => r.kind === "series"),
  };
}

/** Unique movie titles + show names for a year: the ONLY thing sent to the server. */
export function titlesForYear(rows, year) {
  const { selected } = splitYear(rows, year);
  return [...new Set(selected.map((r) => r.key))];
}

// ---------- stats ----------

function totals(selected, movies, series) {
  return {
    views: selected.length,
    days_watched: uniq(selected.map((r) => r.day)),
    movies_watched: movies.length,
    unique_movies: uniq(movies.map((r) => r.title)),
    series_episodes: series.length,
    unique_series: uniq(series.map((r) => r.key)),
  };
}

function monthly(selected) {
  const c = Array(12).fill(0);
  selected.forEach((r) => c[r.month - 1]++);
  return c.map((count, i) => ({ month: i + 1, count }));
}

function weekday(selected) {
  const c = Array(7).fill(0);
  selected.forEach((r) => c[r.dow]++);
  return c.map((count, i) => ({ day: DAY_NAMES[i], count }));
}

function longestStreak(selected) {
  const days = [...new Set(selected.map((r) => r.day))].sort((a, b) => a - b);
  let best = { start: days[0], end: days[0], days: 1 };
  let start = days[0];
  for (let i = 1; i <= days.length; i++) {
    if (i === days.length || days[i] !== days[i - 1] + 1) {
      const len = days[i - 1] - start + 1;
      if (len > best.days) best = { start, end: days[i - 1], days: len };
      start = days[i];
    }
  }
  return {
    start_date: iso(best.start),
    end_date: iso(best.end),
    days: best.days,
  };
}

function topSeries(series, n = 5) {
  const g = new Map();
  for (const r of series) {
    const e = g.get(r.key) ?? { title: r.key, plays: 0, last: 0 };
    e.plays++;
    e.last = Math.max(e.last, r.day);
    g.set(r.key, e);
  }
  return [...g.values()]
    .sort(
      (a, b) =>
        b.plays - a.plays || b.last - a.last || a.title.localeCompare(b.title),
    )
    .slice(0, n)
    .map((e) => ({
      title: e.title,
      plays: e.plays,
      last_watched: iso(e.last),
    }));
}

function recentMovies(movies, n = 5) {
  const seen = new Set(),
    out = [];
  for (const r of [...movies].sort((a, b) => b.day - a.day)) {
    if (seen.has(r.title)) continue;
    seen.add(r.title);
    out.push({ title: r.title, date: iso(r.day) });
    if (out.length === n) break;
  }
  return out;
}

function firstLast(selected) {
  // CSV is newest-first: reverse, then stable sort, so same-day ties stay chronological.
  const all = [...selected].reverse().sort((a, b) => a.day - b.day);
  const pick = (r) => ({
    title: r.kind === "series" ? r.key : r.title,
    kind: r.kind,
    date: iso(r.day),
  });
  return { first: pick(all[0]), last: pick(all[all.length - 1]) };
}

function genreStats(selected, titleInfo) {
  const inc = (m, g) => m.set(g, (m.get(g) ?? 0) + 1);
  const byViews = new Map(),
    byTitle = new Map(),
    uniqueInfo = new Map();
  for (const r of selected) {
    const info = titleInfo.get(r.lookupKey ?? r.key);
    for (const g of info?.genres ?? []) inc(byViews, g);
    if (!uniqueInfo.has(r.key)) uniqueInfo.set(r.key, info);
  }
  for (const [, v] of uniqueInfo)
    for (const g of v?.genres ?? []) inc(byTitle, g);
  const toList = (m) =>
    [...m]
      .map(([genre, count]) => ({ genre, count }))
      .sort((a, b) => b.count - a.count || a.genre.localeCompare(b.genre));
  const by_views = toList(byViews);
  return {
    by_views,
    by_unique_titles: toList(byTitle),
    top_genre: by_views[0]?.genre ?? null,
    unmatched_titles: [...titleInfo].filter(([, v]) => !v).map(([k]) => k),
  };
}

/** titleInfo: Map<title, { media_type?: "movie" | "tv" | null, genres: string[] } | null> */
export function buildWrapped(rows, year, titleInfo) {
  const { selected, movies, series } = splitYear(rows, year, titleInfo);
  if (!selected.length) throw new Error(`No viewing activity in ${year}`);
  return {
    year,
    available_years: availableYears(rows),
    totals: totals(selected, movies, series),
    monthly: monthly(selected),
    weekday: weekday(selected),
    longest_streak: longestStreak(selected),
    top_series: topSeries(series),
    recent_movies: recentMovies(movies),
    first_last: firstLast(selected),
    genres: genreStats(selected, titleInfo),
  };
}