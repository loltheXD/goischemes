# AP Scheme Hub

A static, host-anywhere website for discovering **Andhra Pradesh state schemes** and **central government schemes** available in AP — plus a separate searchable index of **AP Government Orders and policies** from GOIR.

The included snapshot contains **826 myScheme schemes** — 54 Andhra Pradesh state schemes and 772 central schemes — plus an AP policy/G.O. index with **16,000+ records going back to 2008**.

No backend, database, login or build server is required at runtime. Upload the `site/` folder to GitHub Pages, Netlify, Cloudflare Pages, Vercel or any static host.

## What’s included

- Search by scheme name, department, benefit, tag or description
- Filters for **Andhra Pradesh / Central**, category, beneficiary type and DBT
- “Who it’s for” shortcuts for farmers, students, women, MSMEs, senior citizens and persons with disabilities
- Scheme detail pages with benefits, eligibility, exclusions, application process, documents, FAQs and official references
- Links back to the official **myScheme** record and eligibility checker
- Separate **AP policies & orders** search built from the official AP GOIR portal, covering policies, scheme guidelines, subsidies and sanctions that are not on myScheme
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

The workflow runs **daily at 08:30 IST**, rebuilds the myScheme catalogue, refreshes the
current-year AP GOIR policy index, and deploys the result. It also deploys when you push to
`main`. The historical policy backfill is kept in `site/data/policies.json`; daily runs merge
new current-year orders into it.

> If you choose **Deploy from a branch** instead of **GitHub Actions**, the workflow cannot
> deploy, and the site will not update automatically. In that mode you must rebuild and
> re-upload `site/` yourself.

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
python scripts/build_policies.py --since-year "$(date +%Y)"
```

This rebuilds:

```text
site/data/catalog.json
site/data/schemes/<slug>.json
site/data/policies.json
site/data/policies-latest.json
```

The myScheme script fetches AP state schemes and central schemes, then each scheme’s detail,
documents and FAQs. The GOIR script searches the AP Government Orders Issue Register for
policy, scheme, subsidy, yojana, programme, incentive, financial assistance and guideline
orders. The generated policy data is merged, so a current-year refresh keeps the historical
backfill.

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
  about.html
  assets/
    styles.css
    app.js
    scheme.js
    policies.js
  data/
    catalog.json      # summary catalogue
    schemes/*.json    # per-scheme detail records
    policies.json     # AP GOIR policy/order index
    policies-latest.json
scripts/
  build_data.py       # rebuilds scheme data from myScheme
  build_policies.py   # rebuilds AP GOIR policy/order data
```
# goischemes
# goischemes
