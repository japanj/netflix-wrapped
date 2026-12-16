// Draws the 1080x1920 story cards. Pure canvas code: pass in a canvas factory
// (document.createElement in the browser, @napi-rs/canvas in the preview script).

export const W = 1080;
export const H = 1920;

const THEMES = {
  classic: {
    accent: "#E50914",
    top: ["#F0101C", "#A30610"],
    bottom: ["#E50914", "#7D050C"],
    corner: ["#4A0207", "#C20812"],
  },
  colourblind: {
    accent: "#E69F00",
    top: ["#2A8FD6", "#0B4F7F"],
    bottom: ["#0072B2", "#043A5C"],
    corner: ["#021F33", "#1E88CC"],
  },
};
let T = THEMES.classic;
let RED = T.accent; // still named RED so the rest of your code works unchanged
const BRAND_RED = "#E50914"; // for the Netflix N

const WHITE = "#FFFFFF";
const GREY = "#B8B8B8";
const DIM = "rgba(255,255,255,0.28)";
const FONT = 'Figtree, system-ui, -apple-system, "Segoe UI", sans-serif';
const MX = 100; // left margin
const RX = W - 100; // right edge of content
const MAXW = RX - MX;

const MON = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];
const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const fmtDate = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${MON[m - 1]} ${y}`;
};
const fmtShort = (iso) => {
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MON[m - 1]}`;
};
const fmtNum = (n) => n.toLocaleString("en-US");
const plural = (n, one, many = one + "s") => (n === 1 ? one : many);
const argmax = (a) => a.indexOf(Math.max(...a));

const CREDIT = "github.com/japanj";

// ---------- drawing helpers ----------

const setFont = (ctx, size, weight) =>
  (ctx.font = `${weight} ${size}px ${FONT}`);

function text(
  ctx,
  s,
  x,
  y,
  { size = 40, weight = 500, color = WHITE, align = "left" } = {},
) {
  setFont(ctx, size, weight);
  ctx.fillStyle = color;
  ctx.textAlign = align;
  ctx.textBaseline = "alphabetic";
  ctx.fillText(s, x, y);
}

/** Letter-spaced uppercase label (drawn per character so it works in every browser). */
function spaced(
  ctx,
  s,
  x,
  y,
  {
    size = 28,
    weight = 500,
    color = GREY,
    spacing = 0.28,
    align = "left",
  } = {},
) {
  setFont(ctx, size, weight);
  ctx.fillStyle = color;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  const gap = size * spacing;
  const chars = [...s.toUpperCase()];
  const widths = chars.map((c) => ctx.measureText(c).width);
  const total = widths.reduce((a, b) => a + b, 0) + gap * (chars.length - 1);
  let cx = align === "right" ? x - total : x;
  chars.forEach((c, i) => {
    ctx.fillText(c, cx, y);
    cx += widths[i] + gap;
  });
}

/** Like spaced(), but takes [{ text, color }] parts so one line can have several colours. */
function spacedParts(
  ctx,
  parts,
  x,
  y,
  { size = 30, weight = 500, spacing = 0.3 } = {},
) {
  setFont(ctx, size, weight);
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  const gap = size * spacing;
  let cx = x;
  for (const { text, color } of parts) {
    ctx.fillStyle = color;
    for (const c of [...text.toUpperCase()]) {
      ctx.fillText(c, cx, y);
      cx += ctx.measureText(c).width + gap;
    }
  }
}

function fitSize(ctx, s, weight, maxW, start, min = 64) {
  let size = start;
  for (; size > min; size -= 4) {
    setFont(ctx, size, weight);
    if (ctx.measureText(s).width <= maxW) break;
  }
  return size;
}

function truncate(ctx, s, maxW) {
  if (ctx.measureText(s).width <= maxW) return s;
  let t = s;
  while (t.length > 1 && ctx.measureText(t + "…").width > maxW)
    t = t.slice(0, -1);
  return t.trimEnd() + "…";
}

