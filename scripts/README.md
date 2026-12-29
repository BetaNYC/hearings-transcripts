# Pipeline

**Every page uses the New York State Design System and must pass the accessibility check.** After
any change to a builder or a page, run `python3 scripts/check_nysds.py` and
`node scripts/a11y_check.mjs` (after `npm ci --prefix scripts`) before committing. See
"check_nysds.py and a11y_check.mjs" below.

```
Legistar event id
  │  fetch_legistar.py              → legistar/ event.json, README.md, manifest.csv, attachments
  ▼
Council video page (EventVideoPath)
  │  fetch_media.py                 → <file>.mp4, <file>.vtt, media.json
  │  ffmpeg (inside fetch_media.py) → hearing-audio-64k.mp3 (transcribed), hearing-audio-16k.opus (published)
  ▼
Deepgram Nova-3, diarization on     → deepgram-intermediate.json  {segments:[{start,end,speaker,text,words:[{w,s,e}]}]}
  │  render_deepgram_raw.py         → <slug>-transcript-deepgram-raw.txt
  ▼
Turns: merge consecutive segments with the same speaker cluster and a gap < 5 s
  ▼
Speaker naming                      → speaker-labels.json  [{i,name,role,confidence,evidence}], one per turn
  │  self-introductions, chair call-outs, on-screen labels (the Speaker's name banner on
  │  2026-10-05; Zoom name labels on 2026-10-16 and 2026-09-30, read from video frames),
  │  the Council's captions (and its official transcript when posted, as for 2026-09-30),
  │  voice clusters; cross-checked against the Legistar roster, titles and
  │  bill sponsors and NYS Open Legislation member and sponsor records.
  │  Names were assigned by AI agents working from these sources, at BetaNYC's direction.
  │  Elected officials were checked against Legistar and NYS Open Legislation.
  │  Other names were not individually verified by a person.
  ▼
Transcript text                     → transcript.txt (unedited)
  ▼
Clean verbatim copy edit            → transcript-clean.txt
  │  AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and
  │  number formatting fixed; words the transcription clearly misheard, including names,
  │  corrected. Speaker labels and timestamps unchanged (build_hearing.py enforces this).
  ▼
build_hearing.py                    → <body>/<meeting>/… exports + index.html, about.html
  ▼
build_wordclouds.py                 → <body>/<meeting>/wordclouds/… (then build_hearing.py --index-only)
```

Steps 1 to 3 (documents, media, transcription) and the last two steps have scripts. Speaker
naming and the clean verbatim edit are done by hand with AI assistance and are not scripted. The
full checklist for a new hearing, including the manual stages, is [`docs/PIPELINE.md`](../docs/PIPELINE.md).

Raw files live outside the repository, in a per-hearing folder (BetaNYC uses
`~/Movies/council-hearings/<slug>/`). Below, `$D` is that folder.

## 1. fetch_legistar.py: the Council's documents

Python 3.11 to 3.14, standard library only. Needs a Legistar Web API token for client `nyc` in
`LEGISTAR_TOKEN` (NYC requires one; it is passed as the `token` URL parameter and never written
to disk). Network: `webapi.legistar.com` and Legistar's file hosts only.

```sh
python3 scripts/fetch_legistar.py 22795 --out "$D/legistar" [--out <copy>]
```

