#!/usr/bin/env python
"""Song NAMES for a video mood, from real catalogs, so they are verified, varied and not the usual top picks.
Output is names + links only. No audio is downloaded and licensing is the user's call. Stdlib only, no API keys.

  S=.agents/skills/video-edit/scripts
  python3 $S/music_suggest.py tags --tag "psychedelic soul" --tag "dream pop" [--op OR] [--pop-max 30] [--count 15]
  python3 $S/music_suggest.py verify candidates.txt [--max-listeners 50000]      # lines "Artist - Title"; "-" = stdin
  python3 $S/music_suggest.py similar --artist "Khruangbin" [--count 15]         # artists similar to a reference artist

Common: --seen FILE   persistent ban list (one "Artist - Title" or "Artist" per line). Anything in it is skipped and new
                      results are appended, so repeated requests never return the same names.
        --max-per-artist N (default 1)   keeps the list varied.
        --json                           machine output only (default prints JSON anyway; table goes to stderr).

Sources: ListenBrainz (tag radio with a popularity window, artist similarity, listener counts) and MusicBrainz (existence check).
Both are free and open. MusicBrainz asks for <=1 request/s and a User-Agent; this script respects both.
Popularity = ListenBrainz distinct listeners of the ARTIST (a relative signal from ListenBrainz users, not Spotify numbers).
"""
import argparse, json, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

UA = "video-edit-music-suggest/1.0 (local agent script)"
MB = "https://musicbrainz.org/ws/2"
LB = "https://api.listenbrainz.org/1"
_last_mb = [0.0]


def http(url, data=None, mb=False, tries=4):
    """GET/POST JSON with retry on 429/503 and the MusicBrainz 1 req/s limit."""
    for i in range(tries):
        if mb:
            wait = 1.1 - (time.time() - _last_mb[0])
            if wait > 0:
                time.sleep(wait)
            _last_mb[0] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json",
                                                   **({"Content-Type": "application/json"} if data is not None else {})},
                                     data=json.dumps(data).encode() if data is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
                return json.loads(body) if body.strip() else None
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and i < tries - 1:
                time.sleep(2 * (i + 1)); continue
            if e.code in (400, 404):
                return None
            sys.exit(f"HTTP {e.code} from {url[:120]}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if i < tries - 1:
                time.sleep(2 * (i + 1)); continue
            sys.exit(f"network error calling {url[:120]} (offline?)")


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"\((feat|ft|with)[^)]*\)|\[[^\]]*\]|\s-\s(remaster|live|single|radio|mono|stereo|\d{4}).*$|\(.*?(remaster|version|mix|edit).*?\)", " ", s)
    s = s.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def tier(listeners):
    if listeners is None:
        return "unknown"
    return "deep-tail" if listeners < 2000 else "niche" if listeners < 20000 else "known" if listeners < 100000 else "mainstream"


def links(artist, title, mbid=None):
    q = urllib.parse.quote_plus(f"{artist} {title}")
    d = {"youtube": f"https://www.youtube.com/results?search_query={q}",
         "bandcamp": f"https://bandcamp.com/search?q={q}"}
    if mbid:
        d["musicbrainz"] = f"https://musicbrainz.org/recording/{mbid}"
    return d


def load_seen(path):
    if not path or not Path(path).exists():
        return set()
    s = set()
    for l in Path(path).read_text().splitlines():
        if l.strip():
            s.add(norm(l))
            s.add(norm(re.split(r"\s+[-–—]\s+", l, maxsplit=1)[0]))   # also ban the artist: variety over repeats
    return s


def save_seen(path, items):
    if not path:
        return
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        for it in items:
            f.write(f"{it['artist']} - {it['title']}\n")


def is_seen(seen, artist, title):
    return norm(f"{artist} {title}") in seen or norm(artist) in seen


def artist_listeners(artist_mbids):
    out = {}
    ids = [m for m in dict.fromkeys(artist_mbids) if m]
    for i in range(0, len(ids), 50):
        r = http(f"{LB}/popularity/artist", {"artist_mbids": ids[i:i + 50]}) or []
        for x in r:
            out[x["artist_mbid"]] = x.get("total_user_count")
    return out


