# New York State Design System, vendored

Every page of this site is built on the [New York State Design System](https://designsystem.ny.gov/)
(NYSDS, issue #76). These files are copied **unchanged** from the npm packages, version **1.24.0**
(published 2026-11-27), and served from this repository: no CDN at runtime.

| File | From | sha256 |
|---|---|---|
| `nysds-full.min.css` | `@nysds/styles@1.24.0`, `dist/nysds-full.min.css` | `f22338e56ea3d04b15573aa0c47cb57884b4dcd8204abdb1071749c8fa62ab6b` |
| `nysds.js` | `@nysds/components@1.24.0`, `dist/nysds.js` | `1f626e9fa88c55efc0cf5915f4358e1716a0f4c424cd31d28f70b2ab49d11238` |
| `LICENSE.md` | `@nysds/components@1.24.0`, `LICENSE.md` | `4a4d3c281f84368ff9a6786bb2e00571f53e1e98b678f5911d477a6e99b09fa6` |

`nysds.json` holds the same hashes and each package's npm integrity string.
`scripts/check_nysds.py` fails when a file here differs from it, or when a page does not load the
stylesheet, the BetaNYC theme (`assets/nysds-betanyc.css`) and the script. `nysds.js` ends with a
`sourceMappingURL` comment; the map is not copied (it is 2 MB and only browser developer tools ask
for it).

**License.** The packages say MIT. `LICENSE.md` explains the parts: New York State's own work is in
the public domain (CC0), the bundled Lit library is BSD-3-Clause, and the icons are Apache 2.0
(Google Material Icons). Keep `LICENSE.md` next to the files.

**BetaNYC is not a New York State agency.** The site uses NYSDS's tokens, base styles and the
components that carry no State identity, themed in BetaNYC Blue by `assets/nysds-betanyc.css`. It
does not use the universal header or footer (`nys-unavheader`, `nys-unavfooter`), the agency header
or footer (`nys-globalheader`, `nys-globalfooter`) or the State logo. Which components are used, and
why some are not, is in the repository README ("Design system and accessibility").

## Updating

Pick a version published at least two weeks ago, then, from a scratch folder outside the repository:

```sh
V=1.24.0
npm pack @nysds/components@$V @nysds/styles@$V
mkdir c s && tar -xzf nysds-components-$V.tgz -C c && tar -xzf nysds-styles-$V.tgz -C s
cp s/package/dist/nysds-full.min.css c/package/dist/nysds.js c/package/LICENSE.md <repo>/assets/nysds/
shasum -a 256 <repo>/assets/nysds/*
npm view @nysds/components@$V dist.integrity; npm view @nysds/styles@$V dist.integrity
```

Update the table above and `nysds.json`, then run `python3 scripts/check_nysds.py` and the
accessibility check (`node scripts/a11y_check.mjs`) before committing.
