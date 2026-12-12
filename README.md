# Fanpage

A calm little website for collecting YouTube performances, organized into
"album" folders — one per singer or band. Visitors just browse and can
autoplay a whole album; you add, edit, and arrange everything through
**admin mode**.

Everything (folders, YouTube links, and cover images) is stored in a **SQL
database**, so the site works on free hosting where the server's disk is wiped
on every redeploy.

- **Local dev:** SQLite, automatically created at `data/fanpage.db`.
- **Production:** any Postgres (a free Neon database is perfect).

---

## Part 1 — Run and test locally

Requires Python 3.10+.

```bash
# 1. Create an isolated environment
python3 -m venv .venv

# 2. Install dependencies
.venv/bin/pip install -r requirements.txt

# 3. Start the app (uses SQLite automatically)
.venv/bin/python app.py
```

Open http://localhost:3000. The admin password is `default` (from `.env`).

To test the flow:

1. Click the **gear** (top-right) → **Admin mode** → enter `default`.
2. **New folder** → give it a name and a cover image → **Create**.
3. Open the folder → **Add video** → paste a YouTube link → **Add**.
4. Refresh the browser — your data is still there. Stop the server
   (Ctrl-C), start it again, refresh — still there. That proves the database
   is doing its job.
5. Gear → **Visitor** to leave admin mode and view it like a normal visitor.

Local data lives in `data/fanpage.db`. Delete that file for a clean slate.

> Want to test against Postgres locally before deploying? Set
> `DATABASE_URL=postgresql://user:pass@localhost:5432/fanpage` in `.env` and
> run `app.py` the same way. Everything else is identical.

---

## Part 2 — Deploy for free

The free recipe is **Render** (runs the app) + **Neon** (stores the data).
Both are free and, unlike most free tiers, keep your data.

### Step 1 — Create a free Postgres database (Neon)

1. Sign up at https://neon.tech (free, no card).
2. Create a project. Copy the **connection string** — it looks like:
   `postgresql://user:password@ep-xxx.region.aws.neon.tech/neondb?sslmode=require`
3. Keep it handy; that's your `DATABASE_URL`.

### Step 2 — Push this project to GitHub

```bash
git init
git add .
git commit -m "Fanpage"
# create an empty repo on github.com, then:
git remote add origin https://github.com/YOURNAME/fanpage.git
git push -u origin main
```

`.env`, the local `data/*.db`, and the virtualenv are git-ignored, so no
secrets are pushed.

### Step 3 — Deploy on Render

1. Sign up at https://render.com with your GitHub account.
2. **New +** → **Blueprint** → pick the `fanpage` repo. Render reads
   `render.yaml` and configures everything (free plan, `gunicorn app:app`).
   (Or **New +** → **Web Service** and set Build = `pip install -r requirements.txt`,
   Start = `gunicorn app:app`, Instance type = **Free**.)
3. Add the **environment variables** Render asks for:
   - `DATABASE_URL` = the Neon connection string from Step 1.
   - `ADMIN_PASSWORD` = your own long random secret (do **not** leave it
     `default`). Generate one with `openssl rand -base64 32`.
4. Click **Deploy**. When it finishes you get a URL like
   `https://fanpage.onrender.com`.

### Step 4 — First login on your live site

Open the URL → gear → **Admin mode** → enter the `ADMIN_PASSWORD` you set in
Step 3. Add folders/images/videos — they're written to Neon and survive every
future redeploy and restart.

### Good to know about the free tier

- Render's free web service **sleeps after 15 minutes** of no traffic, so the
  first visit afterwards takes ~30–60s to wake. Later clicks are fast.
- Neon's free database **persists** (it doesn't expire like Render's own free
  Postgres, which is deleted after 30 days — that's why we use Neon).
- HTTPS is automatic.
- Keep the free DB sizes in mind: Neon's free tier is 0.5 GB. Images are
  stored in the database, so upload reasonably sized covers.

---

## Where do I add things?

You never edit files by hand. In the browser:

- **Gear → Admin mode** → enter the password.
- **New folder** (landing page) — name + cover image (upload a file or paste
  an image URL). One folder per singer/band.
- **Add video** (inside a folder) — paste the **YouTube link**
  (e.g. `https://youtu.be/AbCdEfGh123`) **or YouTube's own `<iframe>` embed
  code** (Share → Embed → Copy) — either works. The app parses either input,
  auto-fetches the video's real title, and embeds the player.