def recording_meta(mbids):
    """mbid -> {title, artist, artist_mbid, tags[]} via ListenBrainz batch metadata."""
    out = {}
    ids = list(dict.fromkeys(mbids))
    for i in range(0, len(ids), 25):
        chunk = ids[i:i + 25]
        r = http(f"{LB}/metadata/recording/?recording_mbids={','.join(chunk)}&inc=artist+tag") or {}
        for k, v in r.items():
            rec, art = v.get("recording", {}), v.get("artist", {})
            tags = [t["tag"] for t in (v.get("tag", {}).get("recording") or []) + (v.get("tag", {}).get("artist") or [])
                    if not t["tag"].startswith("_")]
            amb = (art.get("artists") or [{}])[0].get("artist_mbid")
            out[k] = {"title": rec.get("name"), "artist": art.get("name"), "artist_mbid": amb,
                      "tags": list(dict.fromkeys(tags))[:6]}
    return out


def finish(items, a, label, extra=None):
    """Apply seen list, per-artist cap and --max-listeners, print, persist seen."""
    seen = load_seen(a.seen)
    per, out = {}, []
    for it in items:
        if is_seen(seen, it["artist"], it["title"]):
            continue
        if a.max_listeners and it.get("listeners") and it["listeners"] > a.max_listeners:
            continue
        if per.get(norm(it["artist"]), 0) >= a.max_per_artist:
            continue
        per[norm(it["artist"])] = per.get(norm(it["artist"]), 0) + 1
        out.append(it)
        if len(out) >= a.count:
            break
    for it in out:
        print(f"  {it['artist']} - {it['title']}   [{it.get('tier','?')}"
              f"{', ' + str(it['listeners']) + ' listeners' if it.get('listeners') else ''}]"
              f"{'  tags: ' + ', '.join(it['tags'][:4]) if it.get('tags') else ''}", file=sys.stderr)
    if not out:
        print("  nothing left after filters: loosen --max-listeners / raise --pop-max, add more tags, use --op OR, "
              "or start a fresh --seen file", file=sys.stderr)
    save_seen(a.seen, out)
    print(json.dumps({"mode": label, "count": len(out), "results": out, **(extra or {})}, indent=1, ensure_ascii=False))


def cmd_tags(a):
    p = [("operator", a.op), ("pop_begin", a.pop_min), ("pop_end", a.pop_max), ("count", 100)]
    p += [("tag", t) for t in a.tag]
    r, have = [], set()
    for _ in range(4):                      # radio returns a random sample each call: pool several draws
        for x in http(f"{LB}/lb-radio/tags?" + urllib.parse.urlencode(p)) or []:
            if x["recording_mbid"] not in have:
                have.add(x["recording_mbid"]); r.append(x)
        if len(r) >= 150:
            break
    if not r:
        sys.exit("no results: try broader/other tags, --op OR, or a wider --pop-max")
    meta = recording_meta([x["recording_mbid"] for x in r])
    pop = artist_listeners([m["artist_mbid"] for m in meta.values()])
    items = []
    for x in r:
        m = meta.get(x["recording_mbid"])
        if not m or not m["title"] or not m["artist"]:
            continue
        l = pop.get(m["artist_mbid"])
        items.append({"artist": m["artist"], "title": m["title"], "listeners": l, "tier": tier(l), "tags": m["tags"],
                      "pop_percentile": round(x.get("percent", 0), 1), "links": links(m["artist"], m["title"], x["recording_mbid"])})
    items.sort(key=lambda i: (i["listeners"] is None, i["listeners"] or 0))  # deepest tail first
    finish(items, a, "tags")


def mb_find_artist(name):
    r = http(f"{MB}/artist/?" + urllib.parse.urlencode({"query": f'artist:"{name}"', "fmt": "json", "limit": 3}), mb=True) or {}
    for x in r.get("artists", []):
        if norm(x["name"]) == norm(name) and x.get("score", 0) >= 90:
            return x["id"], x["name"]
    return None, None