function rect(ctx, x, y, w, h, color) {
  ctx.fillStyle = color;
  ctx.fillRect(x, y, w, h);
}

function topIdx(values) {
  const max = Math.max(...values);
  return max > 0
    ? values.map((v, i) => (v === max ? i : -1)).filter((i) => i >= 0)
    : [];
}

function joinNames(names) {
  return names.length <= 2
    ? names.join(" & ")
    : names.slice(0, -1).join(", ") + " & " + names.at(-1);
}

function viewerType(t) {
  return t.unique_series > t.unique_movies
    ? "Series Binger"
    : t.unique_movies > t.unique_series
      ? "Movie Lover"
      : "Balanced Watcher";
}

function setTheme(name) {
  T = THEMES[name] ?? THEMES.classic;
  RED = T.accent;
}
// ---------- shared card chrome ----------

// Three corner-shape layouts so cards don't all look identical.
const SHAPES = [
  { tx: 555, td: 735, bx: 345, by: 1545 },
  { tx: 700, td: 520, bx: 180, by: 1665 },
  { tx: 430, td: 900, bx: 560, by: 1470 },
];

function background(ctx, variant) {
  const s = SHAPES[variant % SHAPES.length];
  rect(ctx, 0, 0, W, H, "#000");

  let g = ctx.createLinearGradient(s.tx, 0, W, s.td * 0.75);
  g.addColorStop(0, T.top[0]);
  g.addColorStop(0.45, T.top[1]);
  g.addColorStop(1, "#000");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(s.tx, 0);
  ctx.lineTo(W, 0);
  ctx.lineTo(W, s.td);
  ctx.closePath();
  ctx.fill();

  g = ctx.createLinearGradient(W, s.by, s.bx, H);
  g.addColorStop(0, T.bottom[0]);
  g.addColorStop(0.55, T.bottom[1]);
  g.addColorStop(1, "#000");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(s.bx, H);
  ctx.quadraticCurveTo(W * 0.8, H, W, s.by);
  ctx.lineTo(W, H);
  ctx.closePath();
  ctx.fill();

  g = ctx.createLinearGradient(W * 0.8, H, W, H - 160);
  g.addColorStop(0, T.corner[0]);
  g.addColorStop(1, T.corner[1]);
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(W * 0.8, H);
  ctx.bezierCurveTo(W * 0.9, H - 20, W * 0.98, H - 90, W, H - 170);
  ctx.lineTo(W, H);
  ctx.closePath();
  ctx.fill();
}

/** Simplified red "N" mark in the top-left, as in the reference design. */
function logo(ctx, x = MX, y = 120, w = 76, h = 135) {
  const bar = w * 0.28;
  rect(ctx, x, y, bar, h, "#B1060F");
  rect(ctx, x + w - bar, y, bar, h, "#B1060F");
  ctx.fillStyle = BRAND_RED;
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(x + bar, y);
  ctx.lineTo(x + w, y + h);
  ctx.lineTo(x + w - bar, y + h);
  ctx.closePath();
  ctx.fill();
}

function footer(ctx, year, label) {
  spaced(ctx, label ?? `My Netflix Wrapped ${year}`, MX, 1653, { size: 30 });
  rect(ctx, MX, 1705, 194, 4, RED);
  spaced(
    ctx,
    "This product uses the TMDB API but is not endorsed or certified by TMDB.",
    MX,
    1790,
    { size: 16, spacing: 0.1, color: "rgba(255,255,255,0.7)" },
  );
  spaced(ctx, CREDIT, MX, 1840, {
    size: 22,
    spacing: 0.2,
    color: "rgba(255,255,255,0.7)",
  });
}

