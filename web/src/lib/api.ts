const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8420";

export type Pick = {
  item_id: string;
  title: string;
  year: number | null;
  type: string;
  overview: string;
  genres: string[];
  runtime_minutes: number | null;
  poster_url: string;
  jellyfin_web_url: string;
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