- **Autoplay** — press the round play button on an album card (or
  **Autoplay album** inside a folder) to play every embeddable video in that
  album from start to finish. Each video advances to the next automatically
  when it ends.
- **Reorder videos** — while admin mode is on, drag videos by the grip handle
  to arrange them in any order. The new order is saved automatically and is
  what visitors (and autoplay) use.
- **Edit / delete** buttons appear on each folder and video while admin mode
  is on.

If the video's owner disabled embedding, YouTube refuses to play it in any
iframed player on *any* website (it shows "Video unavailable" even on
youtube.com) — there's no workaround, but a different upload of the same song
usually works.

Admin mode lasts only for the browser tab where you unlocked it.

## Health and rate limits

`GET /health` runs a small database query and returns `{"status":"ok"}` with
HTTP 200. If the database is unavailable it returns `{"status":"error"}` with
HTTP 503, without exposing connection details. It requires no admin key, is
never cached, and is configured as Render's health check in `render.yaml`.

```bash
curl -i http://localhost:3000/health
.venv/bin/python -m unittest discover -s tests -v
```

API requests share a limit of **120 requests per minute per client IP** across
all API routes and HTTP methods. `POST /api/admin/verify` also allows only
**5 attempts per minute per IP**, counting both successful and failed attempts.
Exceeding either limit returns HTTP 429 with a JSON `error` and a `Retry-After`
header in seconds. API responses include `X-RateLimit-*` headers. The HTML page,
static files, cover images, and `/health` are exempt.

Set `RATELIMIT_APPLICATION` and `RATELIMIT_ADMIN_VERIFY` in the environment or
`.env` to change these limits (for example, `60 per minute`).
`RATELIMIT_STORAGE_URI` defaults to `memory://`: counters are local to each
process and reset on restart. For production with multiple workers or instances,
set it to a shared `redis://` or `rediss://` URL; Redis support is included in
the dependencies. These options use [Flask-Limiter's configuration](https://flask-limiter.readthedocs.io/en/stable/configuration.html).

When hosting behind reverse proxies, set `TRUSTED_PROXY_HOPS` to the number of
trusted proxies that append `X-Forwarded-For`, and ensure clients cannot bypass
those proxies to access the app directly. For example, use `1` for one trusted
reverse proxy. The default `0` uses the direct connection's IP and ignores
forwarded IP headers. This follows [Werkzeug's proxy configuration](https://werkzeug.palletsprojects.com/en/stable/middleware/proxy_fix/).

## The album theme

The site uses a dark, cinematic look. When a folder opens, the page theme
(background glow, buttons, accents) is derived automatically from the **most
prominent, eye-catching colour** in that folder's cover image, computed in the
browser. You can also pin an exact colour when creating or editing a folder.
The same accent carries into the autoplay player.

## The admin password (a secret)

The password is treated like an API key:

- Locally it lives in `.env` (git-ignored).
- In production it's set in the host's environment/secret panel (Render's
  Environment tab).
- It is never sent to visitors' browsers. Only a successful unlock plus the
  password (sent as an `x-admin-key` request header) can change data, and it's
  compared in constant time.
- Always serve over HTTPS so the header is encrypted (Render does this
  automatically).

## Project layout

```
app.py                entry point → `fanpage.create_app()` (gunicorn app:app)
fanpage/
  __init__.py         application factory + blueprint registration
  config.py           settings from environment / .env
  extensions.py       shared Flask extensions (SQLAlchemy + rate limiter)
  health.py           /health database readiness check
  models.py           Folder, Image, Video tables
  security.py         admin password check (x-admin-key header)
  youtube.py          link parsing + embeddability/title probing
  images.py           cover-image intake (upload / URL → DB)
  views.py            HTML shell + serving cover images from the DB
  errors.py           JSON error handlers
  api/
    admin.py          /api/admin/verify
    folders.py        /api/folders (create, list, edit, delete)
    videos.py         /api/folders/<id>/videos (add, edit, reorder, delete)
public/
  index.html          the app shell
  css/styles.css      dark theme, responsive layout, autoplay player
  js/app.js           screens, forms, admin mode + drag-to-reorder
  js/player.js        album autoplay queue (YouTube IFrame Player API)
  js/color.js         cover-image → page palette
  js/api.js           fetch wrapper
data/                 local SQLite database (dev only)
requirements.txt      Python dependencies
Procfile              start command (gunicorn app:app)
render.yaml           Render blueprint for one-click deploy
tests/                health, rate-limit, and video-order integration tests
```