/** Two-line headline (white over red) + letter-spaced subtitle. */
function frame(ctx, { variant, year, l1, l2, sub, footerLabel }) {
  background(ctx, variant);
  logo(ctx);
  const size = Math.min(
    fitSize(ctx, l1, 800, MAXW, 150),
    fitSize(ctx, l2, 800, MAXW, 150),
  );
  const y1 = 494;
  const y2 = y1 + size * 0.88;
  text(ctx, l1, MX, y1, { size, weight: 800 });
  text(ctx, l2, MX, y2, { size, weight: 800, color: RED });
  if (sub) {
    if (Array.isArray(sub))
      spacedParts(ctx, sub, MX, y2 + 84, { size: 30, spacing: 0.3 });
    else
      spaced(ctx, sub, MX, y2 + 84, {
        size: 30,
        spacing: 0.3,
        color: "#CFCFCF",
      });
  }
  footer(ctx, year, footerLabel);
}

// ---------- cards ----------

function overview(ctx, d) {
  const t = d.totals;
  frame(ctx, {
    variant: 0,
    year: d.year,
    l1: "My Netflix",
    l2: "Wrapped",
    sub: [
      { text: "You’re a ", color: WHITE },
      { text: viewerType(t), color: RED },
    ],
    footerLabel: "See you next year!",
  });
  spaced(ctx, "Total watched", MX, 864, { size: 26 });
  text(ctx, `${fmtNum(t.views)} ${plural(t.views, "play")}`, MX, 965, {
    size: 84,
    weight: 800,
  });
  rect(ctx, 542, 849, 2, 122, "rgba(255,255,255,0.3)");
  spaced(ctx, "Days watched", 632, 864, { size: 26 });
  text(
    ctx,
    `${fmtNum(t.days_watched)} ${plural(t.days_watched, "day")}`,
    632,
    965,
    { size: 84, weight: 800 },
  );
  if (
    (viewerType(t) === "Series Binger") ||
    (viewerType(t) === "Balanced Watcher")
  ) {
    spaced(
      ctx,
      `Your top ${Math.min(5, d.top_series.length)} shows`,
      MX,
      1111,
      {
        size: 30,
        color: "#CFCFCF",
      },
    );
    spaced(ctx, "Last watched", RX, 1111, {
      size: 20,
      spacing: 0.2,
      align: "right",
    });
    d.top_series.slice(0, 5).forEach((t, i) => {
      const y = 1203 + i * 70;
      text(ctx, String(i + 1), MX, y, { size: 40, weight: 800, color: RED });
      setFont(ctx, 38, 500);
      const title = truncate(ctx, t.title, 560);
      text(ctx, title, 195, y, { size: 38, weight: 500 });
      text(ctx, fmtDate(t.last_watched), RX, y - 2, {
        size: 30,
        color: GREY,
        align: "right",
      });
    });
  } else {
    spaced(
      ctx,
      `Latest watched ${Math.min(5, d.recent_movies.slice(0, 5).length)} movies`,
      MX,
      1111,
      {
        size: 30,
        color: "#CFCFCF",
      },
    );
    spaced(ctx, "Watched on", RX, 1111, {
      size: 20,
      spacing: 0.2,
      align: "right",
    });
    d.recent_movies.slice(0, 5).forEach((t, i) => {
      const y = 1203 + i * 70;
      text(ctx, String(i + 1), MX, y, { size: 40, weight: 800, color: RED });
      setFont(ctx, 38, 500);
      const title = truncate(ctx, t.title, 560);
      text(ctx, title, 195, y, { size: 38, weight: 500 });
      text(ctx, fmtDate(t.date), RX, y - 2, {
        size: 30,
        color: GREY,
        align: "right",
      });
    });
  }
}

function firstLast(ctx, d) {
  frame(ctx, {
    variant: 0,
    year: d.year,
    l1: "First & last",
    l2: `of ${d.year}`,
    sub: "How your year started and ended",
  });
  const block = (y, label, item, color) => {
    spaced(ctx, `${label} · ${fmtDate(item.date)}`, MX, y, { size: 26 });
    const size = fitSize(ctx, item.title, 800, MAXW, 100, 44);
    setFont(ctx, size, 800);
    text(ctx, truncate(ctx, item.title, MAXW), MX, y + 110, {
      size,
      weight: 800,
      color,
    });
    text(ctx, item.kind === "series" ? "Series" : "Movie", MX, y + 170, {
      size: 38,
      color: GREY,
    });
  };
  block(900, "First watch", d.first_last.first, WHITE);
  rect(ctx, MX, 1170, MAXW, 2, "rgba(255,255,255,0.2)");
  block(1260, "Last watch", d.first_last.last, RED);
}

