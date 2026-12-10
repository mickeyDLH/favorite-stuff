# Notes for Claude (or any assistant) helping with this project

Mickey built this site with Claude in December 2026. These notes carry over the decisions from that conversation so you don't have to rediscover them. Read README.md for setup and day-to-day use.

## What the site is
A public, shareable catalog of Mickey's favorite media and Duluth recommendations, organized like a diary.
Tabs on the page: **Picks** (filterable cards), **Diary** (Letterboxd watches, newest first), **Year-end lists** (Movies, TV, Music, Podcasts), **Duluth** (spots by neighborhood, west to east).

## How Mickey likes to work
- Ask clarifying questions before starting anything big.
- He narrates changes in plain language ("move X to watching now", "add Y to want to watch"). Make the change in the Google Sheet (or tell him exactly which cells to change if you can't edit it), then run the workflow.
- When a title is new or recent, look it up before stating facts (season numbers, service, dates).
- His own wording in notes stays as he wrote it.

## Where things live
- **Google Sheet** (personal account): every hand-entered fact. Tab and column meanings are in the sheet's README tab and in `build/build_site.py` (`main()` reads each tab).
- **Letterboxd** (`mickeypearson`): films. Films rated **3.5+** are included. The daily job appends new diary entries from the RSS feed to `data/diary.json`; the Movies tab adds Heat/Weird/genre/notes and wins over Letterboxd.
- **GitHub repo**: site in `docs/`, job in `build/build_site.py`, run by `.github/workflows/update.yml` daily and on demand.
- **TMDB** (token in the repo secret `TMDB_TOKEN`): posters, movie runtimes, TV episode counts and lengths, US streaming services, and genres for films that don't have one in the sheet.

## The two spice scales (Mickey's idea; keep them)
- **Heat**: content intensity (violence, sex, disturbing material). 1 Mild, 2 Medium, 3 Spicy.
- **Weird**: how niche, slow or acquired-taste. 1 Mild, 2 Medium, 3 Spicy.
Visitors pick a tolerance for each; unrated titles are hidden when a limit is set. Most Heat/Weird values so far are **Claude's first guesses** (featured films, all TV). Mickey may correct them.

## Rules and decisions already made
- **Year-end movie lists follow release year** (critical-consensus style). Late discoveries and rewatches show in the Diary instead. Lists: 25 for '25 (2000–2024 releases, one film per filmmaker, The Big Picture's rules) and Faves 2019–2026, from Letterboxd.
- **TV**: one card per show. `seasons_liked` = seasons he recommends; `year_lists` = which year-end TV lists it's on. A recommended show can also have `watching_season` (e.g. Slow Horses 6, Survivor 51) so it appears under Watching now too. Liked every season of Slow Horses.
- **TV without a year list yet**: Shogun, Say Nothing, Andor (S1–2), The Rehearsal (S1–2), The Dropout, Bad Sisters (S1–2). Ask Mickey which year if it comes up.
- **"$1 Million Secret"** = Netflix's *Million Dollar Secret*; **"The Pit"** = *The Pitt*; **"Traders UK"** = *The Traitors UK* (Peacock). TMDB may match The Traitors UK to the US show; pin `tmdb_id` if so.
- **The Agency** was mislabeled Reality Competition in his old doc; it's an espionage thriller (Paramount+).
- **The Last of Us** "Season 2" sits under 2023 TV in his old doc (season 2 aired 2025). Left as he had it; flagged, not resolved.
- **Podcasts**: ranked per year by Overcast listening time (`PodcastHours`). **Blank Check** = main feed + Special Features combined. **Morally Corrupt** hours belong to **The Pod Has Spoken** (The Ringer shared the feed until 2025). Already combined in the sheet.
- **2025 podcasts**: the main Blank Check feed's 2025 hours were never captured (likely a row missing between Hard Fork and On the Media in his screenshots). Topics still unknown for Overinvested and Pop Mom.
- **Music**: favorite albums per year from his Apple Music "faves" playlists (2011, 2012, 2018–2025; 2012 playlist has one song per album). 2022–2024 also have "Highlights" song playlists (Songs tab). Single songs and stray tracks in the faves playlists were left out. Album genres for 2022–2024 are his; **all other album genres are Claude's guesses**.
- A Letterboxd movie titled "The Dropout" also appears as a movie card; Mickey hasn't said whether that's really the Hulu series.
- Domain name: decide later (site lives at the free github.io address for now).

## Design
Dark lake-blue header with a subtle mid-century tile pattern (Mickey removed an earlier lift-bridge drawing; don't bring illustrations back). Fonts: Archivo (condensed, display) + Public Sans. Heat is red, Weird is violet.

## Credits that must stay on the site
TMDB attribution ("This product uses the TMDB API but is not endorsed or certified by TMDB."), JustWatch for streaming data, Cover Art Archive for album art. They're in the page footer.

## Ideas not built yet
- Board games and video games sections (same card format; BoardGameGeek links).
- Duluth map.
- A custom domain.
