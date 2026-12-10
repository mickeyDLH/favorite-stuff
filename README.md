# Mickey's Favorite Stuff

A public site of my favorite movies, TV, music, podcasts and Duluth spots.

- **The data** lives in a Google Sheet (and my Letterboxd, for films).
- **A daily job on GitHub** reads the sheet and my Letterboxd feed, adds posters, runtimes, episode counts and streaming services from TMDB, album art from Cover Art Archive and podcast art from Apple, and saves `docs/data.json`.
- **GitHub Pages** serves the site from the `docs` folder.

Everything is free. Setup takes about 30–45 minutes, once.

---

## Setup

### 1. Make the Google Sheet (5 min)

1. In your **personal** Google Drive, click **New → File upload** and upload `Mickeys Favorite Stuff.xlsx`.
2. Open it. Click **File → Save as Google Sheets**. A new Google Sheet opens; use that one from now on (you can delete the uploaded .xlsx).
3. Click **Share**. Under **General access**, choose **Anyone with the link** and **Viewer**. Click **Done**.
4. Copy the sheet's ID from its web address. It's the long part between `/d/` and `/edit`:
   `https://docs.google.com/spreadsheets/d/`**`1AbC...xyz`**`/edit`

> Anyone with the link can view the sheet, and everything in it appears on the public site anyway. Don't put private notes in it.

### 2. Make the GitHub repository (10 min)

1. On github.com, click **+ → New repository**. Name it `favorite-stuff`, choose **Public**, leave everything else unchecked, click **Create repository**.
2. On the empty repository page, click **uploading an existing file**.
3. Unzip `favorite-stuff.zip` on your computer. Drag **everything inside** the `favorite-stuff` folder (`docs`, `build`, `data`, `config.json`, `README.md`, `NOTES-FOR-CLAUDE.md`, `workflow-update.yml`) into the upload area. Click **Commit changes**.
4. Click `config.json`, then the **pencil icon** (Edit). Replace `PASTE-YOUR-GOOGLE-SHEET-ID-HERE` with the sheet ID from step 1.4. Click **Commit changes**.

### 3. Add the daily job (3 min)

Mac and Windows hide folders that start with a dot, so the job file is created by hand:

1. In the repository, click **Add file → Create new file**.
2. In the name box, type exactly: `.github/workflows/update.yml` (typing the slashes creates the folders).
3. Open `workflow-update.yml` in the repository (or on your computer), copy all of it, and paste it into the new file.
4. Click **Commit changes**. You can then delete `workflow-update.yml` (it's only a copy).

### 4. Give the job your TMDB token (3 min)

1. On themoviedb.org: profile → **Settings → API**. Copy the long **API Read Access Token**.
2. In the repository: **Settings → Secrets and variables → Actions → New repository secret**.
3. Name: `TMDB_TOKEN`. Secret: paste the token. Click **Add secret**.

The token is stored encrypted. Only the daily job can read it; it never appears on the site.

### 5. Let the job save its work (1 min)

**Settings → Actions → General → Workflow permissions** → choose **Read and write permissions** → **Save**.

### 6. Turn on the website (1 min)

**Settings → Pages**. Under **Build and deployment**: Source **Deploy from a branch**, Branch **main**, folder **/docs**. Click **Save**.

### 7. Run it the first time (15–25 min, mostly waiting)

1. Click the **Actions** tab → **Update site** (left side) → **Run workflow** → **Run workflow**.
2. The first run looks up ~950 titles, so it takes a while. Later runs only look up new things and take a minute or two.
3. When it shows a green check, your site is at `https://YOUR-GITHUB-USERNAME.github.io/favorite-stuff/` (it can take a couple of minutes after the run).

If the run shows a red X, click it and read the last lines of the **Build the site data** step. The most common cause is the sheet's sharing setting or a typo in the sheet ID.

---

## Day to day

| To do this | Do this |
|---|---|
| Log a movie | Just log it on Letterboxd. Films you rate 3.5+ appear automatically. Add a row in the **Movies** tab only to set Heat, Weird, genre or a note. |
| Add or change TV, albums, podcasts, Duluth spots | Edit the matching tab in the sheet. |
| Add something from your phone | Use the Google Form (see below). |
| See changes right away | **Actions → Update site → Run workflow**. Otherwise the job runs every morning. |
| Fix a wrong poster or wrong movie match | Find the title on themoviedb.org, copy the number from its web address, and put it in the row's `tmdb_id` column. |
| Fix wrong album art | Put the album's MusicBrainz release-group id in `musicbrainz_id`. |
| Add a new year-end movie list | Add rows to **Lists** (list name, position, title, year) and one row to **ListInfo**. |
| Add a year of podcast stats | Add rows to **PodcastHours** (year, title, hours as h:mm). New shows also need a row in **Podcasts**. |

The sheet's **README** tab explains every column and the Heat/Weird scales.

### Phone quick-add with a Google Form (optional, 10 min)

1. In the sheet: **Tools → Create a new form**. Google links the form to the sheet and adds a responses tab.
2. Add these questions (the wording can vary; the job matches the bold words):
   - **What kind** of thing is it? (multiple choice: Movie, TV show, Album, Podcast)
   - **Title** (short answer)
   - **Year** (movies, albums) or **season** (TV) (short answer)
   - **Artist** or host (albums, podcasts) (short answer)
   - **Status** (multiple choice: Recommended, Watching now, Want to watch)
   - **Heat** (multiple choice: 1 - Mild, 2 - Medium, 3 - Spicy)
   - **Weird** (multiple choice: 1 - Mild, 2 - Medium, 3 - Spicy)
   - **Note** (paragraph)
3. Rename the new responses tab in the sheet to exactly `Quick add`.
4. Open the form's link on your phone and add it to your home screen.

Quick-adds show up after the next run. If you later add the same title to its proper tab, that row wins.

---

## Files

| Path | What it is |
|---|---|
| `docs/index.html` | The site (one page, no build step) |
| `docs/data.json` | Generated by the job; don't edit by hand |
| `build/build_site.py` | The job's script |
| `data/diary.json` | Every Letterboxd diary entry so far (the job adds new ones) |
| `data/cache/` | Saved lookups, so each title is only looked up once |
| `config.json` | Sheet ID, Letterboxd username, settings |
| `NOTES-FOR-CLAUDE.md` | Background for any AI assistant helping with this project |

Test locally without network: `pip install openpyxl` then `python build/build_site.py --local "Mickeys Favorite Stuff.xlsx" --offline`, and open `docs/index.html` with a local web server (`python -m http.server -d docs`).
