import { useCallback, useEffect, useState } from "react";
import { PickCard } from "./components/PickCard";
import { fetchPicks, regenerate, type PicksResponse } from "./lib/api";

type Status = "idle" | "loading" | "regenerating" | "error";

export default function App() {
  const [data, setData] = useState<PicksResponse | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const r = await fetchPicks();
      setData(r);
      setStatus("idle");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const onRegenerate = async () => {
    setStatus("regenerating");
    setError(null);
    try {
      await regenerate();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStatus("error");
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">AI Picks</h1>
          <p className="mt-1 text-sm text-zinc-400">
            {data
              ? `${data.picks.length} picks · generated ${new Date(data.generated_at).toLocaleString()} · ${data.model}`
              : "Personal Jellyfin recommendations with a why."}
          </p>
        </div>
        <button
          onClick={onRegenerate}
          disabled={status === "regenerating"}
          className="rounded-md bg-violet-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {status === "regenerating" ? "Regenerating…" : "Regenerate"}
        </button>
      </header>

      {error && (
        <div className="mb-6 rounded-md border border-red-900 bg-red-950/50 p-4 text-sm text-red-200">
          {error}
        </div>
      )}

      {status === "loading" && (
        <p className="text-sm text-zinc-500">Loading…</p>
      )}

      {status !== "loading" && !data && (
        <div className="rounded-lg border border-zinc-800 bg-zinc-900 p-6">
          <p className="text-sm text-zinc-300">
            No picks yet. Click <span className="font-medium">Regenerate</span> to build your first batch.
          </p>
        </div>
      )}

      {data && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6">
          {data.picks.map((p) => (
            <PickCard key={p.item_id} pick={p} />
          ))}
        </div>
      )}
    </div>
  );
}
