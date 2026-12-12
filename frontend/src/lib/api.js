const API = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');

/** Sends unique titles only (no dates). Returns { [title]: { genres: [...] } | null }. */
export async function fetchGenres(titles) {
  let res;
  try {
    res = await fetch(`${API}/api/genres`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ titles }),
    });
  } catch {
    throw new Error('Could not reach the server. Is the backend running?');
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