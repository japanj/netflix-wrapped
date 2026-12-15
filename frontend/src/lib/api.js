const API = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');
const REQUEST_TIMEOUT_MS = 45_000;
const RETRY_DELAY_MS = 1_500;
const RETRYABLE_STATUS = new Set([502, 503, 504]);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function postGenresOnce(titles) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(`${API}/api/genres`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ titles }),
      signal: ctrl.signal,
    });
  } finally {
    clearTimeout(timer);
  }
}

/** Sends unique titles only (no dates). Returns { [title]: { genres: [...] } | null }. */
export async function fetchGenres(titles) {
  let res;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      res = await postGenresOnce(titles);
    } catch (err) {
      if (attempt === 0) {
        await sleep(RETRY_DELAY_MS);
        continue;
      }
      if (err?.name === 'AbortError') {
        throw new Error('Request timed out. The server may still be waking up — please try again.');
      }
      throw new Error('Could not reach the server. Is the backend running?');
    }
    if (RETRYABLE_STATUS.has(res.status) && attempt === 0) {
      await sleep(RETRY_DELAY_MS);
      continue;
    }
    break;
  }

  if (!res.ok) {
    let detail;
    try {
      detail = (await res.json()).detail;
    } catch {}
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${res.status})`);
  }
  return res.json();
}

/** Fire-and-forget ping to wake up a sleeping Render free instance. */
export function warmServer() {
  fetch(`${API}/api/health`).catch(() => {});
}