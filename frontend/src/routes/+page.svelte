<script>
  import "@fontsource/figtree/500.css";
  import "@fontsource/figtree/700.css";
  import "@fontsource/figtree/800.css";
  import { fetchGenres, warmServer } from "../lib/api.js";
  import { renderCards } from "../lib/cards.js";
  import {
    parseHistory,
    availableYears,
    titlesForYear,
    buildWrapped,
  } from "../lib/wrapped.js";
  import "../app.css";
  import { onMount } from "svelte";

  const MAX_FILE_BYTES = 10 * 1024 * 1024;
  const GENRE_BATCH_SIZE = 200;

  let theme = $state("classic");
  let file = $state(null);
  let year = $state(null);
  let years = $state([]);
  let cards = $state([]);
  let loading = $state(false);
  let slow = $state(false);
  let error = $state("");
  let over = $state(false);
  let input;

  const makeCanvas = (w, h) => {
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    return c;
  };

  let latest = 0;
  let lastData = null;

  let rows = [];
  const genreCache = new Map(); // title -> genres, so changing year only asks for new titles

  onMount(() => {
    warmServer(); // wake backend(render) instance
  });

  async function build(y) {
    const run = ++latest;
    error = "";
    loading = true;
    slow = false;
    const timer = setTimeout(() => (slow = true), 6000);
    try {
      const keys = titlesForYear(rows, y); // get unique title
      const missing = keys.filter((k) => !genreCache.has(k));
      try {
        for (let i = 0; i < missing.length; i += GENRE_BATCH_SIZE) {
          const batch = missing.slice(i, i + GENRE_BATCH_SIZE);
          const info = await fetchGenres(batch);
          if (run !== latest) return;
          for (const k of batch) {
            genreCache.set(k, Object.hasOwn(info, k) ? info[k] : null);
          }
        }
      } catch (e) {
        if (run !== latest) return;
        console.error(e);
        error = "Genres are unavailable right now; showing your other stats.";
      }
      const data = buildWrapped(
        rows,
        y,
        new Map(keys.map((k) => [k, genreCache.get(k)])),
      );
      year = y;
      console.log(data.genres.unmatched_titles)
      await Promise.all([
        document.fonts.load("800 100px Figtree"),
        document.fonts.load("700 40px Figtree"),
        document.fonts.load("500 40px Figtree"),
      ]).catch(() => {});
      if (run !== latest) return;
      lastData = data;
      cards = renderCards(data, makeCanvas, theme);
    } catch (e) {
      if (run === latest) error = e.message;
    } finally {
      clearTimeout(timer);
      if (run === latest) loading = false;
    }
  }

  // upload view activity file
  async function pick(f) {
    if (!f) return;
    if (f.size > MAX_FILE_BYTES) {
      error = "File is too large (max 10 MB)";
      return;
    }
    try {
      rows = parseHistory(await f.text());
    } catch (e) {
      error = e.message;
      return;
    }
    file = f;
    years = availableYears(rows).reverse();
    await build(years[0]);
  }
  const onYear = () => build(year);

  // whole-site theme
  $effect(() => {
    document.documentElement.dataset.theme = theme;
  });

  // redraw cards when the theme changes
  $effect(() => {
    const t = theme;
    if (lastData) cards = renderCards(lastData, makeCanvas, t);
  });

  function attach(node, canvas) {
    node.appendChild(canvas);
    return {
      update(next) {
        canvas.remove();
        canvas = next;
        node.appendChild(canvas);
      },
      destroy: () => canvas.remove(),
    };
  }

  function download(c, i) {
    c.canvas.toBlob((blob) => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `netflix-wrapped-${year}-${i + 1}-${c.id}.png`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    });
  }
  const downloadAll = () =>
    cards.forEach((c, i) => setTimeout(() => download(c, i), i * 300));
</script>

