# AP Scheme Hub

A static, host-anywhere website for discovering **Andhra Pradesh state schemes** and **central government schemes** available in AP — plus separate searchable indexes of **AP Government Orders** from GOIR and **central policies** from the eGazette of India and PIB.

The included snapshot contains **826 myScheme schemes** — 54 Andhra Pradesh state schemes and 772 central schemes — plus an AP policy/G.O. index with **16,000+ records going back to 2008** and a central policy index with **20,000+ gazette notifications and PIB releases covering 2014 onwards**.

No backend, database, login or build server is required at runtime. Upload the `site/` folder to GitHub Pages, Netlify, Cloudflare Pages, Vercel or any static host.

## What’s included

- Search by scheme name, department, benefit, tag or description
- Filters for **Andhra Pradesh / Central**, category, beneficiary type and DBT
- “Who it’s for” shortcuts for farmers, students, women, MSMEs, senior citizens and persons with disabilities
- Scheme detail pages with benefits, eligibility, exclusions, application process, documents, FAQs and official references
- Links back to the official **myScheme** record and eligibility checker
- Separate **AP policies & orders** search built from the official AP GOIR portal, covering policies, scheme guidelines, subsidies and sanctions that are not on myScheme
- Separate **central policies & orders** search built from the eGazette of India and PIB, covering central scheme guidelines, gazette notifications, cabinet approvals, policy announcements and infrastructure projects (highways, expressways, rail, ports, airports)
- Responsive layout for phone and desktop

## Host it

### Recommended: GitHub Actions + Pages (auto-updates)

This is the option that keeps the catalogue current.

1. Create a **public** repository named, for example, `goischemes`.
2. Push the whole `ap-scheme-hub` project — including `scripts/`, `requirements.txt` and
   `.github/workflows/deploy.yml`. Do not push only the `site/` folder.
3. In GitHub, go to **Settings → Pages**.
4. Under **Build and deployment → Source**, choose **GitHub Actions**.
5. Run the workflow once from **Actions → Update schemes and deploy → Run workflow**.

The site is published at:

```text
https://<user>.github.io/goischemes/
```

The full workflow is scheduled daily at **08:45 IST** (myScheme catalogue rebuild + all policy
sources). A lightweight **Refresh policies and deploy** workflow runs hourly at :15, refreshing
AP GOIR (last 45 days), eGazette (last two months) and PIB (last two days) without rebuilding
myScheme. The full workflow commits the refreshed scheme catalogue back to the repo so the
hourly deploys keep it current. Both deploy when you push to `main`. Historical data is kept in
`site/data/policies.json`, `site/data/central-policies.json` and `site/data/central-pib.json`;
runs merge new records into them. Every page footer shows the site version and last workflow
run time. AP GOIR term searches run in parallel (2 workers), retry twice, and refresh steps are capped
(myScheme 25m, AP 15m, gazette 10m, PIB 5m); the AP command itself is capped at 12m, so a
slow source cannot block deployment. If every AP search fails, the existing AP data and its
timestamp are left unchanged; the script forces IPv4, falls back to DNS-over-HTTPS when the
system resolver fails, and writes `site/data/ap-status.json` with the last attempt status,
success count and any request errors.

> If you choose **Deploy from a branch** instead of **GitHub Actions**, the workflow cannot
> deploy, and the site will not update automatically. In that mode you must rebuild and
> re-upload `site/` yourself.

### Optional: relay AP GOIR from Actions

GitHub Actions runner IPs currently get `ConnectTimeout` from `goir.ap.gov.in`, while the
portal works normally elsewhere. The AP script accepts two environment variables:

- `GOIR_URL` — base URL of a relay that forwards to `https://goir.ap.gov.in/reports.aspx`
- `GOIR_PROXY_TOKEN` — optional shared secret sent as `X-Proxy-Token`

A ready Cloudflare Worker relay is in `cloudflare/goir-proxy.js`:

1. Cloudflare dashboard → Workers & Pages → Create Worker → paste `cloudflare/goir-proxy.js` → Deploy.
2. Optional: add a Worker secret `PROXY_TOKEN`, and add a GitHub repository secret with the same value named `GOIR_PROXY_TOKEN`.
3. GitHub repo → Settings → Secrets and variables → Actions → Variables → New repository variable `GOIR_URL` = your Worker URL.
4. Wait for the next hourly run, or run **Refresh policies and deploy** manually.

Without `GOIR_URL`, the AP refresh runs directly and leaves the AP data unchanged when GOIR
is unreachable. `site/data/ap-status.json` records the last attempt, success count and errors.

### Workflow logs

Each workflow writes its shell step output to a log under `site/data/logs/`:

- `deploy-latest.log` — full daily rebuild (myScheme + all policy sources)
- `policies-latest.log` — hourly policy refresh

The log is included in the deployed site at `/data/logs/...`, and a trimmed copy (last 400
lines) is committed back to the repository after every run as `Update workflow log [skip ci]`.
So the latest output can be read directly from raw GitHub or the live site without Actions
log access. Log commits are made by `github-actions[bot]`; both workflows skip bot-triggered
runs to avoid loops.

### Plain static hosting

If you only want a one-off static copy, upload the **contents of `site/`** — not the folder
itself — to the root of a repository or to a static host.

