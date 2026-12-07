const API = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');

/** POST the CSV to the backend. `year` is optional (backend defaults to the latest year). */
export async function fetchWrapped(file, year) {
  const body = new FormData();
  body.append('file', file);
  const url = new URL(`${API}/api/wrapped`);
  if (year) url.searchParams.set('year', String(year));

  let res;
  try {
    res = await fetch(url, { method: 'POST', body });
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
