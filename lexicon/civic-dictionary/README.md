# NYC civic dictionary

A list of New York City civic names spelled the way the City spells them: agencies, acronyms, job titles, Council members, committees, State legislators, State committees, laws and agencies, community boards and neighborhoods, plus the reports and advisory boards reviewed by the Report and Advisory Board Review Commission (RABRC). Every term comes from a named public source.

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
| [`hotwords.txt`](hotwords.txt) | Names a speech-to-text tool is likely to get wrong: agencies, acronyms, Council members, State legislators, State agencies and regions, boroughs, community boards and neighborhoods. Job titles are left out because they are ordinary words |
| [`misheard.csv`](misheard.csv) | Pairs of "what a tool heard" and the right spelling. Only a person adds a row, after checking the recording |
| [`misheard-unchecked.csv`](misheard-unchecked.csv) | The same columns, for pairs an AI assistant found while transcribing and checked against the meeting's documents, but no person has checked against the recording. Treat each row as a lead, not a fix. A row moves to `misheard.csv` only after a person listens |
| [`SOURCES.json`](SOURCES.json) | What each source is, who publishes it, the link, and the date it was pulled |
| `sources/` | One file per source, as pulled |

Kinds in `terms.csv`: `agency`, `agency-former`, `acronym`, `acronym-former`, `division`, `title`, `council-member`, `state-senator`, `state-assembly-member`, `council-committee`, `council-caucus`, `council-task-force`, `council-delegation`, `council-conference`, `council-council`, `community-board`, `borough`, `neighborhood`, and from the RABRC source `report`, `advisory-board`, `legal-citation`, `program`, `organization` and `term`, and from the hand-picked list `dataset` (a City dataset's name). From the State Legislature list: `state-senate-committee`, `state-assembly-committee`, `state-law`, `state-agency`, `state-authority` and `region`. A term found in several places lists every kind.

## Sources

| Source | Publisher | What we took |
|---|---|---|
| [The Green Book](https://data.cityofnewyork.us/d/mdcw-n682) (`mdcw-n682`) | Department of Citywide Administrative Services | Agency acronyms, office titles, division names. Staff names, phone numbers and addresses are never requested. |
| [NYC Governance Organizations](https://data.cityofnewyork.us/d/t3jq-9nkf) (`t3jq-9nkf`) | Mayor's Office of Data Analytics | Agency names, acronyms, former names and acronyms, the title of each agency's head |
| [2020 Neighborhood Tabulation Areas](https://data.cityofnewyork.us/d/9nt8-h7nd) (`9nt8-h7nd`) | Department of City Planning | Neighborhood and borough names |
| [NYC Council Legistar](https://legistar.council.nyc.gov/) and [City Council Members](https://data.cityofnewyork.us/d/uvw5-9znb) (`uvw5-9znb`) | New York City Council | Members, committees, caucuses, task forces and delegations, Council titles. Read from the local index of [nyc-council-mcp](https://github.com/BetaNYC/nyc-council-mcp), built from [jehiah/nyc_legislation](https://github.com/jehiah/nyc_legislation) |
| [NYS Open Legislation](https://legislation.nysenate.gov/) | New York State Senate | Names of State Senate and Assembly members, 2009 to 2025 sessions. Read from the local copy kept by [nys-openlegislation-mcp](https://github.com/BetaNYC/nys-openlegislation-mcp) |
| [State Legislature names and terms](sources/nys-legislature.csv) | New York State Senate, New York State Assembly and BetaNYC, one source per row | 571 terms from BetaNYC's work on State Senate and Assembly records: Senate committees as they are read on the floor ("Committee on Aging"), Assembly committees and members as [nyassembly.gov](https://nyassembly.gov/comm/) spells them, State laws, agencies, authorities and their acronyms, regions, and floor words such as "Third Reading Calendar" and "nongermane". Each row's `citation` gives the transcript's date, page and line, the web page, or the entry in BetaNYC's [registry of New York governments](https://github.com/BetaNYC/ny-gov-web-registry) that prints it. Assembly committees with a one-word name, such as "Aging", are left out. An acronym can stand for a City and a State agency (DOB, DOT), so `expansion` lists both |
| [Checkbook NYC](https://www.checkbooknyc.com/) budget, fiscal year 2026 | Office of the New York City Comptroller | Agency names and the 59 community boards, from all 197,650 budget lines. Pulled through [nyc-checkbook-mcp](https://github.com/BetaNYC/nyc-checkbook-mcp) |
| [Report and Advisory Board Review Commission](https://www.nyc.gov/site/operations/programs/rabrc.page) meeting records, 2012 to 2024 | Mayor's Office of Operations | The commission's name and acronym, Charter §1113, its Chief Efficiency Officer title, 103 report names and 11 advisory-board names from its records (some reports appear under more than one name), and the acronyms, City systems and organizations named in its decks, determinations and testimony, each acronym with the expansion its PDF gives (for example ULURP, the MMR, PASSPort Public, HOME-STAT, CSBG, Vision Zero and Reinvent Albany), as printed. Picked by hand; each row of `sources/rabrc.csv` links the PDF it came from, and each name was checked against that PDF's text. **No City staff names**: elected officials are already in the Council source, and the people who served on or spoke to the commission are left out |
| [Hand-picked civic terms](sources/civic-terms.csv) | Several, one per row | 27 terms that BetaNYC's own civic work uses (laws, budget and data words, and one commission): the Freedom of Information Law (FOIL) and Open Meetings Law from [NYS Open Legislation](https://legislation.nysenate.gov/); the Open Data Law, Local Law 144 of 2021 and automated employment decision tools (AEDT); participatory budgeting, the preliminary, executive and adopted budget, and district manager as the NYC Charter writes them; the City datasets PLUTO, MapPLUTO, PAD, LION and POPS and the BBL and BIN codes, from their NYC Open Data pages; the Commission on Government Efficiency (COGE), from the Mayor's news release; and the Office of Algorithmic Accountability, the GUARD Act and Local Law 35 of 2022, from a Council committee report. Each row links the page that prints it and names the section or dataset in a `citation` column. No people's names |
| NYC Charter, Administrative Code and Rules | American Legal Publishing, via [nyc-charter-laws-rules](https://github.com/BetaNYC/nyc-charter-laws-rules) | Lowercase words seen at least twice (`words.txt` only) |
| [1993 NYC Public Data Directory](https://github.com/BetaNYC/nyc-public-data-directory-1993) | BetaNYC | 94 words a person checked against the 1993 scan (`words.txt` only) |

BetaNYC modified this data: we picked the columns above, trimmed spaces, dropped duplicates, and left out all-capital copies of names that also appear in normal case. Checkbook names its community boards "Bronx Community Board #1"; we write "Bronx Community Board 1". From the RABRC PDFs we kept names as printed, except that "The Electric Vehicle Advisory Committee and Report" is listed as "Electric Vehicle Advisory Committee", and names printed with a typo are left out. It is not an official City record. To check a term, follow its source link.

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
- `sources/civic-terms.csv` is picked by hand too, so `pull` never touches it. Its `source_url` and `citation` columns say where each term is printed; `build` reads only the first three columns. Add a row only after finding the term, spelled the same way, on a public page or in a law.
- `sources/nys-legislature.csv` is never touched by `pull` either. Add a row only after finding the term, spelled the same way, in a State record, and put where in `citation`. The only people in it are Assembly members.
- `sources/rabrc.csv` is picked by hand, so `pull` never touches it. Its extra `source_url` column links each name's PDF; `build` reads only the first three columns. To add a name, add a row with its PDF link, after checking the spelling against the PDF. Never add a person's name.

To add a misheard word, add a row to `misheard.csv` with the date and your name, after listening to the recording yourself. If you checked a row against documents but not the recording, put it in `misheard-unchecked.csv` and say so in `added_by`. The RABRC rows leave out every fix whose right spelling is a City staff member's name, because the dictionary never holds City staff names.

### Rows from New York State Senate video

Some rows in `misheard-unchecked.csv` come from the Senate audio pipeline in [nys-openlegislation-mcp](https://github.com/BetaNYC/nys-openlegislation-mcp/tree/main/pipeline/audio) ([#84](https://github.com/BetaNYC/hearings-transcripts/issues/84)). Each night it transcribes new Senate floor sessions with Whisper and compares Whisper's words with the Senate's official stenographic transcript. A pair is added when Whisper heard it at least 3 times, across all sessions so far, after formatting and wording differences are dropped. Their `added_by` says "Senate audio pipeline", and each `note` has the count, the sessions, a YouTube link a few seconds before the first example, and the transcript's page and line.

- They are checked against the official transcript, not the recording. A person still listens before a row moves to `misheard.csv`.
- Names: only State legislators listed in `terms.csv`. A pair whose right spelling is any other person's name is left out.
- The rows arrive in one open pull request, which collects each night's new rows until it is merged. A row removed from that pull request is never added again.
