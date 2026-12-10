#!/usr/bin/env python3
"""
Builds docs/data.json for Mickey's Favorite Stuff.

Inputs
  - The Google Sheet (downloaded as .xlsx through its share link), or a local .xlsx with --local
  - Letterboxd RSS feed (new diary entries since the last run)
  - data/diary.json (every diary entry so far; this script appends to it)
  - data/cache/*.json (TMDB, MusicBrainz and Apple lookups, so each title is only looked up once)

Network lookups (all optional; the build still works from the cache if any fail)
  - TMDB (needs the TMDB_TOKEN secret): posters, runtimes, episode counts, US streaming services, genres
  - MusicBrainz + Cover Art Archive: album art
  - Apple's iTunes Search API: podcast art and links, album-art fallback

Run:  python build/build_site.py            (normal, used by the GitHub workflow)
      python build/build_site.py --local my.xlsx --offline   (test without network)
"""
import datetime as dt, io, json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
ARGS = sys.argv[1:]
OFFLINE = "--offline" in ARGS
LOCAL = ARGS[ARGS.index("--local") + 1] if "--local" in ARGS else None
TOKEN = os.environ.get("TMDB_TOKEN", "").strip()
UA = CONFIG.get("user_agent", "MickeysFavoriteStuff/1.0")
TODAY = dt.date.today()
LOG = []

def log(*a):
    msg = " ".join(str(x) for x in a); LOG.append(msg); print(msg)

# ---------------------------------------------------------------- helpers
def http(url, headers=None, tries=2, pause=0.0):
    if OFFLINE: return None
    h = {"User-Agent": UA, "Accept": "application/json"}; h.update(headers or {})
    for n in range(tries):
        try:
            if pause: time.sleep(pause)
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 400): return None
            if e.code == 429: time.sleep(5 * (n + 1)); continue
            log("http error", e.code, url.split("?")[0])
        except Exception as e:
            log("network error", type(e).__name__, url.split("?")[0])
        time.sleep(2)
    return None

def jget(url, headers=None, pause=0.0):
    b = http(url, headers, pause=pause)
    try: return json.loads(b) if b else None
    except ValueError: return None

def load_json(path, default):
    try: return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError): return default

def save_json(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))

def s(v):
    """Cell value as clean text."""
    if v is None: return ""
    if isinstance(v, float) and v.is_integer(): v = int(v)
    if isinstance(v, (dt.datetime, dt.date)): return v.strftime("%Y-%m-%d")
    return str(v).strip()

def num(v):
    try: return float(s(v)) if s(v) else None
    except ValueError: return None

def intval(v):
    n = num(v); return int(n) if n is not None else None

