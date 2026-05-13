// Default to the host that served this page (works locally and on Coolify
// even when you swap domains). Override with VITE_API_BASE_URL at build time
// for cross-origin deploys (e.g. aipicks-api.dsutton.dev).
// Empty-string env vars (from unset .env entries) should also fall through to
// the runtime default — `??` would treat "" as a real value.
const ENV_API_BASE = import.meta.env.VITE_API_BASE_URL;
const ENV_JELLYFIN = import.meta.env.VITE_JELLYFIN_WEB_URL;

function sameHost(port: number): string {
  if (typeof window === "undefined") return `http://localhost:${port}`;
  return `${window.location.protocol}//${window.location.hostname}:${port}`;
}

const API_BASE =
  ENV_API_BASE && ENV_API_BASE.length > 0 ? ENV_API_BASE : sameHost(8420);

const JELLYFIN_BASE =
  ENV_JELLYFIN && ENV_JELLYFIN.length > 0 ? ENV_JELLYFIN : sameHost(8096);

export function posterUrl(itemId: string): string {
  return `${JELLYFIN_BASE}/Items/${itemId}/Images/Primary?maxHeight=600`;
}

export function jellyfinWebUrl(itemId: string): string {
  return `${JELLYFIN_BASE}/web/index.html#!/details?id=${itemId}`;
}

export type Pick = {
  item_id: string;
  title: string;
  year: number | null;
  type: string;
  overview: string;
  genres: string[];
  runtime_minutes: number | null;
  confidence: number;
  category: "safe_bet" | "stretch_pick";
  reason: string;
};

export type PicksResponse = {
  batch_id: number;
  generated_at: string;
  model: string;
  picks: Pick[];
};

export async function fetchPicks(): Promise<PicksResponse | null> {
  const r = await fetch(`${API_BASE}/picks`);
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`GET /picks failed: ${r.status}`);
  return r.json();
}

export async function regenerate(): Promise<void> {
  const r = await fetch(`${API_BASE}/regenerate`, { method: "POST" });
  if (!r.ok) {
    const txt = await r.text();
    throw new Error(`POST /regenerate failed: ${r.status} ${txt}`);
  }
}