function recentMovies(ctx, d) {
  frame(ctx, {
    variant: 1,
    year: d.year,
    l1: "Movie",
    l2: "nights",
    sub: "Your latest films",
  });
  d.recent_movies.forEach((m, i) => {
    const y = 940 + i * 110;
    setFont(ctx, 44, 700);
    text(ctx, truncate(ctx, m.title, 600), MX, y, { size: 44, weight: 700 });
    text(ctx, fmtDate(m.date), RX, y, {
      size: 32,
      color: GREY,
      align: "right",
    });
    rect(ctx, MX, y + 26, MAXW, 2, "rgba(255,255,255,0.15)");
  });
}

function moviesVsSeries(ctx, d) {
  const t = d.totals;
  const seriesPerson = t.series_episodes >= t.movies_watched;
  frame(ctx, {
    variant: 1,
    year: d.year,
    l1: "You’re a",
    l2: viewerType(t),
    sub: "Episodes vs. films",
  });
  const block = (y, label, value, sub, color) => {
    spaced(ctx, label, MX, y, { size: 26 });
    text(ctx, fmtNum(value), MX, y + 200, { size: 220, weight: 800, color });
    text(ctx, sub, MX, y + 262, { size: 38, color: GREY });
  };
  block(
    870,
    "Series episodes",
    t.series_episodes,
    `across ${fmtNum(t.unique_series)} different ${plural(t.unique_series, "show")}`,
    WHITE,
  );
  rect(ctx, MX, 1210, MAXW, 2, "rgba(255,255,255,0.2)");
  block(
    1280,
    "Movies",
    t.movies_watched,
    `unique ${plural(t.unique_movies, "title")}`,
    RED,
  );
}

function months(ctx, d) {
  const counts = d.monthly.map((m) => m.count);
  const peak = argmax(counts);
  frame(ctx, {
    variant: 2,
    year: d.year,
    l1: "Binge month",
    l2: MONTHS[peak],
    sub: `${fmtNum(counts[peak])} ${plural(counts[peak], "play")} in ${MONTHS[peak]}`,
  });
  const max = Math.max(...counts, 1);
  const bw = 56;
  const gap = (MAXW - bw * 12) / 11;
  const base = 1500;
  counts.forEach((c, i) => {
    const h = c ? Math.max(10, (520 * c) / max) : 6;
    const x = MX + i * (bw + gap);
    rect(
      ctx,
      x,
      base - h,
      bw,
      h,
      i === peak ? RED : c ? DIM : "rgba(255,255,255,0.12)",
    );
    if (i === peak)
      text(ctx, fmtNum(c), x + bw / 2, base - h - 18, {
        size: 34,
        weight: 800,
        align: "center",
      });
    ctx.save();
    ctx.translate(x + bw / 2, base + 34); // anchor point under the bar's center
    ctx.rotate(-Math.PI / 4); // -45°(the label reads up and to the right)
    text(ctx, MON[i], 0, 0, {
      size: 28,
      weight: 700,
      color: i === peak ? WHITE : GREY,
      align: "right",
    });
    ctx.restore();
  });
}

