# AGENTS.md

Rules for any AI assistant (or person) working in this repository. The site is static GitHub Pages
served from `main` as committed: every generated page is in git, and nothing builds on deploy.

## The rule: NYS Design System and accessibility

**Every page uses the New York State Design System (NYSDS) and must pass the accessibility check.**
Run both before every commit that touches a page, a builder in `scripts/` or anything in `assets/`:

```sh
npm ci --prefix scripts            # once per machine (axe-core, puppeteer-core, Pagefind; exact versions)
python3 scripts/check_nysds.py     # every page loads the vendored NYSDS files and BetaNYC's theme
node scripts/a11y_check.mjs        # axe-core, WCAG 2.0/2.1 A and AA, every page at 1280 and 360 px: 0 violations
```

- NYSDS is vendored in `assets/nysds/` (version and hashes in its README). Never edit those files,
  never load NYSDS from a CDN, and pin any new version exactly.
- BetaNYC is not a New York State agency. Never add `nys-unavheader`, `nys-unavfooter`,
  `nys-globalheader`, `nys-globalfooter`, the State logo or an agency theme. Keep the BetaNYC wordmark,
  BetaNYC Blue (#2359a8, set as NYSDS's theme in `assets/nysds-betanyc.css`) and the "not an official
  record" lines.
- Pages must read and navigate without JavaScript. Use an NYSDS component only where it degrades to
  plain HTML (today: `<nys-skipnav>`, `<nys-table>`); elsewhere use plain HTML styled with NYSDS tokens.
- Every page goes through `site_menu.site_head()`, `site_header()` and `site_footer()`. Wrap every table
  in `<nys-table bordered>`.
- Fix every accessibility violation; there is no allow list.

Why and what is used: README.md, "Design system and accessibility".

## Rebuilding the pages

Never rebuild transcripts from raw files unless the task says so. After a change to the page frame or
any builder, rebuild every page (menus, frame and indexes only):

```sh
python3 scripts/build_panels.py; python3 scripts/build_wordclouds.py
for c in scripts/meta/*-city-qa.json; do python3 scripts/build_qa.py --config "$c"; done
python3 scripts/build_hearing.py --index-only; python3 scripts/build_bodies.py; python3 scripts/build_search.py
```

## Before a pull request

```sh
python3 -m unittest discover -s scripts -p 'test_*.py' -v
python3 scripts/check_links.py
python3 scripts/whats_changed.py check WHATS-CHANGED.md --base-ref origin/main
python3 scripts/scan_queue.py check
python3 scripts/build_search.py --check
python3 scripts/check_nysds.py
node scripts/a11y_check.mjs
```

A change a reader would notice gets a new entry at the top of `WHATS-CHANGED.md` (newest first; never
edit older entries), then:
`python3 scripts/whats_changed.py render WHATS-CHANGED.md --format fragment --into whats-changed.html --repo-url https://github.com/BetaNYC/hearings-transcripts`.
`scripts/whats_changed.py` is a vendored copy: never edit it.

Pages use plain American English and say "AI assistants", never a product name. The full stage-by-stage
checklist for a new hearing or meeting is `docs/PIPELINE.md`; script details are in `scripts/README.md`.
