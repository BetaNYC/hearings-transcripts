# NYC hearing and meeting transcripts

Open, speaker-labeled transcripts and data for public hearings and meetings of New York City bodies,
published by [BetaNYC](https://beta.nyc/) so anyone can read, search, quote (after checking the
video), and build visualizations from what was said. So far: New York City Council hearings and
meetings of the City's Report and Advisory Board Review Commission (RABRC).

Browse and download: **https://transcripts.beta.nyc/** (or open `index.html`).

How the transcripts are made, their known limits, the transcription dictionary and BetaNYC's related tools: the [About page](https://transcripts.beta.nyc/about.html) (`about.html`). Every page has BetaNYC's blue top bar and footer, from [BetaNYC's Pages template](https://github.com/BetaNYC/betanyc-pages-template) (copied unchanged into `assets/template/`). The front page has one section per body (one per row in [`bodies.json`](bodies.json)). Each body has its own page, with one list of its meetings, then its documents, and each meeting has its own page with its speakers, downloads and documents. One search box in the top bar of every page searches the whole site, the words spoken in every transcript included, on [`search.html`](search.html) (see [Rebuilding the search index](#rebuilding-the-search-index)).

**Every page uses the New York State Design System and must pass the accessibility check.** Before
committing any change to the pages, run `python3 scripts/check_nysds.py` and
`node scripts/a11y_check.mjs` (after `npm ci --prefix scripts`); both run on every pull request. See
[Design system and accessibility](#design-system-and-accessibility).

What's changed: every change a reader would notice, newest first, is in [`WHATS-CHANGED.md`](WHATS-CHANGED.md) and on the site at https://transcripts.beta.nyc/whats-changed.html, linked from the bottom of every page.

## Where things are

Each body has its own folder at the top of the repository, listed in [`bodies.json`](bodies.json):
`council/` for NYC Council hearings and `rabrc/` for the Report and Advisory Board Review
Commission. A meeting's folder is under its body's: `council/<slug>/` (for example
`council/2026-09-30-technology-311/`) and `rabrc/<date>/` (for example `rabrc/2021-01-27/`).
Until December 18, 2026 every meeting was in `hearings/<slug>/`; each old address now holds a small
forwarding page to the new one ([`moved.json`](moved.json) lists them, and `404.html` forwards a
link to any other file in an old folder).

## Hearings and meetings

| Date | Body | Title | Folder |
|---|---|---|---|
| 2026-12-15 | NYC Council Committee on Technology | Hearing on six bills about 311 and City websites | [`council/2026-12-15-technology-adding-311-complaint-category/`](council/2026-12-15-technology-adding-311-complaint-category/) |
| 2026-12-11 | NYC Council Committee on Technology, jointly with the Committee on Health and the Committee on Hospitals | Oversight - The Use of Artificial Intelligence in Public Health and Healthcare | [`council/2026-12-11-technology-use-artificial-intelligence-public/`](council/2026-12-11-technology-use-artificial-intelligence-public/) |
| 2026-10-16 | NYC Council Committee on Technology | Oversight - Continuing Discussion about the Risks Posed by Artificial Intelligence | [`council/2026-10-16-technology-ai/`](council/2026-10-16-technology-ai/) |
| 2026-10-05 | NYC Council Committee of the Whole | Oversight - Examining the Risks Posed by Artificial Intelligence | [`council/2026-10-05-committee-of-the-whole-ai/`](council/2026-10-05-committee-of-the-whole-ai/) |
| 2026-09-30 | NYC Council Committee on Technology | Oversight - New York City’s 311 System | [`council/2026-09-30-technology-311/`](council/2026-09-30-technology-311/) |
| 2026-09-09 | NYC Council Committee on Technology, jointly with the Committees on Public Safety, Fire and Emergency Management, and Governmental Operations, State & Federal Legislation | Oversight - Examining New York City’s 911 Emergency System Outage | [`council/2026-09-09-technology-911-emergency-system-outage/`](council/2026-09-09-technology-911-emergency-system-outage/) |
| 2026-06-24 | NYC Council Committee on Education, jointly with the Committee on Technology | Oversight - Artificial Intelligence, Student Data, and Privacy in NYC Public Schools | [`council/2026-06-24-technology-artificial-intelligence-student-data/`](council/2026-06-24-technology-artificial-intelligence-student-data/) |
| 2026-04-29 | NYC Council Committee on Women and Gender Equity, jointly with the Committee on Technology | Oversight - Protections against harassment in digital and physical spaces for women and gender expansive people | [`council/2026-04-29-technology-protections-against-harassment-digital/`](council/2026-04-29-technology-protections-against-harassment-digital/) |
| 2026-03-18 | NYC Council Committee on Technology | Preliminary Budget Hearing - Technology | [`council/2026-03-18-technology-preliminary-budget-hearing-technology/`](council/2026-03-18-technology-preliminary-budget-hearing-technology/) |
| 2026-03-02 | NYC Council Committee on Technology | Oversight - Facial Recognition Technology and the Collection of Biometric Data | [`council/2026-03-02-technology-facial-recognition-technology-collection/`](council/2026-03-02-technology-facial-recognition-technology-collection/) |
| 2024-12-13 | Report and Advisory Board Review Commission (RABRC) | December 13, 2024: Public Meeting #15 | [`rabrc/2024-12-13/`](rabrc/2024-12-13/) |
| 2023-06-15 | Report and Advisory Board Review Commission (RABRC) | June 15, 2023: Public Meeting #14 | [`rabrc/2023-06-15/`](rabrc/2023-06-15/) |
| 2023-01-11 | Report and Advisory Board Review Commission (RABRC) | January 11, 2023: Public Meeting #13 | [`rabrc/2023-01-11/`](rabrc/2023-01-11/) |
| 2022-07-13 | Report and Advisory Board Review Commission (RABRC) | July 13, 2022: Public Meeting #11 | [`rabrc/2022-07-13/`](rabrc/2022-07-13/) |
| 2022-03-31 | Report and Advisory Board Review Commission (RABRC) | March 31, 2022: Public Meeting #10 | [`rabrc/2022-03-31/`](rabrc/2022-03-31/) |
| 2021-12-10 | Report and Advisory Board Review Commission (RABRC) | December 10, 2021: Public Hearing | [`rabrc/2021-12-10/`](rabrc/2021-12-10/) |
| 2021-07-28 | Report and Advisory Board Review Commission (RABRC) | July 28, 2021: Public Meeting #9 | [`rabrc/2021-07-28/`](rabrc/2021-07-28/) |
| 2021-05-19 | Report and Advisory Board Review Commission (RABRC) | May 19, 2021: Public Meeting #8 | [`rabrc/2021-05-19/`](rabrc/2021-05-19/) |
| 2021-01-27 | Report and Advisory Board Review Commission (RABRC) | January 27, 2021: 2020 Public Hearing | [`rabrc/2021-01-27/`](rabrc/2021-01-27/) |

The RABRC rows are public meetings of the City's Report and Advisory Board Review Commission
(NYC Charter § 1113), from the commission's page on nyc.gov. They are not Council hearings. Their
speaker names were assigned by AI assistants from roll calls, on-screen name labels and the
meetings' documents, and have not been reviewed by BetaNYC staff. Their folders have no panel,
word-cloud or "What the City said" pages, and their audio is not published yet.

The commission's own page, [`rabrc/index.html`](https://transcripts.beta.nyc/rabrc/),
explains what it does under Charter § 1113 and lists all 18 meetings on the City's page, 2012 to
2026, with their recordings, transcripts and documents. A box near the top names the latest one,
Public Meeting #16 (December 18, 2026, at Tweed Courthouse); the City has not posted a recording or
documents for it yet. RABRC meetings are named date first, then the City's own name for the meeting
("December 10, 2021: Public Hearing"); `scripts/names.py` writes every such name. The documents of the meetings
that have no recording are in `rabrc/documents/` (with a `manifest.csv` in the same
columns as a meeting's `documents/manifest.csv`). `rabrc/reports-reviewed.csv` lists the reports
the commission reviewed, one row per report per meeting; AI assistants compiled it from the
meetings' documents and transcripts, and BetaNYC staff have not reviewed it.
BetaNYC submitted written testimony to the commission's 2018 public hearing and testified at Public
Meeting #16; the page says so.

BetaNYC's executive director, Noel Hidalgo, testified at the 2026-10-05 hearing; his testimony is transcribed and labeled the same way as everyone else's.

## Why

Council hearings are public, but the official transcript can take weeks to appear and the
video is hard to search. A timestamped, speaker-labeled transcript lets people find who said
what, jump to the moment in the video, and count who got the floor.
Meetings of other City bodies are public too. The RABRC's page on nyc.gov posts recordings and
documents, but no transcripts.

## What each meeting folder holds

A meeting's folder is `<body>/<meeting>/`, for example `council/2026-09-30-technology-311/` or
`rabrc/2021-01-27/`.

| File | Format | Contents |
|---|---|---|
| `hearing.json` | JSON | Title, date, body, video links, duration, counts. A Council hearing adds its Legistar event id and URL (`legistar`), the oversight topic and the bills heard (file number, subject, lead sponsor). A City board meeting has no Legistar event: it has `source` (the https URL of the page the City posted the meeting on), `body_kind` (the body's short name, for example `RABRC`), `public_record_by` (the City office that posted the video and documents) and, when the City posted the video, `video.source_url`. `body_kind` is absent for Council hearings and means `Council` |
| `index.html` | HTML | The meeting's own page: how to watch it, every download, its documents and who spoke the longest. Written by `scripts/build_hearing.py` (also by `--index-only`) |
| `transcript/transcript.txt` | text | Unedited machine transcript, `[HH:MM:SS] Name: text`, one turn per paragraph |
| `transcript/transcript-clean.txt` | text | Clean verbatim edit of the same turns |
| `transcript/turns.csv`, `turns.json` | CSV, JSON | One row per speaker turn: `turn_id, start_sec, end_sec, start_hms, end_hms, speaker_name, speaker_role, confidence, deepgram_cluster, text_clean, text_unedited`, plus `mixed` (`true`/`false`) for 2026-09-30, 2026-10-16 and the 2026 Committee on Technology hearings added on 2026-12-03: the turn holds more than one voice and is credited to the person named on it |
| `transcript/words.json` | JSON | `[{turn_id, word, start, end}]`, every recognized word with its timing |
| `transcript/captions.vtt` | WebVTT | Captions with the speaker in a `<v>` tag; cues of 7 seconds or less, at most two lines |
| `speakers.csv` | CSV | `speaker_name, speaker_role, category, turns, talk_seconds, first_heard_hms` |
| `legistar/` | PDF, DOCX, CSV | The Council's documents for the hearing, plus `manifest.csv` (source URL and last-modified time for each). A document that shows a member of the public's personal contact details is not copied here: `manifest.csv` marks it `hosted` = `no` and the pages link to the Council's copy |
| `documents/` | PDF, CSV | Meetings of bodies other than the Council, which have no Legistar event: the meeting's documents, copied from the page the City posted it on, plus a hand-built `manifest.csv` with columns `kind, title, source_url, last_modified_utc, retrieved, filename, bytes, hosted, note`. `kind` is one of `agenda`, `deck`, `minutes`, `waiver determination`, `resolution`, `testimony`, `recording`, `other`; `last_modified_utc` is `YYYY-MM-DD HH:MM` or empty when the City's server did not say; `retrieved` is the day BetaNYC copied it. A document marked `hosted` = `no` (a video, for example) is listed and linked at its source, with the reason in `note`. The build checks every row and that the folder holds exactly the hosted files |
| `media/` | Opus, README | Small audio file; links to the video and the full-quality MP3. A hearing built before its audio is published has only the README, which says so |
| `city-qa.html` | HTML | "What the City said": every question Council Members asked the administration's panel, with the full exchange from the transcript, the follow-ups the City promised and its position on each bill. Built by `scripts/build_qa.py` from `scripts/meta/<slug>-city-qa.json` |
| `panels.json` | JSON | When present: the hearing's parts in order, `[{panel_id, title, start_hms, end_hms, turn_ids, members:[{name, role, org}]}]`; `turn_ids` are `turn_id`s in `turns.csv`, each in at most one panel |
| `panels.html` | HTML | When `panels.json` is present: "Who spoke, panel by panel", a timeline of every turn with the panels as bands, and talk time per panel. Built by `scripts/build_panels.py` |
| `lexicon.txt` | text | When present: the keyterms sent to Deepgram for this hearing, with sources (see [`lexicon/README.md`](lexicon/README.md)) |
| `wordclouds/` | HTML, CSV | "What each group talked about": a gallery (`index.html`), one page and CSV per speaker group, and `people/` pages for some individual speakers. Each CSV is `phrase, group_count, others_count, z` |

All times are seconds from the start of the recording. Text is UTF-8.

### Speaker categories

`speakers.csv` adds a `category` derived from each speaker's role, so charts can group people.
The rule lives in `categorize()` in `scripts/build_hearing.py`, and the build fails on a role
it has no rule for.

| Category | Rule |
|---|---|
| `unidentified` | Role is `Unidentified`, or the name starts with `Unidentified` (applied first) |
| `board-member` | City board meetings: role is `RABRC Chair`, `RABRC member` or `RABRC advisory member`, alone or followed by `, ` and the appointing office (for example `RABRC member, OMB`) |
| `council` | Role is `Speaker` or `Council Member` |
| `council-staff` | Role is `Committee Counsel` or `Sergeant-at-Arms` |
| `state-or-other-elected` | Role starts with `NY State Senator`, `NY State Assembly Member`, `NYC Public Advocate` or `UK Member of Parliament`, or is `Witness — NY State Senate` |
| `ai-company` | `Witness — OpenAI`, `Anthropic`, `Meta`, `Google`, or `company panel` (the 2026-10-05 AI company panel), or `Witness — SpaceXAI` (2026-10-16) |
| `city-official` | `Witness — OTI`, `NYC Cyber Command / OTI`, `DCWP`, `NYC Emergency Management`, `NYC Equal Employment Practices Commission`, `HPD`, `NYPD`, `FDNY`, `NYC Public Schools`, `Mayor's Office to End Domestic and Gender-Based Violence (ENDGBV)`, `Commission on Gender Equity (CGE)`; or role is `Mayor's Office of Operations staff` (staff who present to the RABRC without a seat on it) |
| `witness` | Any other `Witness — …` role: advocates, researchers, unions, other companies, members of the public |

A board member who holds a City Council seat on the RABRC is `board-member`, not `council`.
NYC Charter § 1113(b) lets the Speaker and the two Council Members on the commission send
designated Council employees instead, and in the recorded meetings the Council's seats are held by
Council staff. A Council Member heard at a board meeting would be labeled `Council Member`.
A hearing README lists `board-member` in its category table only when a speaker has it, and the
panel pages show board members as their own side.

Smaller AI startups that testified in the public portion (for example Babble AI, Trina AI)
are `witness`, not `ai-company`. `ai-company` means a company the Council called to testify as
an AI company: the four on the invited panel on 2026-10-05, and SpaceXAI on 2026-10-16. A former
employee testifying on their own (for example Devin Kim, formerly of xAI) is `witness`.

## How it was made

1. **Video to audio.** The published video (the Council's, or for another body the recording the
   City posted) was converted to audio with ffmpeg (`scripts/fetch_media.py` for Council hearings,
   which also downloads the video and captions; the Council's documents come from
   `scripts/fetch_legistar.py`).
2. **Transcription.** Deepgram Nova-3 with speaker diarization. Diarization groups speech
   into voice clusters but does not know names.
3. **Turns.** Consecutive Deepgram segments with the same voice cluster and less than 5
   seconds between them are merged into one turn.
4. **Speaker names.** Assigned from self-introductions, the chair calling on people, on-screen
   labels (the Speaker's name banner on 2026-10-05; Zoom name labels on 2026-12-15,
   2026-12-11, 2026-10-16 and 2026-09-30, read from video frames), the Council's captions (and, for 2026-09-30, the
   Council's official transcript, posted in Legistar), and voice clusters, then cross-checked
   against the Legistar roster, titles and bill sponsors and NYS Open Legislation member and
   sponsor records. Names were assigned by AI assistants working from these sources, at BetaNYC's direction. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person. At RABRC meetings, names were assigned by AI assistants from roll calls, people calling on each other, on-screen name labels and the meeting's documents, and have not been reviewed by BetaNYC staff. Each turn carries a confidence (`high`, `medium`, `low`).
5. **Clean verbatim.** An AI-assisted copy edit: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
   timestamp and speaker label match the unedited transcript exactly.
6. **Exports.** `scripts/build_hearing.py` (Python standard library only) writes the
   transcripts, CSV and JSON exports, captions, `hearing.json`, the hearing README,
   `index.html` and `about.html`; `build_panels.py`, `build_wordclouds.py` and `build_qa.py` write the panel,
   word-cloud and Q&A pages, and `lexicon.txt` is written per hearing, not generated by the build, picking
   names from the [NYC civic dictionary](lexicon/civic-dictionary/). See
   [`scripts/README.md`](scripts/README.md).
7. **Word clouds.** `scripts/build_wordclouds.py` scores the 1- to 3-word phrases in the clean
   transcript with a weighted log-odds test (Monroe, Colaresi and Quinn 2008, "Fightin' Words")
   to find what each speaker group, and some individual speakers, said far more than everyone
   else. Groups, people and word lists are in `scripts/meta/wordclouds.json`, extended per hearing by
   `scripts/meta/<slug>-wordclouds.json`. Groups come from
   the AI-assigned speaker labels, so a mislabeled turn counts toward the wrong group.

## Known limits

- **This is a machine transcript, not an official record of the Council or of any other City body.**
  Words and speaker names can be wrong. Check the video at the timestamp before quoting anyone.
- **RABRC meetings**: the recordings are video calls and in-person
  meetings that the NYC Mayor's Office of Operations posted. Speaker names were assigned by AI
  assistants and have not been reviewed by BetaNYC staff. The City has posted no official
  transcript of these meetings, so there is none to check ours against.
- `[?]` after a name in the transcripts (and `low` in `turns.csv`) marks a low-confidence
  speaker label. Some hearings and meetings have short turns labeled Unidentified; each one's
  README gives the count.
- Diarization occasionally puts two voices in one turn, typically a question and the first
  words of the answer. The whole turn, and its talk time and words, are credited to the person
  named on it, so talk time and the word clouds are approximate. Where a hearing records them
  (2026-09-30, 2026-10-16, the other 2026 Committee on Technology hearings and every RABRC meeting),
  `turns.csv` marks these turns `mixed` and the transcripts print `[more than one voice]` after the
  name; check the video before quoting one, above all a roll call or vote.
  The 2026-10-05 labels do not mark them, so how many there are is not known.
- Talk time is a turn's end minus its start, so it includes short pauses (under 5 seconds)
  inside a turn, not only speech.
- "Words" in a hearing's README and `hearing.json` counts the unedited Deepgram transcript
  (`words.json`). The word-cloud pages count words in the clean verbatim text, which has fewer
  (fillers and false starts removed), so the two do not add up to the same total.
- Unless a hearing's or meeting's README says otherwise, witness names are spelled as the transcription heard them and have not been checked against a witness list or written testimony. Some are likely misspelled; corrections are welcome as GitHub issues.
- Word timings in `words.json` and `captions.vtt` come from the unedited transcript. The
  clean edit has no word timings of its own.
- Some hosted PDFs are scans, or have pages that are images, with no text to search.
  [`docs/SCAN-QUEUE.md`](docs/SCAN-QUEUE.md) lists them page by page (18 of the 141 files) and the
  order to scan them in; `python3 scripts/scan_queue.py check` keeps the list in step with the files.
- Each hearing's README lists its own gaps.

## Corrections

Found a mistake, a wrong name or affiliation, or a missing document? Email
[lab@beta.nyc](mailto:lab@beta.nyc?subject=Correction%3A%20hearing%20and%20meeting%20transcripts); you don't need
an account. Or, with a GitHub account, use the
[correction form](https://github.com/BetaNYC/hearings-transcripts/issues/new?template=correction.yml).
Every page has both links at the bottom, with the page and, on a hearing or meeting page, its name already filled in, and the
[About page](https://transcripts.beta.nyc/about.html#corrections) explains both. Tell us what is wrong, what it should say, and how you
know: a time in the video, a document or a link. We check each report against the source and fix
it in a pull request that rebuilds the pages. The form lives in
`.github/ISSUE_TEMPLATE/correction.yml`; the footer links are made by `scripts/feedback.py`.

When the Council posts its own transcript of a Committee on Technology hearing, usually weeks
later, `scripts/hearing_names.py` checks our speaker names against it and opens a correction pull
request for any misspelling. A person reviews and merges it.

## License

- **Data** (transcripts, speaker labels, exports, page text): [CC BY 4.0](LICENSE-DATA),
  copyright 2026 BetaNYC, a project of the Fund for the City of New York.
- **Code** (`scripts/`): [MIT](LICENSE), copyright 2026 BetaNYC, a project of the Fund for the City of New York.
- **Council and City material is not ours.** The hearing video and audio and the Legistar
  documents are public records produced by the New York City Council. A City board meeting's
  recording and documents are public records posted by a City office (for the RABRC, the NYC
  Mayor's Office of Operations); the testimony among them was written by the agencies and
  organizations named on it. They are reproduced here for convenience;
  BetaNYC's licenses cover only BetaNYC's work.

## How to cite

See [`CITATION.cff`](CITATION.cff). Short form:

> BetaNYC (2026). *NYC hearing and meeting transcripts*. https://github.com/BetaNYC/hearings-transcripts.
> Machine transcripts; not an official record of any City body.

## Design system and accessibility

Since December 18, 2026 (issue #76), every page is built on the
[New York State Design System](https://designsystem.ny.gov/) (NYSDS) and checked for accessibility
on every pull request. **Anyone rebuilding or changing these pages, person or AI assistant, follows
this rule: every page uses NYSDS and passes the accessibility check.** Run both before committing:

```sh
npm ci --prefix scripts            # once per machine: axe-core, puppeteer-core and Pagefind, exact versions
python3 scripts/check_nysds.py     # every page loads NYSDS and BetaNYC's theme; vendored files unchanged
node scripts/a11y_check.mjs        # axe-core, WCAG 2.0 and 2.1 A and AA, every page at 1280 and 360 px wide
```

`a11y_check.mjs` drives an installed Google Chrome or Chromium (set `CHROME_PATH` if it is not found)
and fails on any violation. axe cannot decide the contrast of text in a chart, an arrow or a table cell
partly out of view, so the script measures those itself, fails on any that is too low, and prints them
grouped by kind with the lowest ratio. Anything it cannot measure is listed as "needs review" for a person. CI (`.github/workflows/design-system.yml`) runs both on Linux and keeps the full
report.

**What the site uses.** NYSDS 1.24.2, served from this repository (`assets/nysds/`, copied unchanged
from the npm packages, with their license; no CDN). Every page loads NYSDS's stylesheet and components,
then BetaNYC's theme for them, `assets/nysds-betanyc.css`, which sets NYSDS's theme and link tokens to
BetaNYC Blue (#2359a8) and its font tokens to BetaNYC's fonts. From NYSDS:

- tokens and base styles everywhere (color, type, spacing, radius, focus);
- `<nys-skipnav>`, the skip link, with a plain link inside for readers without JavaScript;
- `<nys-table bordered>` around every table (it enhances the table in place, so a table reads the
  same without JavaScript);
- the look of NYSDS's buttons (filled and outline) on link buttons, the Menu button and the search
  button, and of its text input on the search box, written as plain HTML with NYSDS tokens.

**What it does not use, and why.** BetaNYC is not a New York State agency, and the pages must read
and navigate without JavaScript.

- No universal header or footer (`nys-unavheader`, `nys-unavfooter`), no State logo, no agency
  theme: they say the page is an official State site.
- No agency header or footer (`nys-globalheader`, `nys-globalfooter`): NYSDS describes them as the
  header and footer of an agency site; they show nothing without JavaScript and cannot hold the
  BetaNYC wordmark. The top bar, its Menu button and the footer stay BetaNYC's own HTML, restyled with
  NYSDS tokens.
- No `<nys-textinput>` or `<nys-button>` in the search box: they draw nothing without JavaScript,
  and the search box is a plain form that works without it.
- No `<nys-alert>` for the pages' notes: NYSDS reserves alerts for time-sensitive messages and makes
  them live regions that screen readers announce. The notes keep NYSDS's alert colors instead.

The BetaNYC wordmark and every "not an official record" line stay as they were.

## Rebuilding the search index

The search box in the top bar sends a search to `search.html`, which reads a static index in
`pagefind/` in the browser with [Pagefind](https://pagefind.app/) (version 1.3.0, pinned in
`scripts/package.json` and `scripts/package-lock.json`). Each body has its own index,
`pagefind/<body slug>/`. It holds every meeting's name, date, place and document names, every
document's title, the RABRC's reports table, and every speaker turn of every transcript, with the
speaker and the time. GitHub Pages publishes the files as they are, so the index is committed.
After any change to a meeting, a transcript, a document list or `bodies.json`, rebuild it and
commit the result:

```sh
npm ci --prefix scripts            # once per machine: Node.js 18 or later
python3 scripts/build_search.py    # writes search.html and pagefind/
python3 scripts/build_search.py --check
```

A check on every pull request fails when the committed index is stale or missing. Without
JavaScript, `search.html` lists every body and meeting instead.

## How to add a body

A body is any City body whose meetings we transcribe: the NYC Council, the RABRC, and the next one.
Adding one needs no code change for its pages: they call its meetings what its `meeting_noun` says.
The About page's known limits and how-it-was-made steps (in `scripts/build_hearing.py`) and the
correction form's example (`.github/ISSUE_TEMPLATE/correction.yml`) need a line for it by hand.

1. **Add a row to [`bodies.json`](bodies.json).** `slug` is the body's folder at the top of the
   repository and the start of its web address (lower case, digits and hyphens); `kind` is the
   value its meetings carry as `body_kind`; `name` and `short_name` are what the pages call it;
   `meeting_noun` is `hearing` or `meeting`; `source` (https) and `source_name` say where the City
   posts its meetings; `description` is one sentence for the front page; `order` sets its place
   among the bodies; `all_link` is the text of the link to its page. Optional: `meeting_suffix`,
   the end of its meetings' slugs to leave out of their folder names (`-rabrc` makes
   `2021-01-27-rabrc` live in `rabrc/2021-01-27/`); `readme_link`, the text of the link from each
   meeting's README to the body's page; and `page_config`, a JSON file listing meetings that have no
   transcript (the RABRC's is `scripts/meta/rabrc-page.json`), with their documents in
   `<body>/documents/`; and `page_extras`, a module in `scripts/` that adds sections of the body's
   own to its page (the RABRC's is `scripts/body_rabrc.py`). A body needs neither: with just its row
   and its meetings it gets a front-page section, a page and a menu link. `scripts/bodies.py` checks
   every row and stops the build on a mistake.
2. **Write each meeting's `scripts/meta/<slug>.json`** with `body_kind` set to the body's `kind`,
   `source` (the https page the City posted the meeting on) and `public_record_by` (see
   `check_meta()` in `scripts/build_hearing.py`). Copy a RABRC meeting's meta to start.
3. **Build each meeting** with `scripts/build_hearing.py` as in [`docs/PIPELINE.md`](docs/PIPELINE.md). The
   build puts it in `<body slug>/<meeting folder>/`, and refuses a meeting that sits in another
   body's folder or in a folder its slug does not name.
4. **Rebuild the site's pages** with `python3 scripts/build_hearing.py --index-only`. It writes each
   meeting's page, the front page (one section per body) and each body's page
   (`scripts/build_bodies.py`). Then run
   `python3 -m unittest discover -s scripts -p 'test_*.py'` and `python3 scripts/check_links.py`. A
   meeting with PDFs also needs their rows in [`docs/SCAN-QUEUE.csv`](docs/SCAN-QUEUE.csv)
   (`python3 scripts/scan_queue.py check` names any that are missing).
5. **Add a `WHATS-CHANGED.md` entry** (below).

If a published folder ever moves, add an `"old/": "new/"` row to [`moved.json`](moved.json) and never
remove one: the build writes a forwarding page at every old page address and `404.html` forwards
links to the old folder's files.

## Adding a hearing

**Before you start: what a clone of this repository cannot do.**

- **Transcription is not in this repository.** BetaNYC sends the audio to Deepgram from a script
  in its private workspace. To transcribe a hearing yourself you need your own paid Deepgram API
  key (`DEEPGRAM_API_KEY`; Deepgram bills by audio length) and must make the same request
  yourself; [`scripts/README.md`](scripts/README.md#3-deepgram-transcription) lists the model,
  options and output format.
- **`scripts/fetch_legistar.py` needs a Legistar Web API token** in `LEGISTAR_TOKEN`. NYC's
  Legistar API requires one (https://webapi.legistar.com/Home/Examples); ask the NYC Council
  for one.
- **The raw working files are not published.** Each hearing's Deepgram output, speaker labels and
  transcripts before export stay on BetaNYC's machines. A clone can rebuild
  the web pages from the published data (`build_hearing.py --index-only`, `build_panels.py`,
  `build_wordclouds.py`, `build_qa.py`) but cannot rerun a published hearing from scratch. To
  check our work instead, compare the published `turns.csv` against the Council's video.

Committee on Technology hearings, joint hearings included, are found and downloaded by
`scripts/hearing_pipeline.py`, which stops for a person before the paid transcription and again
after it ([`scripts/README.md`](scripts/README.md)). Other hearings start by hand.

Follow the checklist in [`docs/PIPELINE.md`](docs/PIPELINE.md). In short: download the
Council's documents with `scripts/fetch_legistar.py` and the video, captions and audio with
`scripts/fetch_media.py`; transcribe with Deepgram and render the raw text with
`scripts/render_deepgram_raw.py`; name speakers and write `panels.json`; make the clean verbatim
edit and check it with `scripts/validate_clean.py`; write `scripts/meta/<slug>.json` (copy an
existing one) and run `python3 scripts/build_hearing.py …`; then `python3 scripts/build_panels.py`
and `python3 scripts/build_wordclouds.py` (a hearing's own groups go in
`scripts/meta/<slug>-wordclouds.json`), `python3 scripts/build_hearing.py --index-only`, and
`python3 -m unittest discover -s scripts`. MP3s and video never go into git: the full-quality
MP3 goes to a GitHub Release and the video to the Internet Archive (GitHub also refuses files over
100 MB).

Every new hearing, new page or fix a reader would notice also gets an entry at the top of [`WHATS-CHANGED.md`](WHATS-CHANGED.md), dated the day it is merged: if that day has moved on since the entry was written, the last commit before merge sets the entry's date to the merge date and rebuilds the page. Old entries are never edited; add a dated `Update` line instead. Then rebuild the What's changed page with `python3 scripts/whats_changed.py render WHATS-CHANGED.md --format fragment --into whats-changed.html --repo-url https://github.com/BetaNYC/hearings-transcripts`. CI checks both.