Every request is paced by `council_http.py` (see [Pacing](#pacing-the-councils-websites)): a 403 or
429 stops the run with exit code 4 and no retry.

Calls `GET v1/nyc/Events/{id}?EventItems=1&AgendaNote=1&MinutesNote=1&EventItemAttachments=1`,
then `Matters/{id}` and `Matters/{id}/Attachments` for each agenda item
([reference](https://webapi.legistar.com/Help)). Writes `event.json` (the API responses),
`README.md` (event, agenda items, file table), `manifest.csv` (same columns as the published
`legistar/manifest.csv`) and every attachment plus the agenda PDF, named
`<matter-file>-<attachment-name>.<ext>`. The event record's `EventVideoPath` is the Council's
video page, which step 2 reads. Re-run after the hearing to pick up testimony and transcripts
the Council posts later.

## 2. fetch_media.py: video, captions, audio

Python 3.11 to 3.14, standard library only, plus `ffmpeg` and `ffprobe`. Network:
`councilnyc.viebit.com` and `vbfast-vod.viebit.com` only.

```sh
python3 scripts/fetch_media.py --event-json "$D/legistar/event.json" --out "$D"
```

Paced by `council_http.py`, like step 1: a 403 or 429 stops the run with exit code 4 and no retry.

Reads the Viebit page's embedded `pageConfig` (video id, original file name such as
`NYCC-PV-CH-CHA_261016-101016.mp4`, caption track), checks the MP4 beside the captions with a
one-byte range request, downloads the MP4 (resumable) and the Council's `.vtt`, then runs:

```sh
ffmpeg -y -v error -i <video>.mp4 -vn -ac 1 -ar 16000 -c:a libmp3lame -b:a 64k "$D/hearing-audio-64k.mp3"
ffmpeg -y -v error -i <video>.mp4 -vn -ac 1 -c:a libopus -b:a 16k "$D/hearing-audio-16k.opus"
```

and writes `media.json`: URLs, the ffmpeg commands and version, and bytes, duration and sha256
for every file. How the URLs were found is in the script's docstring.

## Technology hearings, automatically: watch_hearings.py, hearing_lexicon.py, hearing_pipeline.py

Python 3.11 to 3.15, standard library only. These run the scripted stages for every Committee on
Technology hearing, including joint hearings that have Technology as one of their committees,
and stop where a person is needed. They never merge, publish, upload or make a release.

```sh
python3 scripts/watch_hearings.py check [--since 2026-01-01]       # list Technology hearings, no network
python3 scripts/hearing_pipeline.py run [--transcriber <path>]     # find, queue and advance every hearing
python3 scripts/hearing_pipeline.py fetch <slug-or-event-id>       # download and check one hearing now
python3 scripts/hearing_pipeline.py approve <slug> --by <name> --yes   # approve the keyterm list: the yes to pay
python3 scripts/hearing_pipeline.py redraft <slug>                  # draft the keyterm list again, keeping the old one
python3 scripts/hearing_pipeline.py status                          # where every hearing is
python3 scripts/hearing_pipeline.py unblock --by <name>             # allow downloads again after a 403 or 429
```

**Finding hearings** (`watch_hearings.py`) reads the local Legistar index that
[nyc-council-mcp](https://github.com/BetaNYC/nyc-council-mcp) builds (`LEGISTAR_DB_PATH`), read-only,
with no network calls. A joint hearing is one Legistar event per committee, and the video is
linked on only one of them, often not Technology's (on 2026-06-24 it is on Education's event).
So events at the same start time are grouped when one is Technology's or names Technology in its
"Jointly with" note, and the video is taken from whichever event has it. A hearing is new when it
is not Deferred, has a public video, and none of its event ids is in a `<body>/*/hearing.json` (bodies.json).

**The pipeline** (`hearing_pipeline.py`) keeps each hearing in `<root>/<slug>/` (default
`~/Movies/council-hearings/`, or `HEARINGS_RAW_ROOT`) with its state in `pipeline.json`:

| Stage | What happened | What moves it on |
|---|---|---|
| `queued` | found by `watch_hearings.py` | the next run downloads it |
| `fetched` | `fetch_legistar.py` and `fetch_media.py` ran, and their checks passed | the next run drafts the keyterm list |
| `lexicon-drafted` | `lexicon-draft.txt` written | **a person** edits it and runs `approve` |
| `approved` | `lexicon.txt` written, its sha256 recorded | the next run with `--transcriber` |
| `transcribing` | the paid call has started | the transcriber; never started twice |
| `transcribed` | Deepgram output, the raw transcript and their checks | speaker naming |
| `needs-person` | a check failed or something is unsafe to repeat | a person; the history says why |

Checks, each written to `pipeline.json`: the downloaded `event.json` is the expected event and
date; every file in `legistar/manifest.csv` exists at its listed size; `media.json` has the MP4,
MP3 and Opus and their durations agree within a second; the MP4 is the file the Council's link
names; at least 20 GB free before a download; after transcription, no segment ends after the
audio, at least two voice clusters, and the raw transcript was written.

Safety rules in the code: at most one hearing's downloads per run, newest hearing first. A 403 or
429 from a Council site writes `<root>/.pipeline-blocked.json` and stops every download until a
person runs `unblock` (logged in `.pipeline-blocks.log`). Transcription runs only with an approval
whose sha256 still matches `lexicon.txt`, only when `--transcriber` points to BetaNYC's workspace
`deepgram_transcribe.py` (this repository still holds no transcription code), never when a
Deepgram output already exists, and never twice: the stage is saved as `transcribing` before the
call, and a run that finds it there stops for a person. `approve` prints the estimated cost
(about $0.27 an audio hour, from one past bill) and needs `--yes`. Three days after the download it
re-fetches the documents into `legistar/<date>-post-hearing/`.

**Waiting for the official transcript.** The Council posts its own transcript weeks after a
hearing, as a "Hearing Transcript" attachment on the hearing's matters. After the re-fetch, each
run looks for it once a week (`fetch_legistar.py --transcript-only` into
`legistar/<date>-transcript-check/`: the same paced calls for this hearing's event and its own
matters, downloading only that attachment) until it appears or 90 days pass. `pipeline.json`
keeps the outcome under `official_transcript`: `status` (`watching`, `found` with its `file`, or
`gave-up`), `since`, `next_check` and each check's date and exit code. A transcript already in an
earlier download counts at once, with no network call. Finding it, or giving up, is a `done` notice.

**Redrafting.** `redraft <slug>` drafts the keyterm list again from the files already downloaded
(no network), for a hearing at `fetched`, `lexicon-drafted` or `needs-person` that has no approval
yet. The previous draft is renamed `lexicon-draft-before-<UTC time>.txt` beside the new one, and
`pipeline.json` records both.

Each run writes `<root>/.pipeline-last-run.json`: what it queued, every hearing's stage, and
`notices` (`failure` or `done` lines) for a scheduler to send to a chat channel. Exit 1 when any
notice is a failure.

**The keyterm draft** (`hearing_lexicon.py`) follows [`lexicon/README.md`](../lexicon/README.md):
the committees' members and the Speaker on the hearing date (local index, middle initials
dropped); names from the [civic dictionary](../lexicon/civic-dictionary/) only where this hearing's
documents or captions use them (acronyms only in documents, since captions are all capitals, and
never in an all-capitals line or joined to a word by a hyphen; an acronym of three letters or
fewer also needs its expansion in the documents, so a counselor's "LPC" is not the Landmarks
Preservation Commission; people only when named at least twice); every person who opens a turn in
the Council's **official transcript**, when the hearing's papers include it, spelled as the same
document spells them in mixed case (its appearance list, or "My name is ..." in its text; a label
that is a title and a surname, `ASSISTANT COMMISSIONER FOARD:`, takes the full name from the
appearance list), each with a source comment naming the file, page and label; and captions'
"my name is" lines as commented-out suggestions, because a person has to write the spelling. A
caption name that matches an official-transcript name ("NINA KAJI", "Nina Lashkajian") is shown
beside it, and the official spelling is the active term. A label with no mixed-case spelling in the
document stays a comment: no name is ever spelled from memory, and only people who spoke are
added. Past 50 terms, and past 25 dictionary terms, the rest become suggestions. `hearing_lexicon.py check <file>` enforces 100 terms and 500
tokens, a source comment for every term, no duplicates, an optional deny list (`--deny-file`),
and warns on any term not found in the hearing's own sources.

## hearing_drafts.py: AI drafts of names, panels and the clean edit, checked automatically

Python 3.11 to 3.15, standard library only. The AI is a command passed in (`--ai-cmd`, for
example `claude -p ...`); this script fills the prompts in [`docs/prompts/`](../docs/prompts/)
(speaker naming, panels, clean verbatim) from the hearing's own files and the local Legistar
index, runs the command once per chunk with the prompt on standard input, and checks what it
wrote. A placeholder with no value from the hearing's sources is an error, never a guess.

```sh
python3 scripts/hearing_drafts.py prepare "$D"                        # write the filled prompts only
python3 scripts/hearing_drafts.py draft "$D" --ai-cmd "<command>"     # run the AI steps that are missing
python3 scripts/hearing_drafts.py check "$D"                          # check the drafts; write drafts/REVIEW.md
python3 scripts/hearing_pipeline.py run --ai-cmd "<command>" ...      # the same, after transcription, once
```

Everything goes to `$D/drafts/` and nothing is committed. The checks, in `drafts/checks.json` and
`drafts/REVIEW.md`:

| Check | Fails when |
|---|---|
| `speaker_labels` | not one label per turn, `i` not its position, a confidence other than high/medium/low, no name or evidence, a role with no category rule in `build_hearing.py` |
| `named_transcript` | a turn's `[HH:MM:SS] Name:` prefix is not exactly what the build expects from the timings and labels |
| `panels` | anything `build_hearing.py --panels` would stop on (a turn in two panels, panels out of order), or a member who is not a labeled speaker |
| `clean` | `validate_clean.py` fails (turn count, prefixes). Turns cut by more than 40%, and capitalized words the edit added that no source has, are listed |
| `names` | a name is in none of this hearing's sources: the committee roster, every Council Member in office that day, the Council's documents (including its official transcript and testimony when posted), the captions and the raw transcript. A name found only as separate words is listed for checking |

The first four must pass for the pipeline to call the drafts ready (`drafts-ready`). The names
check is reported, not required, because a name read from a video frame (a Zoom tile, a banner)
is in no text source; `REVIEW.md` lists those names first, for a person. Run against the published
2026-10-16 hearing's own files on 2026-12-02, the four structural checks passed and the names
check listed six witnesses whose names came from Zoom tiles, which is the review a person did.

The pipeline runs the drafts once per hearing (`drafts_attempted_at` in `pipeline.json`) and
never again on its own; a failure stops for a person.

## hearing_names.py: published names against the Council's official transcript

Python 3.11 to 3.15, standard library only, plus `pdftotext`, `git` and `gh`.

```sh
python3 scripts/hearing_names.py check   "$D"                # compare; prints the pairs, changes nothing
python3 scripts/hearing_names.py correct "$D" [--no-pr]      # branch, fix, check, commit, push, open a PR
```

The Council's official transcript arrives weeks after a hearing, often after we publish. When
`hearing_pipeline.py` has found it (`official_transcript.status` is `found`) and the hearing is
on `origin/main`, the run calls `correct` once (`names_recheck` in `pipeline.json`). Every person in
the published `speakers.csv` and `transcript/turns.csv` is looked up in the official transcript:
found there, or matching a title-and-surname label (`COUNCIL MEMBER RILEY:`), the name agrees; not
found but matching exactly one official speaker (same first name and a close surname, and so on:
"Nina Kaji" and "Nina Lashkajian") it is a misspelling; matching nobody, it is listed for a person
and left alone.

For misspellings, `correct` makes a branch `correction/<slug>-names-<date>` in its own worktree
beside the repository (`<repo>-correction-<slug>-names-<date>`), from `origin/main`, and changes
only names: the speaker fields of `speakers.csv`, `turns.csv` and `turns.json` (and roles that
name the person, "counsel to ..."); the prefix of `transcript.txt`, whose words stay as heard; the
prefix and the words of `transcript-clean.txt` and `text_clean`; the hearing's other text files,
the site index and its `scripts/meta/` files, and tests that pin its published names. Never
`lexicon.txt`, `words.json`, the Council's documents or the media. It rebuilds the panels, word
cloud, Q&A and index pages from that data, checks every `[HH:MM:SS] Name:` prefix against the
turn's start and label in both transcripts, adds a `Data, Correction` entry to
`WHATS-CHANGED.md` and re-renders `whats-changed.html`, and runs the repository's tests in the
worktree. Any failure stops before a commit. Then it pushes the branch and opens the pull request
with `gh` (`hearing_pipeline.py run --gh` names the program; `--no-names-pr` turns the step off).
The pipeline never merges it. The notice ("name correction PR opened ...") goes out with the
run's other notices. The raw inputs in `$D` still hold the old spelling; fix them before a rebuild.

## Pacing the Council's websites

`council_http.py` is the one way these scripts reach the Council's sites (`webapi.legistar.com`,
the Legistar file hosts, `councilnyc.viebit.com`, `vbfast-vod.viebit.com`). BetaNYC's rule,
set 2026-12-02, because none of these sites publishes a rate limit:

- one request at a time (opening a second while one is open raises);
- at least 2 seconds from the end of one request to the start of the next;
- a 403 or 429 stops the run at once: no retry, exit code 4. The message has the URL, the code and
  the first words of the site's own page, with our token removed. Wait, and let a person decide what
  to do next.

The scripts call themselves `BetaNYC-hearings-transcripts/1.0 (beta.nyc)`. Keep web addresses out of
that name: Legistar refused the versions that had one (#43).

Other errors (a 5xx, a dropped connection) keep the scripts' few paced retries.

## 3. Deepgram transcription

The Deepgram request is made by BetaNYC's private workspace script `scripts/deepgram_transcribe.py`
(Deepgram Python SDK; Nova-3 with `smart_format`, `punctuate`, `diarize` and `utterances` on), not
by code in this repository:

```sh
python deepgram_transcribe.py "$D/hearing-audio-64k.mp3" \
  --out "$D/deepgram-intermediate.json" --raw-out "$D/deepgram-response.json" \
  --keyterms-file ~/Code/hearings-transcripts/council/<slug>/lexicon.txt --no-core
```

(The keyterms path is absolute: the command runs from the workspace `scripts/` folder, not from
this repository. The script needs `DEEPGRAM_API_KEY`, a paid Deepgram key.)

`--keyterms-file` sends the hearing's own keyterm list
([Deepgram keyterm prompting](https://developers.deepgram.com/docs/keyterm): Nova-3 only, at most
100 terms and 500 tokens); `--no-core` leaves out BetaNYC's organization list. See
[`lexicon/README.md`](../lexicon/README.md).

It writes Deepgram's response and the intermediate file
`{segments:[{start,end,speaker,text,words:[{w,s,e}]}]}`: one segment per Deepgram utterance,
`speaker` the utterance's voice cluster, `w` the punctuated word. Anyone without that script can
make the same request against the
[pre-recorded API](https://developers.deepgram.com/reference/speech-to-text/listen-pre-recorded)
and convert `results.utterances` the same way. Then, in this repository:

```sh
python3 scripts/render_deepgram_raw.py "$D/deepgram-intermediate.json" "$D/<slug>-transcript-deepgram-raw.txt"
```

writes `[HH:MM:SS] Speaker <cluster>: text`, one turn per paragraph, turns merged exactly as
`build_hearing.py` merges them, and prints segment, turn and cluster counts. Speaker naming
starts from this file.

## build_hearing.py

Python 3.11 to 3.14, standard library only. No network access.

```sh
python3 scripts/build_hearing.py \
  --meta scripts/meta/2026-10-05-committee-of-the-whole-ai.json \
  --deepgram  <dir>/deepgram-intermediate.json \
  --labels    <dir>/speaker-labels.json \
  --transcript       <dir>/2026-10-05-committee-of-the-whole-transcript.txt \
  --transcript-clean <dir>/2026-10-05-committee-of-the-whole-transcript-clean.txt \
  --audio-opus <dir>/hearing-audio-16k.opus \
  --legistar-pre-readme <legistar>/README.md --legistar-pre-dir <legistar> \
  --legistar-post-json <post>.json --legistar-post-dir <legistar>/2026-10-06-post-hearing

python3 scripts/build_hearing.py --index-only     # rebuild index.html, about.html and whats-changed.html's menu
```

What it checks before writing, and refuses to continue if any fails:

- the merged turn count equals the number of speaker labels, and label `i` equals its position;
- every turn's `[HH:MM:SS]` prefix in both transcripts equals the computed turn start
  (whole seconds, truncated);
- every turn's speaker string in both transcripts equals the one derived from its label
  (`Speaker <name>`, `CM <name>`, `<name> (<organization>)`, plus ` [?]` for low confidence);
- a `documents/manifest.csv`, when there is one, passes every check, and `--legistar-*` options come
  with a `legistar` event in the meta. These checks, the panels check and the Opus size check all run
  before the first file is written, so a refused build leaves the folder as it was;
- every confidence is `high`, `medium` or `low`; every role has a category rule;
- no output file is 100 MB or larger (GitHub's per-file limit).

The `--legistar-*` options rebuild `legistar/` from the pre-hearing download
(`--legistar-pre-dir`, a `fetch_legistar.py` folder read through its `manifest.csv`) and, when
there is one, the post-hearing re-download (`--legistar-post-dir`, same format). Where both have
the same file, the post-hearing copy wins, and a file whose size differs from its manifest stops
the build. The 2026-10-05 hearing was made from hand-made downloads, read with
`--legistar-pre-readme` (attachment table in its README) and `--legistar-post-json` (a JSON list
of `[matter, attachment, last_modified_utc, url, filename, bytes]`). Leave the options off to keep
the existing `legistar/` folder.

A file named in the meta's `legistar_not_hosted` (`{filename: note}`) is not copied. `manifest.csv`
then gains `hosted` (`yes`/`no`) and `note` columns, `bytes` is the size of the Council's file, and
`index.html` and the hearing README link to its `legistar_url` instead. A name not in the download
stops the build, and so does a kept `legistar/` folder that still holds a file the meta names.

The published transcripts are the raw ones with three changes, made by `render_transcript()`:
each turn the labels mark `MIXED:` (when the meta counts `mixed_turns`) gets
` [more than one voice]` after the speaker, and the header gains one line explaining it; a role
in the meta's `role_fixes` replaces the labeled one; and a board meeting's
"Speaker names assigned by AI assistants from ..." header line names the meeting's own
`naming_sources`. `role_fixes` is a list of `{name, role, fixed_role, why}`: the build replaces
that speaker's role in every file (use it to correct a label without editing the raw folder), and
refuses a fix that matches no label. Rebuilding from the published transcripts gives the same
bytes.

Re-running is safe: every output is rewritten in full, and the Opus file is copied only when
missing or a different size.

### City board meetings: the RABRC

A City board meeting has no Legistar event. Its meta names the page the City posted it on
(`source`), the body's short name (`body_kind`, `RABRC`), the City office that posted the records
(`public_record_by`; hearing.json says "posted by", and credits testimony to its authors when the
documents include any), the City's copy of the video (`video.source_url`) and how the names were
checked (`naming_check`); `check_meta()` refuses a board meta without `source`, or with
`oversight_topic` or `legistar_not_hosted`, and a Council meta (or one with no `body_kind`) without
`legistar`. The nine Report and Advisory Board Review Commission
meetings (issue #51) are built this way:

- **Slug** `<YYYY-MM-DD>-rabrc`, the same as the raw folder. The meeting page calls some meetings
  "Public Meeting #N" and two "Public Hearing", so the slug names neither; the title carries it.
- **Inputs** are the same as a Council hearing's: `deepgram-intermediate.json`,
  `speaker-labels.json`, `<slug>-transcript.txt` and `<slug>-transcript-clean.txt`. No
  `--legistar-*`, `--panels` or `--audio-opus`.
- **Documents** are copied by hand into `rabrc/<date>/documents/` (a board meeting's folder, `<body>/<meeting>/`) with a hand-written
  `manifest.csv` (see `DOCUMENT_FIELDS`), from the copy of the RABRC page made on 2026-12-17. The
  recording is listed with `hosted` = `no`. A testimony PDF that shows a member of the public's
  personal contact details is listed with `hosted` = `no` and a note, as for the Council.
- **`lexicon.txt`** is the meeting's keyterm list, copied into the folder by hand.
- **Skipped:** panels, word clouds (`build_wordclouds.py` skips a board meeting unless it has its
  own `scripts/meta/<slug>-wordclouds.json`) and "What the City said" pages. The audio is not
  published yet.
- **Names** were assigned by AI assistants and have not been reviewed by BetaNYC staff. The
  README, the captions' NOTE and the meeting's page say so.

After building a RABRC meeting, run `python3 scripts/build_hearing.py --index-only`, which also
rebuilds the body pages (below), so the RABRC page lists it.

```sh
D=<raw folder>/2022-03-31-rabrc
python3 scripts/build_hearing.py --meta scripts/meta/2022-03-31-rabrc.json \
  --deepgram "$D/deepgram-intermediate.json" --labels "$D/speaker-labels.json" \
  --transcript "$D/2022-03-31-rabrc-transcript.txt" \
  --transcript-clean "$D/2022-03-31-rabrc-transcript-clean.txt"
```

### build_bodies.py and body_rabrc.py: each body's page

Python 3.11 to 3.14, standard library only. No network access. `build_bodies.py` writes one page per
body in `bodies.json`, `<body>/index.html`: one list of all its meetings, newest first, each linking
its transcript, its recording and its own page (`<body>/<meeting>/index.html`, written by
`build_hearing.py`), then its documents. `build_hearing.py --index-only` runs it last; it can also run
alone:

```sh
python3 scripts/build_bodies.py [--body rabrc]
```

A body whose registry row names `page_extras` gets that module's sections too (see the docstring of
`build_bodies.py`). The RABRC's, `body_rabrc.py`, adds what the commission is (from NYC Charter
§ 1113), the reports it reviewed and its transcripts' known limits. For the RABRC:

- **Meetings with a transcript** come from `rabrc/*/hearing.json` with `body_kind` `RABRC`, and
  their documents from each folder's `documents/manifest.csv`.
- **Meetings without one** (no recording posted) are listed in `scripts/meta/rabrc-page.json`:
  `date` (sort key, newest first), `when`, `title`, `recording` (what the City's page says about
  the recording), `documents` (filenames) and an optional `disclosure`. Their PDFs are in
  `rabrc/documents/` with a `manifest.csv` in the same columns as a meeting's (`DOCUMENT_FIELDS`).
  The build fails when a manifest row is wrong, a file is not in the manifest, a meeting names a
  document the manifest lacks, or a document is listed under no meeting.
- **Page facts** in the same file: `source` and `source_copied` (the City's page and the day it was
  copied), `charter_url` (the Charter's root on American Legal: no § 1113 deep link was found, so
  the page links the words "New York City Charter", not "section 1113"), and an optional
  `not_yet_added`, printed after the first paragraph, for a meeting the City lists that is not
  here yet (remove it when the meeting is added). The meeting count and the span of years are
  counted from the meetings. `ONE_CAMERA_MEETING` names the meeting whose numbers the known-limits
  note quotes; the build stops with a message if it is missing.
- **Reports reviewed** are `rabrc/reports-reviewed.csv`, one row per report per meeting:
  `meeting_date, report, legal_citation, agency, proposal, outcome, source_pdf, source_page,
  video_timestamp`. AI assistants compiled it from the meetings' documents and transcripts, and
  BetaNYC staff have not reviewed it; the page says so above the table and lists its caveats
  (`REPORT_CAVEATS`).

Each RABRC meeting's card on `index.html` and its README link to the page (`BOARD_PAGES` in
`build_hearing.py`).

## validate_clean.py

Python 3.11 to 3.14, standard library only. No network access. Run after the clean verbatim
edit, before the build:

```sh
python3 scripts/validate_clean.py <unedited>.txt <clean>.txt --names
```

Exit 0 only when both files have the same number of turns and byte-identical
`[HH:MM:SS] Name:` prefixes. Also prints how many turns changed, the overall length ratio,
turns cut by more than 40%, and (with `--names`) every capitalized token added or removed.

## build_qa.py

Python 3.11 to 3.14, standard library only. No network access. Writes a hearing's "What the City
said" page (`city-qa.html`): every question Council Members asked the City's panel, the exchange
word for word from `turns.json` (clean verbatim), the City's position on each bill, and what the
City said it would follow up on. The question headlines, titles, positions and follow-ups are
written by hand in `scripts/meta/<slug>-city-qa.json`.

```sh
python3 scripts/build_qa.py --config scripts/meta/<slug>-city-qa.json
python3 scripts/build_hearing.py --index-only   # links the page from index.html and the hearing README
```

Optional config keys: `topic` (the page description's "hearing on <topic>", default "AI") and
`opening.summary` (the opening statement's summary line; the default is the 2026-10-05 wording).

## build_panels.py

Python 3.11 to 3.14, standard library only. No network access. For every hearing with a
`panels.json` (copied in by `build_hearing.py --panels`), writes `panels.html`, "Who spoke, panel
by panel": a timeline of every turn (panels as bands, one row per speaker grouped by category,
hover and keyboard focus for details, click or Enter to read a turn) and talk time per panel with
the Council, staff and witness split. The page is self-contained: no fonts, scripts or styles
from elsewhere.

```sh
python3 scripts/build_panels.py [--slug <slug>]
python3 scripts/build_hearing.py --index-only   # links the page from index.html and the hearing README
```

Category colors were checked with a colorblind-safety palette validator; every color is paired
with a written label and every value is in a table on the page.

## build_wordclouds.py

Python 3.11 to 3.14, standard library only. No network access. Reads
`<body>/<meeting>/transcript/turns.csv`, `speakers.csv` and `hearing.json`, plus
`scripts/meta/wordclouds.json`, and writes `<body>/<meeting>/wordclouds/`:

- `<group>.html` and `<group>.csv` for each group in the config;
- `people/<person>.html` and `.csv` for each person in the config;
- `index.html`, a gallery with each group's and person's top phrases.

```sh
python3 scripts/build_wordclouds.py            # every hearing with a turns.csv (a board meeting only with its own config)
python3 scripts/build_hearing.py --index-only  # adds the gallery link to index.html and the hearing README
```

Method, all parameters in `wordclouds.json`:

- phrases are 1 to 3 words from `text_clean`, never crossing `. ? ! ; : , ( )`; possessive `'s`
  is dropped; hyphenated words are split; `join_terms` rewrites a few multi-word or variant
  spellings to one term before counting ("super intelligent" as "superintelligent"); a phrase may not start or end with a stopword (generic words, hearing boilerplate,
  and every token of every speaker name); grams containing "york"/"yorkers" and the bare word
  "city" are skipped;
- each group is scored against every other speaker with the weighted log-odds ratio and
  informative Dirichlet prior of Monroe, Colaresi and Quinn (2008), prior mass 1% of all phrase
  tokens; a phrase is kept when the group said it at least 3 times (2 for one person) with
  z > 1.96;
- a shorter phrase is dropped when a longer kept phrase contains it and has at least 80% of its
  count;
- a person is compared with everyone else at the hearing, including the rest of their group;
- a turn that holds two voices counts toward the person named on it; every page says so, and where
  `turns.csv` has a `mixed` column it also says how many of the page's words are in such turns;
- beyond generic stopwords, filler was removed by hand after an AI assistant, at BetaNYC's
  direction, reviewed each group's and person's list. The pages say so, and link the list.

Groups are defined by `match` rules on `speakers.csv`: `category`, `role_contains`,
`exclude_names`, `exclude_role_contains`. Pages lay the word cloud out in the browser (an
Archimedean spiral with bounding-box collision, measured with the page font after it loads,
shrinking all words together until every phrase fits). Re-running rewrites every output and
produces identical files.

## build_search.py and pagefind_index.mjs: the site search

Issue #73. Python 3.11 to 3.14, standard library only, plus Node.js and Pagefind 1.3.0 (pinned
exactly in `package.json` and `package-lock.json`; `node_modules/` is not committed) for the index.

```sh
npm ci --prefix scripts                       # once per machine
python3 scripts/build_search.py               # search.html and pagefind/<body>/
python3 scripts/build_search.py --check       # CI: fails when either is stale or missing
python3 scripts/build_search.py --page-only   # search.html only, no Node
python3 scripts/build_search.py --records     # print the records as JSON
```

It writes records from the same data the pages are built from (`build_bodies.page_context()`), one
per meeting (name, date, time, place, committee, document names), per document (`documents/` and
`legistar/` manifests; links to our copy or the City's), per speaker turn (`transcript/turns.csv`,
`text_clean`, with the speaker, role, time and a low-confidence flag) and whatever a body's
`page_extras` module adds with `search_records(ctx)` (the RABRC's: one per row of
`rabrc/reports-reviewed.csv`). `pagefind_index.mjs` hands them to Pagefind's Node API as custom
records. Each body gets its own index, `pagefind/<body slug>/`: Pagefind 1.3.0 writes filter files
in a different order on each run, so one index with a body filter could not be checked for
staleness, while an index without filters is the same bytes every time. `--check` compares every file byte for byte
except Pagefind's engine files (`wasm.*.pagefind`), which it only requires to exist: each platform's
Pagefind binary (Mac, CI's Linux) ships its own build of the same version's engine, and the bytes
differ even unzipped. The pinned version in `scripts/package.json` decides the engine. Only the files the search
page reads are kept (not Pagefind's ready-made UI).

`search.html` (also written by `build_hearing.py --index-only`) runs `assets/search.js`: it reads
`?q=`, searches each body's index, and shows ten results per body in `bodies.json` order, with a
button for ten more, and the counts in a `role="status"` region. A transcript result names the
meeting, the speaker and the time, and links to the meeting's page: the pages have no anchor for
one turn. Without JavaScript the page lists every body and meeting. `test_search.py` covers the
records (with a fake third body) and `--check`.

## check_nysds.py and a11y_check.mjs: the design system and the accessibility check

Issue #76. Every page is built on the New York State Design System (NYSDS 1.24.2, vendored in
`assets/nysds/`, unchanged, with its license and hashes; see its README) and themed for BetaNYC by
`assets/nysds-betanyc.css`. `site_menu.site_head()` loads, in this order, NYSDS's stylesheet, the
template's `site.css`, `assets/search.css`, the BetaNYC theme, then NYSDS's components (a module
script) and the template's `nav.js`. `site_menu.skip_link()` is NYSDS's `<nys-skipnav>` with a plain
link inside, and every builder wraps its tables in `<nys-table bordered>`. `404.html`
(`bodies.not_found_html()`) loads NYSDS by its path from the domain root, `/` (the site is served at https://transcripts.beta.nyc/).

```sh
python3 scripts/check_nysds.py           # exit 1 when a page lacks NYSDS or a vendored file changed
python3 scripts/check_nysds.py --list    # the pages a reader sees (not the forwarding pages)
npm ci --prefix scripts                  # once per machine: axe-core 4.14.1, puppeteer-core 25.19.0
node scripts/a11y_check.mjs              # every page, 1280 and 360 px wide; exit 1 on any violation
node scripts/a11y_check.mjs --page index.html --widths 390 --json /tmp/report.json
```

`check_nysds.py` (standard library) checks that every page except a forwarding page loads the NYSDS
stylesheet, the theme after it, and the NYSDS script, each by a path that reaches the vendored file
(a CDN copy does not count), and that each vendored file matches its sha256 in
`assets/nysds/nysds.json`.

`a11y_check.mjs` serves the repository on 127.0.0.1 (at `/`, the site root), opens
each page in an installed Chrome through puppeteer-core (no browser download; `CHROME_PATH` picks
one), waits for the NYSDS components to be defined, opens every `<details>`, and runs axe-core's
WCAG 2.0 and 2.1 A and AA rules. It blocks every request to another host and names them (only Google
Fonts today). Any violation fails; there is no allow list. axe never decides the contrast
of SVG chart text, symbols such as the "↑" in "Back to top", or table cells partly out of view, so
`measureContrast` compares each one's color with the page and every shape drawn under it, keeping the
lowest ratio. Too low is a violation (`color-contrast-measured`). The log groups these spots by kind,
with the count, pages and lowest ratio (`contrastSpots` in the `--json` report). On 2026-12-29 the
14,042 spots were 6 kinds, all passing; the lowest was 5.61 where 4.5 is needed. What cannot be measured
(a gradient or an image) stays "needs review": counted, not failed. `test_nysds.py` covers the checker, the
frame, and (where Node, the packages and Chrome are installed) a page with a violation and a clean
one. CI runs both in `.github/workflows/design-system.yml`.

Headless Chrome's own `--screenshot` cannot be narrower than 500 px: at `--window-size=390,…` it lays
the page out 500 px wide and crops the picture, so the page looks cut off on the right. Take phone
screenshots with puppeteer's `setViewport` instead (the accessibility check sets the width this way).

## whats_changed.py

A copy of BetaNYC's shared What's changed checker and renderer (canonical in the BetaNYC AI workspace, `scripts/whats_changed.py`; never edit this copy). It checks `WHATS-CHANGED.md` and writes the list on `whats-changed.html` between the `whats-changed` markers; `build_hearing.py --index-only` writes the rest of that page (head, menu, footer) around that list. Every builder's footer links to the page through `feedback.whats_changed_link()`.

```sh
python3 scripts/whats_changed.py check WHATS-CHANGED.md
python3 scripts/whats_changed.py render WHATS-CHANGED.md --format fragment --into whats-changed.html \
  --repo-url https://github.com/BetaNYC/hearings-transcripts
```

## Tests

```sh
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

CI (`.github/workflows/whats-changed.yml`) runs exactly this, on Python 3.11 and 3.14, after the two
`whats_changed.py` checks. `test_build.py`'s `SearchInABrowser` serves the site over HTTP and runs
real searches on `search.html` against the committed index in a headless Chromium (`--dump-dom`,
with a probe script that records the status line and the first results): GitHub's runners have `google-chrome`; on a Mac it finds Playwright's cached headless
shell, or set `CHROME_BIN`. It skips when there is none. Nothing is installed for it.

`test_wordclouds.py` checks, for the 2026-10-05 hearing, that the six groups are non-empty and disjoint, that the council group
excludes the two chairs, that each group's and person's top 45 phrases equal the fixtures in
`tests/fixtures/wordclouds/` (regenerate them when `wordclouds.json` changes on purpose), that
"RAISE Act" forms as one phrase, that each person page counts only that person's turns, that every
page parses with six working group links, that all relative links resolve, and that the build
is idempotent.

`test_council_http.py` checks the pacing rule with a fake clock: the 2-second gap, counted from
the end of a long download; one request at a time; a 403 or 429 stops `fetch_legistar.py` and
`fetch_media.py` after one request; no token in an error message.

`test_tech_hearings.py` checks the Technology hearings automation without network or paid calls,
on a Legistar index rebuilt from real rows (`tests/fixtures/tech-hearings/`): joint hearings grouped
with the video from the right event, hearings in the repo and Deferred ones skipped; the keyterm
draft (roster, no acronyms from captions, no once-named people, suggestions only from captions)
and its checks; and the pipeline with fake stage scripts: the fetch checks, a 403 or 429 blocking
every download until `unblock`, one hearing's downloads per run, `approve` needing `--yes` and a
checksum, a list edited after approval refused, transcription only with a transcriber, never
twice and never over an earlier output, and the post-hearing re-fetch. Also the official
transcript: only this hearing's "Hearing Transcript" attachment counts, each speaker label takes
the document's own mixed-case spelling (never a guess), a caption name matching it shows the pair
and uses the official spelling, the weekly check runs until the transcript appears or 90 days
pass, a 403 stops it; short acronyms without their expansion are left out; and `redraft` keeps the
previous draft and refuses after approval.

`test_hearing_drafts.py` checks `hearing_drafts.py` with a fake AI command: every prompt
placeholder filled from the hearing's own files, a missing value an error; each check's failures
(labels, traced and untraced names, overlapping panels, a moved timestamp, an added name); and
the pipeline step: good drafts reach `drafts-ready`, broken ones stop for a person, and neither is
re-run on its own.

`test_hearing_names.py` checks `hearing_names.py` and the pipeline step against a bare git
repository in a temporary folder, with a stub `gh` that records its arguments (no real pull
request can be opened): the misspelled pairs, a name matching nobody left alone, a hearing not yet
published left for later, only names changed (the unedited words, `lexicon.txt` and timings
untouched), a valid Correction entry, nothing committed when a check fails, and the pull request
opened once.

`test_fetch.py` checks the pure parts of steps 1 to 3 without network access: attachment
file names against the 2026-10-05 manifest, manifest columns, agenda-first ordering and
duplicate names, Viebit `pageConfig` parsing and host checks, the ffmpeg arguments, turn
merging in the raw text, and files listed but not hosted (`legistar_not_hosted`).

`test_validate_clean.py` checks the clean-transcript validator: header skipping, prefix and turn-count
failures, shrink warnings and the `--names` report.

`test_board_meeting.py` and `test_board_documents.py` build a synthetic City board meeting in a
temporary folder: the source page instead of Legistar, the `board-member` category, and every
`documents/manifest.csv` check.

`test_rabrc_meetings.py` reads the nine published RABRC meetings: every required file, `body_kind`
`RABRC` and no Legistar keys, a valid `documents/manifest.csv` with the recording listed but not
hosted, the "assigned by AI assistants, not reviewed by BetaNYC staff" wording on the README,
captions and card, `[?]` on every low-confidence turn and `[more than one voice]` on every mixed
one, a transcript header naming the meeting's own sources, Pauline Toole labeled an advisory member
at every meeting, no audio, no file of 10 MB or more and no local paths, and no panel, word-cloud
or Q&A pages.

`test_rabrc_page.py` checks the RABRC page: it matches a fresh build, every link on it goes to a
file in the repository or an https URL, every PDF in `rabrc/documents/` is in a valid manifest and
under a meeting, every meeting is there newest first, the lede's counts and wording (past
meetings, the one not added yet, records posted by Operations, testimony credited), the Charter
summary's wording, the AI-made parts say they are not staff-reviewed, each RABRC card and README
links to it, and it makes no claim about 311. It also compiles every script with Python 3.11 when
one is installed.

`test_panels.py` checks `build_panels.py` (talk-time sums, row order, band labels, every turn drawn
once in time order and keyboard-reachable, bars inside the plot, no external resources, links and
ids, idempotence), the `panels.json` checks in `build_hearing.py`, per-hearing word cloud configs,
the built 2026-10-16 and 2026-09-30 hearings, and the fixes from the 2026-10-19 docs and numbers audits (media
link states, the top-two talk-time note, mixed-turn notes on word-cloud pages, sub-minute times).

## site_menu.py

The page frame on every page, on the New York State Design System (see check_nysds.py above), from BetaNYC's Pages template ([BetaNYC/betanyc-pages-template](https://github.com/BetaNYC/betanyc-pages-template)): `site_head(root)` links the template's `site.css`, `nav.js` and favicon, `site_header(root)` writes the blue top bar with the site menu (Transcripts, RABRC, About, Dictionary, What's changed, Report a correction; the last goes to the corrections section of `about.html`), `site_footer(root, page_rel, hearing)` writes the footer with the correction links and license line, and `to_top()` writes the "Back to top" link that ends each section (its target is the top bar, `id="top"`). The template's files are copied unchanged into `assets/template/` (its README gives the commit and hashes; never edit them). Page-specific styles stay in each builder's own `<style>`. Below 782px the template's `nav.js` folds the links behind a Menu button. `search_form(root)` puts the site's one search box at the end of the top bar (issue #73): a visually hidden label, `role="search"`, and a GET form to `search.html?q=…`, so it works without JavaScript too. It stays visible at every width; below 782px it takes its own row. `site_head()` links its styles, `assets/search.css`. See build_search.py. `test_build.py` checks the frame and the search box on every page, the template files' hashes, and (where a headless Chromium is found) real searches on `search.html`.

`test_feedback.py` checks the report-a-mistake footer links on every generated page (an email to
lab@beta.nyc with the page and hearing filled in, and the GitHub issue) against the
correction form, and that no page links a Markdown file on the site instead of its GitHub page.

`test_qa.py` checks `build_qa.py` and the built City Q&A pages (2026-10-05 and 2026-09-30): turns
inside the panel and shown once, answers verbatim, in-page links, and that each page is current.

`test_build.py` checks the 2026-10-05 hearing's built files: 830 turns, transcript prefixes, word timings inside
their turns, CSV columns and confidence values, WebVTT header and ordering, file sizes,
every relative link in `index.html`, and that speaker talk time sums to turn time; and, for
2026-09-30, that the testimony files marked not hosted are absent and linked to the Council's site.