- Netlify / Cloudflare Pages / Vercel: publish directory = **`site`**, no build command
- GitHub Pages branch deploy: publish from `/ (root)` or `/docs`, not `/site`
- Any cPanel/static host: upload the contents of `site/`

In this mode the site is a snapshot. Refresh it with `python scripts/build_data.py` and
re-upload when you want new schemes.

## Preview locally

```bash
./serve.sh
```

Open `http://localhost:8000`.

## Refresh the scheme data

The catalogue is a snapshot of myScheme. To refresh it:

```bash
cd ap-scheme-hub
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# Rebuild myScheme catalogue
python scripts/build_data.py

# Full one-time AP GOIR backfill (can take several minutes)
python scripts/build_policies.py --since-year 2008

# Daily/current-year refresh after the first backfill
python scripts/build_policies.py --since-year "$(date +%Y)" --recent-days 45

# Full one-time central eGazette backfill (2014 onwards; can take ~1.5 hours)
python scripts/build_central_policies.py --from 2014-01 --to 2026-12

# Daily refresh: current month plus the previous month
python scripts/build_central_policies.py --months-back 2

# Full one-time PIB backfill (2017 onwards; can take ~1 hour)
python scripts/build_central_pib.py --from 2017-01-01 --to 2026-12-31

# Daily refresh: today plus yesterday, then merge both central sources
python scripts/build_central_pib.py --days-back 2
python scripts/merge_central.py
```

This rebuilds:

```text
site/data/catalog.json
site/data/schemes/<slug>.json
site/data/policies.json
site/data/policies-latest.json
site/data/central-policies.json
site/data/central-policies-latest.json
site/data/central-pib.json
site/data/site-meta.json
site/data/schemes/<slug>.json
```

The myScheme script fetches AP state schemes and central schemes, then each scheme’s detail,
documents and FAQs. The GOIR script searches the AP Government Orders Issue Register for
policy, scheme, subsidy, yojana, programme, incentive, financial assistance and guideline
orders. The eGazette script walks the official publish-date listing month by month and keeps
Central Government gazettes whose subjects match policy, scheme, subsidy, guideline and
welfare terms. The PIB script walks the date-filtered PIB release listings for PIB Delhi,
PIB Vijayawada (region 45) and PIB Hyderabad (region 5) and keeps scheme,
policy, cabinet-approval, welfare and infrastructure announcements (highways, expressways,
greenfield corridors, bypasses, metro, rail, ports, airports and inauguration releases) that
never appear in the gazette. Plural forms are matched, NH-number titles are kept, and PIB
duplicate titles on the same date are collapsed by `merge_central.py`. Official announcements
published outside PIB/eGazette (for example MoRTH's X posts) can be added to
`site/data/curated-announcements.json`, which `merge_central.py` merges too. A curated entry
with the same `pib:<PRID>` id overrides the crawled PIB title (used to make the Nov 2026
Hyderabad–Vijayawada–Machilipatnam roadmap release searchable); the other entry is the Dec
2026 NH-216H Nuzvid–Laxmipuram approval. All indexes merge with their existing data, so a current-month refresh keeps the historical backfill. The central index starts at
2014, the earliest year with usable eGazette PDF links; 2014–2019 rows use the numeric PDF ID
shown on the listing page. PIB releases cover 2017 onwards.

Quick test with only a few schemes:

```bash
python scripts/build_data.py --limit 20 --workers 4
```

After rebuilding, re-upload or redeploy the `site/` folder.

## Important notes

- This is an **independent guide**, not a government website.
- Scheme rules, amounts and deadlines change. Always verify on the official myScheme page or the
  department’s portal before applying.
- The site does not ask for Aadhaar, bank details, OTPs or payments.
- Some myScheme entries have incomplete source data; missing sections are simply omitted.
- The project is designed for static hosting and has no server-side form or application handling.

## Project layout

```text
site/
  index.html          # searchable catalogue
  scheme.html         # detail page shell
  policies.html       # AP GOIR policy/order index
  central-policies.html # central eGazette policy/order index
  about.html
  assets/
    styles.css
    app.js
    scheme.js
    policies.js
    meta.js           # fills footer version + last run from site-meta.json
  data/
    catalog.json      # summary catalogue
    schemes/*.json    # per-scheme detail records
    policies.json     # AP GOIR policy/order index
    policies-latest.json
    central-policies.json # merged central eGazette + PIB index
    central-policies-latest.json
    central-pib.json  # PIB policy releases
    curated-announcements.json # official announcements outside PIB/eGazette
    site-meta.json    # generated version + last run
    ap-status.json    # last AP GOIR refresh status and errors
    logs/
      deploy-latest.log    # latest full-workflow shell output
      policies-latest.log  # latest hourly policy-workflow output
cloudflare/
  goir-proxy.js       # optional Worker relay for GOIR requests from Actions
scripts/
  build_data.py       # rebuilds scheme data from myScheme
  build_policies.py   # rebuilds AP GOIR policy/order data
  build_central_policies.py # rebuilds eGazette policy/order data
  build_central_pib.py # rebuilds PIB policy release data
  write_meta.py       # writes site-meta.json (version + last run)
  merge_central.py    # merges eGazette and PIB into the central index
VERSION               # site version shown in the footer
```
# goischemes
# goischemes
