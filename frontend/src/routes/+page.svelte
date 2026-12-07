<script>
  import "@fontsource/figtree/500.css";
  import "@fontsource/figtree/700.css";
  import "@fontsource/figtree/800.css";
  import { fetchWrapped } from "../lib/api.js";
  import { renderCards } from "../lib/cards.js";
  import "../app.css";
  import {
    Footer,
    FooterBrand,
    FooterCopyright,
    FooterIcon,
    FooterLink,
    FooterLinkGroup,
  } from "flowbite-svelte";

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

  async function load(f, y) {
    error = "";
    loading = true;
    slow = false;
    const timer = setTimeout(() => (slow = true), 4000); // free hosts can take ~1 min to wake up
    try {
      const data = await fetchWrapped(f, y);
      file = f;
      year = data.year;
      years = [...data.available_years].reverse();
      await Promise.all([
        document.fonts.load("800 100px Figtree"),
        document.fonts.load("700 40px Figtree"),
        document.fonts.load("500 40px Figtree"),
      ]).catch(() => {});
      cards = renderCards(data, makeCanvas);
    } catch (e) {
      error = e.message;
    } finally {
      clearTimeout(timer);
      loading = false;
    }
  }

  const pick = (f) => f && load(f, null);
  const onYear = () => load(file, year);

  function attach(node, canvas) {
    node.appendChild(canvas);
    return { destroy: () => canvas.remove() };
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
    <small>* How to get view activity: Go to Account → Edit settings → Privacy and data settings → Viewing activity → Download all</small>
  </button>
  <input
    type="file"
    accept=".csv"
    hidden
    bind:this={input}
    onchange={(e) => pick(e.target.files[0])}
  />
  <p class="privacy">
    Note: The file is sent to the backend only to look up genres. The viewing activitty log isn’t stored;
    only title of movies/shows and its genre are cached.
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
      {#each cards as c, i (c.id + year)}
        <figure>
          <div class="host" use:attach={c.canvas}></div>
          <button class="primary" onclick={() => download(c, i)}>
            Download · {c.title}
          </button>
        </figure>
      {/each}
    </div>
  {/if}
  <Footer
    class="absolute start-0 bottom-0 z-20 w-full bg-black flex justify-center"
  >
    <div class="w-full flex flex-col justify-center items-center text-sm font-normal text-white-500">
      <FooterCopyright class="text-white" href="/" by="japanj" year={2026} />
      <p>This website uses the genre data from TMDB (<a href="https://www.themoviedb.org" class="hover:underline">https://www.themoviedb.org</a>).</p>
    </div>
  </Footer>
</main>

<style>
  :global(body) {
    margin: 0;
    background: #000;
    color: #fff;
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
    color: #e50914;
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
    color: #fff;
    background: transparent;
    border: 3px dashed #e50914;
    border-radius: 20px;
    padding: 40px 24px;
    cursor: pointer;
  }
  .drop:hover,
  .drop.over,
  .drop:focus-visible {
    background: rgba(229, 9, 20, 0.12);
    outline: none;
  }
  small {
    display: block;
    margin-top: 10px;
    font-weight: 500;
    color: #b8b8b8;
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
    background: #1a1a1a;
    color: #fff;
    border: 1px solid #333;
  }
  .primary {
    background: #e50914;
    color: #fff;
  }
  .primary:hover {
    background: #f6121d;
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
</style>