<main>
  <div class="seg" role="radiogroup" aria-label="Card colour theme">
    {#each [{ id: "classic", label: "Classic", color: "#E50914" }, { id: "colourblind", label: "Colour-blind friendly", color: "#E69F00" }] as opt}
      <button
        type="button"
        role="radio"
        aria-checked={theme === opt.id}
        class:active={theme === opt.id}
        onclick={() => (theme = opt.id)}
      >
        <span class="dot" style="background:{opt.color}"></span>
        {opt.label}
      </button>
    {/each}
  </div>
  <h1>My Netflix <span>Wrapped</span></h1>
  <p class="lead">
    Drop in your viewing history and get your Netflix wrapped cards.
  </p>
  <button
    type="button"
    class="drop"
    class:over
    onclick={() => input.click()}
    ondragover={(e) => {
      e.preventDefault();
      over = true;
    }}
    ondragleave={() => (over = false)}
    ondrop={(e) => {
      e.preventDefault();
      over = false;
      pick(e.dataTransfer.files[0]);
    }}
  >
    {file
      ? `Loaded: ${file.name} — drop another file to replace`
      : "Drop NetflixViewingHistory.csv here or click here to choose it"}
    <small>
      * How to get view activity: Go to Account → Edit settings → Privacy and
      data settings → Viewing activity → Download all
    </small>
  </button>
  <input
    type="file"
    accept=".csv"
    hidden
    bind:this={input}
    onchange={(e) => pick(e.target.files[0])}
  />
  <p class="privacy">
    Note: The file is sent to the backend only to look up genres. The viewing
    activity log isn’t stored; only title of movies/shows and its genre are
    cached.
  </p>

  {#if loading}
    <p class="status" role="status">
      Building your Wrapped…
      {#if slow}The server may be waking up or looking up new titles; this can
        take up to a minute.{/if}
    </p>
  {/if}
  {#if error}<p class="err" role="alert">{error}</p>{/if}

  {#if cards.length}
    <div class="bar">
      <select
        aria-label="Year"
        bind:value={year}
        onchange={onYear}
        disabled={loading}
      >
        {#each years as y}<option value={y}>{y}</option>{/each}
      </select>
      <button class="primary" onclick={downloadAll}>Download all cards</button>
    </div>
    <div class="grid">
      {#each cards as c, i (c.id)}
        <figure>
          <div class="host" use:attach={c.canvas}></div>
          <button class="primary" onclick={() => download(c, i)}>
            Download · {c.title}
          </button>
        </figure>
      {/each}
    </div>
  {/if}
  <footer class="footer">
    <p>© 2026 <a href="/">japanj</a>™. All Rights Reserved.</p>
    <p>
      This product uses the TMDB API but is not endorsed or certified by TMDB (<a
        href="https://www.themoviedb.org"
        target="_blank"
        rel="noopener noreferrer"
      >
        https://www.themoviedb.org
      </a>).
    </p>
  </footer>
</main>

<style>
  :global(:root),
  :global(:root[data-theme="classic"]) {
    --bg: #000;
    --surface: #1f1f1f;
    --surface-2: #1a1a1a;
    --text: #fff;
    --muted: #b8b8b8;
    --accent: #e50914;
    --on-accent: #fff;
  }
  :global(:root[data-theme="colourblind"]) {
    --bg: #050d14;
    --surface: #12232f;
    --surface-2: #0e1c26;
    --text: #fff;
    --muted: #b8c7d3;
    --accent: #e69f00;
    --on-accent: #000;
  }
  :global(body) {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: Figtree, system-ui, sans-serif;
    min-height: 100vh;
  }
  :global(*) {
    box-sizing: border-box;
  }
  main {
    max-width: 1000px;
    margin: 0 auto;
    padding: 48px 20px 96px;
  }
  h1 {
    font-weight: 800;
    font-size: clamp(44px, 9vw, 96px);
    line-height: 0.95;
    margin: 0 0 16px;
  }
  h1 span {
    color: var(--accent);
  }
  .lead {
    font-size: 18px;
    margin: 0 0 28px;
    color: #cfcfcf;
  }
  .drop {
    display: block;
    width: 100%;
    font: inherit;
    font-weight: 700;
    font-size: 18px;
    color: var(--text);
    background: transparent;
    border: 3px dashed var(--accent);
    border-radius: 20px;
    padding: 40px 24px;
    cursor: pointer;
  }
  .drop:hover,
  .drop.over,
  .drop:focus-visible {
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    outline: none;
  }
  small {
    display: block;
    margin-top: 10px;
    font-weight: 500;
    color: var(--muted);
  }
  .privacy {
    font-size: 14px;
    color: #8a8a8a;
    margin: 10px 0 0;
  }
  .status {
    color: #cfcfcf;
    font-weight: 700;
  }
  .err {
    color: #ff6b6b;
    font-weight: 700;
  }
  .bar {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    margin: 32px 0;
    align-items: center;
  }
  select,
  .primary {
    font: inherit;
    font-weight: 700;
    padding: 12px 18px;
    border-radius: 12px;
    border: 0;
    cursor: pointer;
  }
  select {
    background: var(--surface-2);
    color: var(--text);
    border: 1px solid #333;
  }
  .primary {
    background: var(--accent);
    color: var(--on-accent);
  }
  .primary:hover {
    filter: brightness(1.12);
  }
  button:focus-visible,
  select:focus-visible {
    outline: 3px solid #fff;
    outline-offset: 2px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 24px;
  }
  figure {
    margin: 0;
  }
  figure .primary {
    width: 100%;
    margin-top: 10px;
  }
  .host :global(canvas) {
    width: 100%;
    height: auto;
    border-radius: 18px;
    display: block;
  }
  .seg {
    display: flex; /* was inline-flex */
    width: fit-content;
    margin: 0 0 20px auto; /* auto left margin pushes it to the right */
    padding: 4px;
    gap: 4px;
    border-radius: 999px;
    background: var(--surface);
  }
  .seg button {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 16px;
    border: 0;
    border-radius: 999px;
    background: transparent;
    color: var(--muted);
    font: inherit;
    cursor: pointer;
  }
  .seg button.active {
    background: var(--text);
    color: var(--bg);
  }
  .seg button:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .dot {
    width: 12px;
    height: 12px;
    border-radius: 50%;
  }
  .footer {
    margin-top: 64px;
    text-align: center;
    font-size: 14px;
    color: var(--muted);
  }
  .footer p {
    margin: 6px 0;
  }
  .footer a {
    color: inherit;
    text-decoration: none;
  }
  .footer a:hover {
    text-decoration: underline;
  }
</style>