def hours_text(v):
    """PodcastHours cell -> 'h:mm' whether typed as text, duration or day fraction."""
    if isinstance(v, dt.timedelta): mins = int(v.total_seconds() // 60)
    elif isinstance(v, dt.time): mins = v.hour * 60 + v.minute
    elif isinstance(v, dt.datetime): mins = int((v - dt.datetime(1899, 12, 30)).total_seconds() // 60)
    elif isinstance(v, (int, float)): mins = int(round(v * 24 * 60)) if v < 50 else int(v * 60)
    else:
        t = s(v)
        m = re.match(r"^(\d+):(\d{1,2})", t)
        if not m: return t
        mins = int(m.group(1)) * 60 + int(m.group(2))
    return f"{mins // 60}:{mins % 60:02d}"

def mins_of(h):
    m = re.match(r"^(\d+):(\d+)$", h or ""); return int(m.group(1)) * 60 + int(m.group(2)) if m else 0

def split_list(v): return [x.strip() for x in re.split(r"[;\n]", s(v)) if x.strip()]

def season_numbers(text):
    """'1-5, 7' -> [1,2,3,4,5,7]; 'Limited Series' -> [1]; '44 & 45' -> [44,45]."""
    t = s(text)
    if not t: return []
    if not re.search(r"\d", t): return [1]
    out = []
    for part in re.split(r"[,&]", t):
        m = re.match(r"\s*(\d+)\s*[-–]\s*(\d+)", part)
        if m: out += list(range(int(m.group(1)), int(m.group(2)) + 1)); continue
        m = re.search(r"\d+", part)
        if m: out.append(int(m.group()))
    return sorted(set(out))

def season_label(text):
    t = s(text).replace(" - ", "–").replace("-", "–")
    if not t: return None
    if not t[0].isdigit(): return t
    plural = bool(re.search(r"[,–&]", t))
    return ("Seasons " if plural else "Season ") + t

# ---------------------------------------------------------------- read the sheet
def read_sheet():
    import openpyxl
    if LOCAL:
        data = open(LOCAL, "rb").read()
    else:
        url = f"https://docs.google.com/spreadsheets/d/{CONFIG['sheet_id']}/export?format=xlsx"
        data = http(url, {"Accept": "*/*"}, tries=3)
        if not data: sys.exit("Could not download the Google Sheet. Check that sharing is 'Anyone with the link: Viewer' and sheet_id in config.json.")
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    tabs = {}
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows: continue
        head = [s(h).lower() for h in rows[0]]
        tabs[ws.title.strip()] = [dict(zip(head, r)) for r in rows[1:] if any(s(c) for c in r)]
    return tabs

# ---------------------------------------------------------------- Letterboxd RSS
NS = {"letterboxd": "https://letterboxd.com", "tmdb": "https://themoviedb.org"}

def read_rss(diary):
    user = CONFIG.get("letterboxd_user")
    raw = http(f"https://letterboxd.com/{user}/rss/", {"Accept": "application/rss+xml"}) if user else None
    if not raw: return 0
    try: root = ET.fromstring(raw)
    except ET.ParseError: log("Letterboxd feed could not be read"); return 0
    seen = {(e["date"], e["title"].lower(), str(e["year"])) for e in diary}
    added = 0
    for it in root.iter("item"):
        title = it.findtext("letterboxd:filmTitle", None, NS)
        if not title: continue  # lists and other non-film items
        year = it.findtext("letterboxd:filmYear", "", NS)
        date = it.findtext("letterboxd:watchedDate", "", NS)
        if not date: continue
        key = (date, title.lower(), str(year))
        if key in seen: continue
        rating = it.findtext("letterboxd:memberRating", "", NS)
        html = it.findtext("description", "") or ""
        paras = [re.sub(r"<[^>]+>", "", p).strip() for p in re.findall(r"<p>(.*?)</p>", html, re.S)]
        review = "\n\n".join(p for p in paras if p and not p.startswith("Watched on "))
        link = it.findtext("link", "") or ""
        diary.append(dict(date=date, title=title, year=year, rating=float(rating) if rating else None,
                          rewatch=(it.findtext("letterboxd:rewatch", "", NS) or "").lower() == "yes",
                          link=re.sub(r"/\d+/?$", "/", link), review=review or None,
                          tmdb_id=it.findtext("tmdb:movieId", None, NS)))
        seen.add(key); added += 1
    return added

# ---------------------------------------------------------------- TMDB
TMDB = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p/w342"
PROVIDER_NAMES = {"Max": "HBO Max", "Amazon Prime Video": "Prime Video", "Paramount Plus": "Paramount+",
                  "Paramount+ with Showtime": "Paramount+", "Apple TV Plus": "Apple TV", "Apple TV+": "Apple TV",
                  "Disney Plus": "Disney+", "Peacock Premium": "Peacock", "Peacock Premium Plus": "Peacock",
                  "Netflix Standard with Ads": "Netflix", "Hulu (No Ads)": "Hulu"}
GENRE_NAMES = {"Science Fiction": "Sci-fi", "Sci-Fi & Fantasy": "Sci-fi", "Action & Adventure": "Action",
               "TV Movie": "Drama", "War & Politics": "War", "Music": "Music"}
BUDGET = {"tmdb": int(CONFIG.get("max_tmdb_lookups_per_run", 2500))}

def tmdb(path, **q):
    if not TOKEN or BUDGET["tmdb"] <= 0: return None
    BUDGET["tmdb"] -= 1
    url = f"{TMDB}{path}?{urllib.parse.urlencode(q)}" if q else f"{TMDB}{path}"
    return jget(url, {"Authorization": f"Bearer {TOKEN}"}, pause=0.05)

def providers_of(details):
    us = ((details or {}).get("watch/providers") or {}).get("results", {}).get(CONFIG.get("region", "US"), {})
    names = []
    for p in us.get("flatrate", []) + us.get("free", []) + us.get("ads", []):
        n = PROVIDER_NAMES.get(p.get("provider_name"), p.get("provider_name"))
        if n and n not in names: names.append(n)
    return names[:3], us.get("link")

def fresh(entry, field, days):
    at = entry.get(field)
    return at and (TODAY - dt.date.fromisoformat(at)).days < days

def tmdb_movie(cache, title, year, tmdb_id=None):
    key = f"movie|{title.lower()}|{year}"
    e = cache.setdefault(key, {})
    if tmdb_id and str(e.get("id")) != str(tmdb_id): e.clear(); e["id"] = int(tmdb_id)
    if "id" not in e and not fresh(e, "missed", 30):
        r = tmdb("/search/movie", query=title, year=year, include_adult="false") or {}
        res = r.get("results") or []
        if not res and str(year).isdigit():
            r = tmdb("/search/movie", query=title, include_adult="false") or {}
            res = [x for x in (r.get("results") or []) if (x.get("release_date") or "")[:4] in {str(int(year) - 1), str(year), str(int(year) + 1)}]
        if res: e["id"] = res[0]["id"]
        elif r: e["missed"] = TODAY.isoformat()
    if "id" in e and (not fresh(e, "at", 7)):
        d = tmdb(f"/movie/{e['id']}", append_to_response="watch/providers")
        if d:
            e.update(poster=d.get("poster_path"), runtime=d.get("runtime"),
                     genres=[GENRE_NAMES.get(g["name"], g["name"]) for g in d.get("genres", [])][:2])
            e["providers"], e["watch_link"] = providers_of(d)
            e["at"] = TODAY.isoformat()
    return e

def tmdb_tv(cache, title, tmdb_id=None, seasons=()):
    key = f"tv|{title.lower()}"
    e = cache.setdefault(key, {})
    if tmdb_id and str(e.get("id")) != str(tmdb_id): e.clear(); e["id"] = int(tmdb_id)
    if "id" not in e and not fresh(e, "missed", 30):
        r = tmdb("/search/tv", query=re.sub(r"^The Traitors UK$", "The Traitors", title)) or {}
        res = r.get("results") or []
        if res: e["id"] = res[0]["id"]
        elif r: e["missed"] = TODAY.isoformat()
    if "id" in e and not fresh(e, "at", 7):
        d = tmdb(f"/tv/{e['id']}", append_to_response="watch/providers")
        if d:
            e.update(poster=d.get("poster_path"), genres=[GENRE_NAMES.get(g["name"], g["name"]) for g in d.get("genres", [])][:2],
                     run=d.get("episode_run_time") or [])
            e["season_eps"] = {str(x["season_number"]): x.get("episode_count") for x in d.get("seasons", []) if x.get("season_number")}
            e["providers"], e["watch_link"] = providers_of(d)
            e["at"] = TODAY.isoformat()
    rt = e.setdefault("season_runtime", {})
    for n in seasons:
        if str(n) in rt or "id" not in e: continue
        d = tmdb(f"/tv/{e['id']}/season/{n}")
        if d:
            runs = [x.get("runtime") for x in d.get("episodes", []) if x.get("runtime")]
            rt[str(n)] = [len(d.get("episodes", [])), sum(runs), round(sum(runs) / len(runs)) if runs else None]
    return e

def tv_time(e, seasons):
    eps = mins = 0; avg = []
    for n in seasons:
        r = (e.get("season_runtime") or {}).get(str(n))
        if r:
            eps += r[0]; mins += r[1] or 0
            if r[2]: avg.append(r[2])
        else:
            c = (e.get("season_eps") or {}).get(str(n))
            if c:
                eps += c; run = (e.get("run") or [0])[0] or 0; mins += c * run
                if run: avg.append(run)
    if not eps: return {}
    return dict(episodes=eps, epRuntime=round(sum(avg) / len(avg)) if avg else None, totalMins=mins or None)

# ---------------------------------------------------------------- album and podcast art
def album_art(cache, title, artist, mbid=None):
    key = f"{artist.lower()}|{title.lower()}"
    e = cache.setdefault(key, {})
    if mbid and e.get("mbid") != mbid: e.clear(); e["mbid"] = mbid
    if not e.get("mbid") and not e.get("itunes") and not fresh(e, "missed", 30) and not OFFLINE:
        clean = re.sub(r"\s*\((Soundtrack|Original[^)]*)\)", "", title)
        q = f'releasegroup:"{clean}" AND artist:"{artist.split(" & ")[0]}"'
        r = jget("https://musicbrainz.org/ws/2/release-group/?" + urllib.parse.urlencode({"query": q, "fmt": "json", "limit": 1}), pause=1.1)
        rg = (r or {}).get("release-groups") or []
        if rg and int(rg[0].get("score", 0)) >= 85: e["mbid"] = rg[0]["id"]
        else:
            r = jget("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": f"{artist} {clean}", "entity": "album", "limit": 1}), pause=0.5)
            res = (r or {}).get("results") or []
            if res and res[0].get("artworkUrl100"): e["itunes"] = res[0]["artworkUrl100"].replace("100x100", "300x300")
            elif r is not None: e["missed"] = TODAY.isoformat()
    if e.get("mbid"): return f"https://coverartarchive.org/release-group/{e['mbid']}/front-250", e.get("itunes")
    return e.get("itunes"), None