def cmd_similar(a):
    mbid, nm = mb_find_artist(a.artist)
    if not mbid:
        sys.exit(f"artist not found on MusicBrainz: {a.artist}")
    # ListenBrainz Labs similarity; algorithm name changes over time, so fail clearly if it is gone.
    algo = "session_based_days_9000_session_300_contribution_5_threshold_15_limit_50_skip_30"
    r = http(f"https://labs.api.listenbrainz.org/similar-artists/json?artist_mbids={mbid}&algorithm={algo}")
    rows = r if isinstance(r, list) else []
    if not rows:
        sys.exit("similar-artists endpoint returned nothing (Labs endpoints change/are removed). Use `tags` with the "
                 "reference artist's tags instead: look the artist up on musicbrainz.org and reuse its top tags.")
    pop = artist_listeners([x.get("artist_mbid") for x in rows])
    items = [{"artist": x["name"], "title": "(pick a track)", "listeners": pop.get(x["artist_mbid"]),
              "tier": tier(pop.get(x["artist_mbid"])), "tags": [], "links": links(x["name"], "", None)}
             for x in rows if x.get("name") and x.get("artist_mbid") != mbid]
    items.sort(key=lambda i: (i["listeners"] is None, i["listeners"] or 0))
    finish(items, a, f"similar-to:{nm}")


def parse_candidates(path):
    txt = sys.stdin.read() if path == "-" else Path(path).read_text()
    try:
        j = json.loads(txt)
        return [(c["artist"], c["title"]) for c in j]
    except (json.JSONDecodeError, TypeError, KeyError):
        pass
    out = []
    for l in txt.splitlines():
        l = re.sub(r"^\s*(\d+[.)]|[-*])\s*", "", l).strip()
        m = re.split(r"\s+[-–—]\s+", l, maxsplit=1)
        if len(m) == 2 and m[0] and m[1]:
            out.append((m[0].strip(" \"'"), m[1].strip(" \"'")))
    return out


def cmd_verify(a):
    cands = parse_candidates(a.file)
    if not cands:
        sys.exit('no candidates parsed: use lines like "Artist - Title" or a JSON list of {artist,title}')
    items, bad = [], []
    for artist, title in cands:
        q = {"query": f'recording:"{title}" AND artist:"{artist}"', "fmt": "json", "limit": 8}
        r = http(f"{MB}/recording/?" + urllib.parse.urlencode(q), mb=True) or {}
        hit = None
        for x in r.get("recordings", []):
            credit = " ".join((c.get("name") or "") + (c.get("joinphrase") or "") for c in x.get("artist-credit", []))
            if x.get("score", 0) >= 90 and norm(x["title"]) == norm(title) and norm(artist) in norm(credit):
                hit = (x, x["artist-credit"][0]["artist"]["id"], credit.strip()); break
        if not hit:
            bad.append({"artist": artist, "title": title, "reason": "no exact match on MusicBrainz (may be invented, misspelled, or just unlisted)"})
            continue
        x, amb, credit = hit
        items.append({"artist": credit, "title": x["title"], "artist_mbid": amb,
                      "tags": [t["name"] for t in sorted(x.get("tags", []), key=lambda t: -t.get("count", 0))][:5],
                      "links": links(credit, x["title"], x["id"])})
    pop = artist_listeners([i["artist_mbid"] for i in items])
    for i in items:
        i["listeners"] = pop.get(i["artist_mbid"]); i["tier"] = tier(i["listeners"])
    a.count = max(a.count, len(items))
    finish(items, a, "verify", {"not_verified": bad, "checked": len(cands)})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--count", type=int, default=15)
        p.add_argument("--seen", help="persistent ban list file (appended to)")
        p.add_argument("--max-per-artist", type=int, default=1)
        p.add_argument("--max-listeners", type=int, default=0, help="drop artists with more distinct listeners than this")
    t = sub.add_parser("tags", help="tracks by tag(s) within a popularity window"); common(t)
    t.add_argument("--tag", action="append", required=True)
    t.add_argument("--op", choices=["AND", "OR"], default="OR")
    t.add_argument("--pop-min", type=int, default=0); t.add_argument("--pop-max", type=int, default=30,
                   help="popularity percentile window 0-100 (0 = least popular); default 0-30")
    t.set_defaults(fn=cmd_tags)
    s = sub.add_parser("similar", help="artists similar to a reference artist"); common(s)
    s.add_argument("--artist", required=True); s.set_defaults(fn=cmd_similar)
    v = sub.add_parser("verify", help="check candidate names exist, add popularity + links"); common(v)
    v.add_argument("file"); v.set_defaults(fn=cmd_verify)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
