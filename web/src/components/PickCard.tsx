import { jellyfinWebUrl, posterUrl, type Pick } from "../lib/api";

export function PickCard({ pick }: { pick: Pick }) {
  const isStretch = pick.category === "stretch_pick";
  return (
    <a
      href={jellyfinWebUrl(pick.item_id)}
      target="_blank"
      rel="noreferrer"
      className="group flex flex-col overflow-hidden rounded-lg bg-zinc-900 ring-1 ring-zinc-800 transition hover:ring-zinc-600"
    >
      <div className="relative aspect-[2/3] bg-zinc-800">
        <img
          src={posterUrl(pick.item_id)}
          alt={pick.title}
          loading="lazy"
          className="h-full w-full object-cover"
          onError={(e) => ((e.target as HTMLImageElement).style.opacity = "0")}
        />
        <span
          className={
            "absolute right-2 top-2 rounded px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide " +
            (isStretch
              ? "bg-violet-600/90 text-white"
              : "bg-emerald-600/90 text-white")
          }
        >
          {isStretch ? "stretch" : "safe bet"}
        </span>
      </div>
      <div className="flex flex-1 flex-col gap-2 p-3">
        <div>
          <h3 className="text-sm font-semibold leading-tight text-zinc-100 line-clamp-2">
            {pick.title}
          </h3>
          <p className="mt-0.5 text-xs text-zinc-500">
            {pick.year ?? "—"}
            {pick.runtime_minutes ? ` · ${pick.runtime_minutes}m` : ""}
            {pick.genres.length ? ` · ${pick.genres.slice(0, 2).join(", ")}` : ""}
          </p>
        </div>
        <p className="text-xs leading-relaxed text-zinc-300 line-clamp-4">
          {pick.reason}
        </p>
      </div>
    </a>
  );
}