def podcast_art(cache, title):
    e = cache.setdefault(title.lower(), {})
    if not e.get("art") and not fresh(e, "missed", 30) and not OFFLINE:
        r = jget("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": title, "media": "podcast", "limit": 1}), pause=0.5)
        res = (r or {}).get("results") or []
        if res:
            e["art"] = res[0].get("artworkUrl600") or res[0].get("artworkUrl100")
            e["url"] = res[0].get("collectionViewUrl")
        elif r is not None: e["missed"] = TODAY.isoformat()
    return e

# ---------------------------------------------------------------- build
STATUS_WORDS = {"recommend": "rec", "watching": "watching", "listening": "rec", "want": "want"}

def read_quick_add(rows):
    """Rows from the Google Form tab. Column names are the form's questions, matched by keyword."""
    out = []
    for r in rows:
        f = {}
        for k, v in r.items():
            k = (k or "").lower()
            for word, field in (("what kind", "type"), ("type", "type"), ("title", "title"), ("artist", "artist"), ("host", "artist"),
                                ("year", "year"), ("season", "season"), ("status", "status"), ("heat", "heat"), ("weird", "weird"),
                                ("note", "note"), ("genre", "genre")):
                if word in k and field not in f: f[field] = s(v); break
        if not f.get("title"): continue
        t = f.get("type", "").lower()
        f["type"] = "Movie" if "movie" in t or "film" in t else "TV" if "tv" in t or "show" in t else "Album" if "album" in t or "music" in t else "Podcast" if "podcast" in t else "Movie"
        st = f.get("status", "").lower()
        f["status"] = next((v for w, v in STATUS_WORDS.items() if w in st), "rec")
        for k in ("heat", "weird"):
            m = re.search(r"[123]", f.get(k, "")) or re.search(r"mild|medium|spicy", f.get(k, "").lower())
            f[k] = (int(m.group()) if m.group().isdigit() else {"mild": 1, "medium": 2, "spicy": 3}[m.group()]) if m else None
        out.append(f)
    return out

