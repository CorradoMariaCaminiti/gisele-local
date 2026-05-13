# Deployment guide

End-to-end: from the current folder on your laptop to a live URL on your custom domain. Three parts:

1. **Push to GitHub** (10 min)
2. **Deploy backend to Replit + custom domain** (20 min)
3. **Enable GitHub Pages landing page** (5 min, optional)

Total: about half an hour.

---

## Part 1. Push to GitHub

### Prerequisites

- A GitHub account.
- Git installed locally. Check with `git --version`. If missing, install from [git-scm.com](https://git-scm.com/).
- A GitHub Personal Access Token (PAT) or SSH key set up. Easiest: HTTPS + PAT.

### Step 1.1 — Create the GitHub repo

Go to [github.com/new](https://github.com/new):

- **Repository name:** `gisele-local`
- **Description:** `Open-source low-voltage electricity network design. Routes feeders, sizes conductors, runs power flow.`
- **Visibility:** Public.
- **Do NOT** initialize with README, .gitignore, or LICENSE. We already have those locally.

Click **Create repository**. GitHub shows you the repo URL: `https://github.com/<your-username>/gisele-local.git`.

### Step 1.2 — Initialize git locally

Open PowerShell or Git Bash. Navigate to the project folder:

```bash
cd "C:\Users\darla\OneDrive\__Future\0c_PHD\6_2026 Reframing\1_modelling\Local GISEle\Hiba Master Theisis"
```

Initialize, configure, and stage everything:

```bash
git init
git config user.name "Darlain Edeme"
git config user.email "<YOUR_EMAIL_OR_GITHUB_NOREPLY>"
git add .
git status
```

Inspect `git status`. You should see staged: `README.md`, `LICENSE`, `requirements.txt`, `.gitignore`, `.replit`, `replit.nix`, `code/`, `data files at root`, `docs/`, `reference/`. You should NOT see `gisele_env/`, `_others/`, `code/outputs/`, or `__pycache__/`.

If you see those, the `.gitignore` isn't working. Stop and check it's at the repo root.

### Step 1.3 — First commit and push

```bash
git commit -m "Initial commit: GISEle Local v0.1"
git branch -M main
git remote add origin https://github.com/<your-username>/gisele-local.git
git push -u origin main
```

When git asks for credentials, use your GitHub username and your PAT as the password (not your GitHub password — they removed password auth a while back).

Refresh `https://github.com/<your-username>/gisele-local`. You should see all the files.

### Step 1.4 — Replace placeholder URLs

The README and the landing page have placeholder GitHub URLs (`darlainedeme/gisele-local`). If your username is different, update them. Or if you keep that exact path, no edit needed.

Same for the live-demo URL placeholder in `docs/index.html` — we'll set the real one in Part 2.

---

## Part 2. Deploy to Replit

### Step 2.1 — Import the repo

1. Go to [replit.com](https://replit.com) and sign in.
2. Click **Create Repl** (top right).
3. Click **Import from GitHub**.
4. Paste `https://github.com/<your-username>/gisele-local`.
5. Click **Import**.

Replit clones the repo into a new Repl. The `.replit` and `replit.nix` files in the repo tell Replit how to run it.

### Step 2.2 — First run

In the Repl:

1. Wait for the Nix environment to install (1-2 min).
2. In the **Shell** tab (bottom of Replit), install Python deps:
   ```
   pip install -r requirements.txt
   ```
   This takes 3-5 min the first time.
3. Click the green **Run** button at the top.
4. Replit binds to `0.0.0.0:8000` and shows a preview pane with `http://...replit.dev`.
5. Click the preview URL. You should see the GISEle Local dashboard.
6. Click **Run pipeline** to make sure the full backend works end to end on Replit. Expect 5-10 min on Replit's shared CPU.

If the run fails, check the **Console** tab for errors. Most common issue: missing system library. Fix in `replit.nix`.

### Step 2.3 — Deploy

Develop mode (the green Run button) only stays alive while the Repl is open. For a real URL that's always on:

1. Click **Deploy** in the Replit sidebar (rocket icon).
2. Choose **Reserved VM** for predictable performance ($7/mo). Or **Autoscale** if you accept cold starts.
   - For this app, **Reserved VM** is the right choice. The pipeline takes 5+ min and Autoscale will time out.
3. Configure:
   - **Machine size:** start with 1 vCPU / 2 GB RAM. Upgrade if runs OOM.
   - **Run command:** `cd code && python app.py` (should be prefilled from `.replit`).
   - **Build command:** `pip install -r requirements.txt` (only runs on deploy, not on each request).
4. Click **Deploy**.
5. Wait 5-10 min for the first deployment to build and start.

Once deployed, Replit gives you a URL like `https://gisele-local.<your-username>.replit.app`.

### Step 2.4 — Custom domain

You said you already own a domain. Let's say it's `darlainedeme.com`. We'll route `gisele.darlainedeme.com` to the Replit deployment.

In Replit:

1. Open the **Deployment** settings (gear icon on the Deployment page).
2. Find the **Custom Domain** section.
3. Click **Link a domain**.
4. Enter `gisele.darlainedeme.com` (replace with whatever subdomain you want).
5. Replit shows you a **CNAME record** to add at your DNS provider. It looks like:
   ```
   Name:   gisele
   Type:   CNAME
   Value:  <something>.replit.app
   ```

At your DNS provider (Cloudflare, Namecheap, GoDaddy, OVH, wherever you bought the domain):

1. Find the DNS settings for `darlainedeme.com`.
2. Add a new CNAME record exactly as Replit specified.
3. If your DNS provider is Cloudflare, set the proxy status to **DNS only** (gray cloud), not proxied. Replit handles SSL itself.
4. Save.

Back on Replit, click **Verify**. DNS propagation can take 5-30 min. Refresh until it goes green.

Replit auto-provisions an SSL certificate. After a few more minutes, `https://gisele.darlainedeme.com` works.

### Step 2.5 — Update the docs landing page

Now that you have a real URL, edit `docs/index.html`:

```js
const LIVE_URL = "https://gisele.darlainedeme.com";  // replace the placeholder
```

Commit and push:

```bash
git add docs/index.html
git commit -m "Update live demo URL"
git push
```

---

## Part 3. GitHub Pages (the landing page)

### Step 3.1 — Enable Pages

1. Go to `https://github.com/<your-username>/gisele-local/settings/pages`.
2. Under **Build and deployment** → **Source**, choose **Deploy from a branch**.
3. Under **Branch**, pick **main** and folder **/docs**.
4. Click **Save**.

Wait 1-2 min. Pages shows a green checkmark and a URL like `https://<your-username>.github.io/gisele-local/`.

### Step 3.2 — Custom domain for Pages (optional)

If you want `gisele.darlainedeme.com` to be the landing page (and the live app at a different subdomain like `app.gisele.darlainedeme.com`):

1. In the Pages settings, under **Custom domain**, enter `gisele.darlainedeme.com`.
2. GitHub creates a `CNAME` file in your `docs/` folder.
3. At your DNS provider, the CNAME for `gisele` now needs to point at GitHub Pages (`<your-username>.github.io`), not Replit.
4. Update the Replit deployment to use `app.gisele.darlainedeme.com` instead, and add a new CNAME for `app.gisele` pointing at Replit.

Or just keep Pages and Replit on different subdomains:

- `gisele.darlainedeme.com` → Replit (live app)
- `darlainedeme.github.io/gisele-local` → Pages (landing page, no custom domain)

Either works. The first is more polished, the second is zero-effort.

---

## Cost summary

| What | Where | Cost |
|---|---|---|
| Source hosting | GitHub | free |
| Landing page | GitHub Pages | free |
| Backend deployment | Replit Reserved VM (1 vCPU, 2 GB) | $7/mo |
| Custom domain | already owned | $12-15/yr (you have it) |
| **Total to go live** | | **~$7/mo + your existing domain** |

---

## Things to watch after going live

**Rate limiting.** The app limits to 5 runs per IP per hour. If you want different, set the `RUN_LIMIT_PER_HOUR` environment variable in the Replit Deployment secrets.

**Cold-start behavior.** Reserved VM doesn't cold-start. If you ever switch to Autoscale, the first visitor after idle pays a 30-60 s warmup.

**Logging.** Replit shows the FastAPI logs in the Deployment **Logs** tab. Worth checking after the first few real users to see if anything is throwing 500s.

**Replit memory.** A run can spike RAM during pandapower load flow + geopandas. If you see OOM crashes in the logs, upgrade the VM to 4 GB.

**Updates.** Whenever you push to `main` on GitHub:

```bash
git add .
git commit -m "your message"
git push
```

You'll need to manually click **Redeploy** in Replit (Deployments do not auto-rebuild on push, by design). It takes 3-5 min.

If you want auto-deploy on push, Replit has a beta feature called **Autodeploy** under Deployment settings → Continuous Deployment.

---

## Quick troubleshooting

**"git push" asks for password and rejects.** GitHub disabled password auth in 2021. Use a Personal Access Token: GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new → check the `repo` scope → copy the token → use it as the password when git prompts.

**Replit deploy fails with `gdal not found` or similar.** The `replit.nix` file should pull GDAL/GEOS/PROJ from Nix. If it doesn't, edit `replit.nix` and add the missing package, then redeploy.

**Custom domain shows "Not Secure" or 502.** SSL provisioning takes 5-30 min after DNS propagates. Wait. If it still doesn't work, check that the CNAME is pointing where Replit told you.

**Pipeline runs locally but fails on Replit.** Most often: input file paths. The code uses `Path(__file__).resolve().parent.parent` for `BASE_PATH`, which means data files must be at the repo root. If you reorganized, fix the paths in `code/app.py`.

**The page loads but says "Failed to load inputs".** Check the browser console (F12) and the Replit Console. Usually a missing GeoPandas dependency.

---

## What you have when you're done

- A public GitHub repo with the full source.
- A live web app at `https://gisele.your-domain.com` (or wherever you pointed it).
- A landing page at GitHub Pages (or also on your domain).
- Anyone in the world can click and design an LV network for the Lacor case study.

When you're ready to evolve toward GISEle Local v1 (custom area selection, productive use overlays, etc.), the deployment pipeline is already wired. You only need to ship the new features.