function weekdays(ctx, d) {
  const counts = d.weekday.map((w) => w.count);
  const peaks = topIdx(counts); // array, e.g. [4, 6]
  const names = peaks.map((i) => d.weekday[i].day);
  const many = names.length > 2; // avoid overflowing the headline
  const top = counts[peaks[0]];
  frame(ctx, {
    variant: 0,
    year: d.year,
    l1: peaks.length > 1 ? "Couch-watching days" : "Couch-watching day",
    l2: joinNames(many ? names.map((n) => n.slice(0, 3)) : names),
    sub: `${fmtNum(top)} ${plural(top, "play")} on ${names.map((n) => n + "s").join(" & ")}`,
  });
  const max = Math.max(...counts, 1);
  d.weekday.forEach((w, i) => {
    const y = 940 + i * 92;
    const isPeak = peaks.includes(i); // was: i === peak
    spaced(ctx, w.day.slice(0, 3), MX, y, {
      size: 30,
      weight: 700,
      color: isPeak ? WHITE : GREY,
    });
    const bw = Math.max(8, (560 * w.count) / max);
    rect(ctx, 250, y - 32, bw, 38, isPeak ? RED : DIM);
    text(ctx, fmtNum(w.count), RX, y, {
      size: 34,
      weight: 700,
      color: isPeak ? WHITE : GREY,
      align: "right",
    });
  });
}

function streak(ctx, d) {
  const s = d.longest_streak;
  frame(ctx, {
    variant: 1,
    year: d.year,
    l1: "Your Longest",
    l2: "streak",
    sub: "Consecutive days watching",
  });
  const size = fitSize(ctx, String(s.days), 800, MAXW, 520, 200);
  text(ctx, String(s.days), MX - 10, 1290, { size, weight: 800, color: RED });
  text(ctx, `${plural(s.days, "day")} in a row`, MX, 1400, {
    size: 72,
    weight: 700,
  });
  const range =
    s.days > 1
      ? `${fmtShort(s.start_date)} – ${fmtDate(s.end_date)}`
      : fmtDate(s.start_date);
  spaced(ctx, range, MX, 1490, { size: 30, color: "#CFCFCF" });
}

function genres(ctx, d) {
  const list = d.genres.by_unique_titles.slice(0, 5);
  frame(ctx, {
    variant: 2,
    year: d.year,
    l1: "Top genre",
    l2: list[0].genre,
    sub: "What you watched most",
  });
  const max = list[0].count;
  list.forEach((g, i) => {
    const y = 940 + i * 120;
    text(ctx, String(i + 1), MX, y, { size: 44, weight: 800, color: RED });
    setFont(ctx, 46, 700);
    text(ctx, truncate(ctx, g.genre, 560), 195, y, { size: 46, weight: 700 });
    text(ctx, `${fmtNum(g.count)} ${plural(g.count, "title")}`, RX, y, {
      size: 32,
      color: GREY,
      align: "right",
    });
    rect(ctx, 195, y + 22, RX - 195, 8, "rgba(255,255,255,0.12)");
    rect(
      ctx,
      195,
      y + 22,
      Math.max(12, ((RX - 195) * g.count) / max),
      8,
      i === 0 ? RED : DIM,
    );
  });
}

/** Returns [{ id, title, canvas }] for every card the data supports. */
export function renderCards(data, makeCanvas, theme = "classic") {
  setTheme(theme);
  const defs = [{ id: "overview", title: "Overview", draw: overview }];
  if (data.first_last)
    defs.push({ id: "firstlast", title: "First & last", draw: firstLast });
  if (data.recent_movies?.length)
    defs.push({ id: "movies", title: "Recent movies", draw: recentMovies });
  if (data.totals.views > 0)
    defs.push({
      id: "format",
      title: "Series vs movies",
      draw: moviesVsSeries,
    });
  defs.push({ id: "months", title: "Peak month", draw: months });
  defs.push({ id: "weekdays", title: "Peak day", draw: weekdays });
  if (data.longest_streak)
    defs.push({ id: "streak", title: "Longest streak", draw: streak });
  if (data.genres?.by_unique_titles?.length)
    defs.push({ id: "genres", title: "Top genre", draw: genres });

  return defs.map(({ id, title, draw }) => {
    const canvas = makeCanvas(W, H);
    draw(canvas.getContext("2d"), data);
    return { id, title, canvas };
  });
}