def main():
    tabs = read_sheet()
    T = lambda name: tabs.get(name, [])
    diary_path = os.path.join(ROOT, "data", "diary.json")
    diary_doc = load_json(diary_path, {"entries": []})
    diary = diary_doc["entries"]
    added = read_rss(diary)
    log(f"Letterboxd: {added} new diary entries")
    cache_dir = os.path.join(ROOT, "data", "cache")
    tm = load_json(os.path.join(cache_dir, "tmdb.json"), {})
    alb = load_json(os.path.join(cache_dir, "albums.json"), {})
    pod = load_json(os.path.join(cache_dir, "podcasts.json"), {})
    min_rating = float(CONFIG.get("min_rating", 3.5))
    quick = read_quick_add(T(CONFIG.get("quick_add_tab", "Quick add")))
    items, lists = [], []

    # ---- movies
    fid = lambda t, y: f"f|{t.lower()}|{y}"
    latest = {}
    for e in diary:
        k = fid(e["title"], e["year"])
        if k not in latest or e["date"] >= latest[k]["date"]: latest[k] = e
    rewatched = {fid(e["title"], e["year"]) for e in diary if e.get("rewatch")}
    list_rows = {}
    for r in T("Lists"):
        list_rows.setdefault(s(r.get("list")), []).append(r)
    membership = {}
    for name, rows in list_rows.items():
        for r in rows: membership.setdefault(fid(s(r["title"]), s(r["year"])), []).append(name)
    movies = {}
    for r in T("Movies"):
        t, y = s(r.get("title")), s(r.get("year"))
        if not t: continue
        k = fid(t, y)
        lw = latest.get(k)
        movies[k] = dict(id=k, type="Movie", title=t, year=y, rating=num(r.get("my_rating")),
                         watched=max(filter(None, [s(r.get("last_watched")), lw and lw["date"]]), default=None),
                         rewatch=s(r.get("rewatched")).lower() == "yes" or k in rewatched,
                         genre=s(r.get("genre")) or None, heat=intval(r.get("heat")), weird=intval(r.get("weird")),
                         status=s(r.get("status")) or "rec", note=s(r.get("note")) or None,
                         link=s(r.get("letterboxd_url")) or (lw or {}).get("link"), linkLabel="Letterboxd",
                         tmdb_id=s(r.get("tmdb_id")) or (lw or {}).get("tmdb_id"), streams=True)
    for k, e in latest.items():  # new Letterboxd films not in the sheet yet
        if k in movies or (e.get("rating") or 0) < min_rating: continue
        movies[k] = dict(id=k, type="Movie", title=e["title"], year=str(e["year"]), rating=e.get("rating"), watched=e["date"],
                         rewatch=k in rewatched, genre=None, heat=None, weird=None, status="rec", note=e.get("review"),
                         link=e.get("link"), linkLabel="Letterboxd", tmdb_id=e.get("tmdb_id"), streams=True)
    for q in [q for q in quick if q["type"] == "Movie"]:
        k = fid(q["title"], q.get("year", ""))
        if k in movies: continue
        movies[k] = dict(id=k, type="Movie", title=q["title"], year=q.get("year", ""), rating=None, watched=None, rewatch=False,
                         genre=q.get("genre") or None, heat=q["heat"], weird=q["weird"], status=q["status"] if q["status"] != "watching" else "rec",
                         note=q.get("note") or None, link=None, linkLabel="Letterboxd", tmdb_id=None, streams=True)
    for k, m in movies.items():
        m["lists"] = membership.get(k, [])
        c = tmdb_movie(tm, m["title"], m["year"], m.pop("tmdb_id", None))
        if c.get("poster"): m["img"] = IMG + c["poster"]
        if c.get("runtime"): m["runtime"] = c["runtime"]
        if c.get("providers"): m["providers"] = c["providers"]
        if not m["genre"] and c.get("genres"): m["genre"] = ", ".join(c["genres"])
        items.append(m)
    feed = [dict(id=fid(e["title"], e["year"]), date=e["date"], rating=e.get("rating"), rewatch=bool(e.get("rewatch")))
            for e in diary if (e.get("rating") or 0) >= min_rating and fid(e["title"], e["year"]) in movies]
    feed.sort(key=lambda x: x["date"], reverse=True)
    info = sorted(T("ListInfo"), key=lambda r: num(r.get("order")) or 99)
    for r in info:
        name = s(r.get("list"))
        rows = sorted(list_rows.get(name, []), key=lambda x: num(x.get("position")) or 999)
        lists.append(dict(id=re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), label=name, kind="film", desc=s(r.get("description")),
                          items=[dict(pos=intval(x.get("position")), k=fid(s(x["title"]), s(x["year"]))[2:]) for x in rows]))

    # ---- TV
    tv_years = {}
    tv_rows = list(T("TV"))
    have = {s(r.get("title")).lower() for r in tv_rows}
    for q in quick:
        if q["type"] == "TV" and q["title"].lower() not in have:
            season = q.get("season") or q.get("year") or ""
            tv_rows.append({"title": q["title"], "status": q["status"], "seasons_liked": season if q["status"] == "rec" else "",
                            "watching_season": season if q["status"] == "watching" else "", "want_season": season if q["status"] == "want" else "",
                            "year_lists": "", "genre": q.get("genre"), "heat": q["heat"], "weird": q["weird"], "note": q.get("note")})
    for r in tv_rows:
        t = s(r.get("title"))
        if not t: continue
        status = s(r.get("status")) or "rec"
        liked, watching, want = s(r.get("seasons_liked")), s(r.get("watching_season")), s(r.get("want_season"))
        years = split_list(r.get("year_lists"))
        it = dict(id="t|" + t, type="TV", title=t, year=max(years) if years else str(TODAY.year), rating=None,
                  genre=s(r.get("genre")) or None, heat=intval(r.get("heat")), weird=intval(r.get("weird")), status=status,
                  platform=s(r.get("where_i_watched")) or None, note=s(r.get("note")) or None, streams=True,
                  season=season_label(liked), wantSeason=want or None,
                  catchSeason=watching if status == "watching" else None,
                  alsoWatching=watching if status == "rec" and watching else None,
                  lists=[f"{y} TV" for y in years])
        span = season_numbers(liked) if status == "rec" else season_numbers(want or watching)
        c = tmdb_tv(tm, t, s(r.get("tmdb_id")) or None, span)
        if not span and status != "rec": span = sorted(int(x) for x in (c.get("season_eps") or {}))
        if c.get("poster"): it["img"] = IMG + c["poster"]
        if c.get("providers"): it["providers"] = c["providers"]
        if not it["genre"] and c.get("genres"): it["genre"] = ", ".join(c["genres"])
        it.update(tv_time(c, span))
        items.append(it)
        for y in years: tv_years.setdefault(y, []).append(it["id"])
    for y in sorted(tv_years, reverse=True):
        lists.append(dict(id=f"tv-{y}", label=f"{y} TV", kind="tv", desc="Good shows I watched that year, A to Z.", items=[dict(id=i) for i in sorted(tv_years[y], key=lambda x: re.sub(r"^t\|(the |a )?", "", x.lower()))]))

    # ---- music
    years = set()
    album_rows = list(T("Albums"))
    have = {(s(r.get("title")).lower(), s(r.get("artist")).lower()) for r in album_rows}
    for q in quick:
        if q["type"] == "Album" and (q["title"].lower(), q.get("artist", "").lower()) not in have:
            album_rows.append({"year": q.get("year") or str(TODAY.year), "title": q["title"], "artist": q.get("artist", ""),
                               "genre": q.get("genre"), "note": q.get("note")})
    for r in album_rows:
        y, t, a = s(r.get("year")), s(r.get("title")), s(r.get("artist"))
        if not t: continue
        years.add(y)
        it = dict(id=f"m|{y}|{t}", type="Album", title=t, artist=a, year=y, rating=None, genre=s(r.get("genre")) or None,
                  heat=None, weird=None, status="rec", note=s(r.get("note")) or None, lists=[f"{y} music"], listen=f"{a} {t}")
        img, fallback = album_art(alb, t, a, s(r.get("musicbrainz_id")) or None)
        if img: it["img"] = img
        if fallback: it["img2"] = fallback
        items.append(it)
    pl = {s(r.get("year")): r for r in T("MusicPlaylists")}
    songs = {}
    for r in T("Songs"): songs.setdefault(s(r.get("year")), []).append([s(r.get("song")), s(r.get("artist"))])
    for y in sorted(years | set(pl), reverse=True):
        p = pl.get(y, {})
        hl = s(p.get("highlights_apple")) or s(p.get("highlights_spotify"))
        lists.append(dict(id=f"music-{y}", label=f"{y} music", kind="music", faves=s(p.get("albums_playlist")) or None,
                          apple=s(p.get("highlights_apple")) or None, spotify=s(p.get("highlights_spotify")) or None,
                          desc="My favorite albums of the year" + (", plus my highlights playlist of standout songs." if hl else "."),
                          items=[dict(id=i["id"]) for i in items if i["type"] == "Album" and i["year"] == y], songs=songs.get(y, [])))

    # ---- podcasts
    hours = {}
    for r in T("PodcastHours"):
        y, t = s(r.get("year")), s(r.get("title"))
        if t: hours.setdefault(y, {})[t] = hours.setdefault(y, {}).get(t, 0) + mins_of(hours_text(r.get("hours")))
    pods = {}
    pod_rows = list(T("Podcasts"))
    have = {s(r.get("title")).lower() for r in pod_rows}
    for q in quick:
        if q["type"] == "Podcast" and q["title"].lower() not in have:
            pod_rows.append({"title": q["title"], "host": q.get("artist"), "topic": q.get("genre"), "note": q.get("note")})
    for r in pod_rows:
        t = s(r.get("title"))
        if not t: continue
        c = podcast_art(pod, t)
        it = dict(id="p|" + t, type="Podcast", title=t, artist=s(r.get("host")) or None, genre=s(r.get("topic")) or None,
                  rating=None, heat=None, weird=None, status="rec", note=s(r.get("note")) or None, pod=t,
                  podUrl=s(r.get("apple_url")) or c.get("url"),
                  lists=[f"{y} podcasts" for y in sorted(hours, reverse=True) if t in hours[y]])
        it["year"] = max([y for y in hours if t in hours[y]] or [str(TODAY.year)])
        if c.get("art"): it["img"] = c["art"]
        pods[t] = it; items.append(it)
    for y in sorted(hours, reverse=True):
        ranked = sorted(hours[y].items(), key=lambda kv: -kv[1])
        lists.append(dict(id=f"pod-{y}", label=f"{y} podcasts", kind="pod",
                          desc="My most-listened shows of the year in Overcast, ranked by listening time (hours:minutes).",
                          items=[dict(pos=n, id="p|" + t, hours=f"{m // 60}:{m % 60:02d}") for n, (t, m) in enumerate(ranked, 1) if t in pods]))

    # ---- Duluth
    areas = sorted(T("DuluthAreas"), key=lambda r: num(r.get("order")) or 99)
    places = [dict(name=s(r.get("name")), hoods=split_list(r.get("neighborhoods")), cat=s(r.get("category")) or "Things to do",
                   note=s(r.get("note")), url=s(r.get("url")) or None, tags=split_list(r.get("tags")),
                   tried=s(r.get("tried")).lower() != "no", sub=s(r.get("location_note")) or None)
              for r in T("Duluth") if s(r.get("name"))]
    duluth = dict(updated=CONFIG.get("duluth_updated", ""), intros={s(r["area"]): s(r.get("intro")) for r in areas if s(r.get("intro"))},
                  hoods=[s(r["area"]) for r in areas], places=places)

    out = dict(built=TODAY.isoformat(), items=items, feed=feed, lists=lists, duluth=duluth)
    save_json(os.path.join(ROOT, "docs", "data.json"), out)
    save_json(diary_path, dict(updated=TODAY.isoformat(), entries=diary), indent=0)
    for name, obj in (("tmdb.json", tm), ("albums.json", alb), ("podcasts.json", pod)):
        save_json(os.path.join(cache_dir, name), obj, indent=0)
    n = lambda t: sum(1 for i in items if i["type"] == t)
    log(f"Built: {n('Movie')} movies, {n('TV')} shows, {n('Album')} albums, {n('Podcast')} podcasts, {len(places)} Duluth spots, "
        f"{sum(1 for i in items if i.get('img'))} with art, TMDB calls left {BUDGET['tmdb']}")
    if not TOKEN: log("TMDB_TOKEN not set: posters, runtimes and streaming info were skipped.")

if __name__ == "__main__":
    main()
