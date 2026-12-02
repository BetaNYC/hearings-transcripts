# NYC civic dictionary

A list of New York City civic names spelled the way the City spells them: agencies, acronyms, job titles, Council members, committees, State legislators, community boards and neighborhoods. Every term comes from a named public source.

Use it to:

- **Check scanned text (OCR).** A word that is in `words.txt` is a real civic word. A word that is not may be a misreading worth a look.
- **Pick a hearing's keyterms.** `hotwords.txt` is a list to pick from, never a list to send. A transcription tool given a name that is not in the room can put it in someone's mouth. Copy into a hearing's `lexicon.txt` only the names of people and organizations in that hearing, with their source, as [`../README.md`](../README.md) says.
- **Ground an AI tool.** `terms.csv` says what an acronym stands for and which source it came from.

The dictionary only answers "is this a real NYC name, and how is it spelled?" It never changes an old name into a new one: a 1993 agency name is still right in a 1993 document.

## Files

| File | What it holds |
|---|---|
| [`terms.csv`](terms.csv) | One row per term: `term` as published, `kind`, `expansion` (what an acronym stands for, or a former name's current name), and the `sources` it came from |
| [`words.txt`](words.txt) | Every word in the terms, plus the words of the NYC Charter, Administrative Code and Rules, lowercase, one per line, for spell-checking |
| [`hotwords.txt`](hotwords.txt) | Names a speech-to-text tool is likely to get wrong: agencies, acronyms, Council members, State legislators, boroughs, community boards and neighborhoods. Job titles are left out because they are ordinary words |
| [`misheard.csv`](misheard.csv) | Pairs of "what a tool heard" and the right spelling. Only a person adds a row, after checking the recording |
| [`SOURCES.json`](SOURCES.json) | What each source is, who publishes it, the link, and the date it was pulled |
| `sources/` | One file per source, as pulled |

Kinds in `terms.csv`: `agency`, `agency-former`, `acronym`, `acronym-former`, `division`, `title`, `council-member`, `state-senator`, `state-assembly-member`, `council-committee`, `council-caucus`, `council-task-force`, `council-delegation`, `council-conference`, `council-council`, `community-board`, `borough`, `neighborhood`. A term found in several places lists every kind.

## Sources

| Source | Publisher | What we took |
|---|---|---|
| [The Green Book](https://data.cityofnewyork.us/d/mdcw-n682) (`mdcw-n682`) | Department of Citywide Administrative Services | Agency acronyms, office titles, division names. Staff names, phone numbers and addresses are never requested. |
| [NYC Governance Organizations](https://data.cityofnewyork.us/d/t3jq-9nkf) (`t3jq-9nkf`) | Mayor's Office of Data Analytics | Agency names, acronyms, former names and acronyms, the title of each agency's head |
| [2020 Neighborhood Tabulation Areas](https://data.cityofnewyork.us/d/9nt8-h7nd) (`9nt8-h7nd`) | Department of City Planning | Neighborhood and borough names |
| [NYC Council Legistar](https://legistar.council.nyc.gov/) and [City Council Members](https://data.cityofnewyork.us/d/uvw5-9znb) (`uvw5-9znb`) | New York City Council | Members, committees, caucuses, task forces and delegations, Council titles. Read from the local index of [nyc-council-mcp](https://github.com/BetaNYC/nyc-council-mcp), built from [jehiah/nyc_legislation](https://github.com/jehiah/nyc_legislation) |
| [NYS Open Legislation](https://legislation.nysenate.gov/) | New York State Senate | Names of State Senate and Assembly members, 2009 to 2025 sessions. Read from the local copy kept by [nys-openlegislation-mcp](https://github.com/BetaNYC/nys-openlegislation-mcp). State committees are left out because the source gives only short names such as "Aging" |
| [Checkbook NYC](https://www.checkbooknyc.com/) budget, fiscal year 2026 | Office of the New York City Comptroller | Agency names and the 59 community boards, from all 197,650 budget lines. Pulled through [nyc-checkbook-mcp](https://github.com/BetaNYC/nyc-checkbook-mcp) |
| NYC Charter, Administrative Code and Rules | American Legal Publishing, via [nyc-charter-laws-rules](https://github.com/BetaNYC/nyc-charter-laws-rules) | Lowercase words seen at least twice (`words.txt` only) |
| [1993 NYC Public Data Directory](https://github.com/BetaNYC/nyc-public-data-directory-1993) | BetaNYC | 94 words a person checked against the 1993 scan (`words.txt` only) |

BetaNYC modified this data: we picked the columns above, trimmed spaces, dropped duplicates, and left out all-capital copies of names that also appear in normal case. Checkbook names its community boards "Bronx Community Board #1"; we write "Bronx Community Board 1". It is not an official City record. To check a term, follow its source link.

## Refreshing it

```bash
python3 scripts/civic_dictionary.py pull \
    --legistar-db ~/legistar/legistar.db \
    --council-terms ~/Code/nyc-council-mcp/data/council-member-terms.json \
    --checkbook-dir /path/to/budget-pages \
    --nys-corpus ~/Code/nys-openlegislation-mcp/data/corpus.db
python3 scripts/civic_dictionary.py build
python3 -m unittest scripts/test_civic_dictionary.py
```

- **NYC Open Data** is read one request at a time, at least two seconds apart. Set `SOCRATA_APP_TOKEN`.
- **Council** needs a local [nyc-council-mcp](https://github.com/BetaNYC/nyc-council-mcp) index. Leave out both Council flags to keep the current file.
- **NYS Open Legislation** is read from nys-openlegislation-mcp's local copy (`npm run sync` in that repo builds it), so this script makes no calls to the State. Leave out `--nys-corpus` to keep the current file.
- To refresh only the local sources, add `--no-open-data`.
- **Checkbook** is never called by this script. The Comptroller's office asks for no more than one request a second, and breaking that blocks a whole network. Pull the budget pages with nyc-checkbook-mcp's `search_budget` tool (fiscal year, `page_size` 20000, every page), save each page's `records` as JSON in one folder, and pass that folder. Leave out `--checkbook-dir` to keep the current file.
- The two word lists in `sources/` are copied in by hand.

To add a misheard word, add a row to `misheard.csv` with the date and your name, after listening to the recording yourself.
