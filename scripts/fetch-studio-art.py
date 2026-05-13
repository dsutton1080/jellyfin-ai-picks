#!/usr/bin/env python3
"""Fetch studio logos from TMDB and save them to ../studio-art/.

Reads STUDIO_ALLOWLIST and TMDB_TOKEN from the repo's .env file. For each
studio, searches TMDB's /search/company, picks the closest-by-name match,
fetches /company/{id}/images, and downloads the first logo to
../studio-art/<Studio Name>.png.

Run after editing STUDIO_ALLOWLIST or to refresh existing logos:
    python3 scripts/fetch-studio-art.py
"""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = REPO_ROOT / ".env"
ART_DIR = REPO_ROOT / "studio-art"
TMDB_API = "https://api.themoviedb.org/3"
TMDB_IMG = "https://image.tmdb.org/t/p/original"


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.is_file():
        return env
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def tmdb_get(path: str, token: str, **params: str) -> dict:
    qs = urllib.parse.urlencode(params)
    url = f"{TMDB_API}{path}?{qs}" if qs else f"{TMDB_API}{path}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        import json
        return json.loads(r.read())


# Hand-picked overrides for studios whose canonical TMDB entry isn't the top
# search hit (e.g. "Warner Bros. Pictures" search returns subsidiaries first).
COMPANY_ID_OVERRIDES: dict[str, int] = {
    "Warner Bros. Pictures": 174,
    "Universal Pictures": 33,
}

# Some studio names map to TMDB *networks* rather than companies. Networks
# have logos at /network/{id}.logo_path (no /images endpoint).
NETWORK_ID_OVERRIDES: dict[str, int] = {
    "Apple TV": 2552,  # TMDB network: "Apple TV+"
}


def candidate_company_ids(name: str, token: str) -> list[int]:
    """Return TMDB company ids to try, best match first."""
    if name in COMPANY_ID_OVERRIDES:
        return [COMPANY_ID_OVERRIDES[name]]

    res = tmdb_get("/search/company", token, query=name)
    candidates = res.get("results") or []
    if not candidates:
        return []

    name_lc = name.lower()
    exact = [c for c in candidates if c.get("name", "").lower() == name_lc]
    starts = [
        c for c in candidates
        if c.get("name", "").lower().startswith(name_lc) and c not in exact
    ]
    others = [c for c in candidates if c not in exact and c not in starts]
    return [c["id"] for c in (exact + starts + others)]


def fetch_logo_path(company_id: int, token: str) -> str | None:
    res = tmdb_get(f"/company/{company_id}/images", token)
    logos = res.get("logos") or []
    if not logos:
        return None
    # Prefer logos without specified language (most universal), then any
    no_lang = [l for l in logos if not l.get("iso_639_1")]
    return (no_lang or logos)[0].get("file_path")


def fetch_network_logo(network_id: int, token: str) -> str | None:
    res = tmdb_get(f"/network/{network_id}", token)
    return res.get("logo_path")


def resolve_logo(name: str, token: str) -> tuple[str, str] | None:
    """Return (source_id, logo_path) for the studio, trying companies then networks."""
    if name in NETWORK_ID_OVERRIDES:
        nid = NETWORK_ID_OVERRIDES[name]
        path = fetch_network_logo(nid, token)
        if path:
            return f"network/{nid}", path

    for cid in candidate_company_ids(name, token):
        path = fetch_logo_path(cid, token)
        if path:
            return f"company/{cid}", path
    return None


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=30) as r:
        dest.write_bytes(r.read())


def main() -> int:
    env = load_env(ENV_PATH)
    token = env.get("TMDB_TOKEN", "").strip()
    allowlist = env.get("STUDIO_ALLOWLIST", "").strip()

    if not token:
        print("ERROR: TMDB_TOKEN not set in .env", file=sys.stderr)
        return 2
    if not allowlist:
        print("ERROR: STUDIO_ALLOWLIST not set in .env", file=sys.stderr)
        return 2

    studios = [s.strip() for s in allowlist.split("|") if s.strip()]
    print(f"Fetching art for {len(studios)} studios -> {ART_DIR}")
    print()

    ok = miss = err = 0
    for name in studios:
        try:
            hit = resolve_logo(name, token)
            if hit is None:
                print(f"  - {name:<35}  no logo found in TMDB")
                miss += 1
                continue
            source, path = hit
            ext = Path(path).suffix.lower() or ".png"
            dest = ART_DIR / f"{name}{ext if ext in ('.png','.jpg','.jpeg') else '.png'}"
            download(f"{TMDB_IMG}{path}", dest)
            print(f"  - {name:<35}  {dest.name}  (tmdb {source}, {dest.stat().st_size:,} bytes)")
            ok += 1
        except urllib.error.HTTPError as e:
            print(f"  - {name:<35}  HTTP {e.code}: {e.reason}")
            err += 1
        except Exception as e:  # noqa: BLE001
            print(f"  - {name:<35}  {type(e).__name__}: {e}")
            err += 1

    print()
    print(f"Done. ok={ok}  no-art={miss}  err={err}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
