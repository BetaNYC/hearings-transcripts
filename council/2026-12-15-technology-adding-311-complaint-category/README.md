# NYC Council Committee on Technology: Hearing on six bills about 311 and City websites

**December 15, 2026**, 10:00 am, 250 Broadway, 8th Floor, Hearing Room 2, New York, NY. Legistar event
[22921](https://nyc.legistar.com/MeetingDetail.aspx?LEGID=22921&GID=61&G=2FD004F1-D85B-4588-A648-0A736C77D6E3). Video length 00:43:44.

- Watch: the Internet Archive copy has not been uploaded yet.
- Council's own video: [councilnyc.viebit.com](https://councilnyc.viebit.com/vod/?s=true&v=NYCC-250-8-2_261215-101454.mp4)

This is a machine transcript with speaker names added by BetaNYC. **It is not an official
record.** Check the video before quoting anyone.

## Files

| File | What it is |
|---|---|
| `hearing.json` | Machine-readable metadata: body, date, Legistar ids, video links, bills heard, counts |
| `transcript/transcript.txt` | Unedited transcript, one turn per paragraph: `[HH:MM:SS] Name: text` |
| `transcript/transcript-clean.txt` | Clean verbatim, an AI-assisted edit: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. |
| `transcript/turns.csv`, `turns.json` | One row per speaker turn: `turn_id, start_sec, end_sec, start_hms, end_hms, speaker_name, speaker_role, confidence, deepgram_cluster, text_clean, text_unedited, mixed`. `mixed` is `true` when the speaker labels record more than one voice in the turn; the turn is credited to the person named on it |
| `transcript/words.json` | Every word with its start and end time in seconds and its `turn_id` (unedited words) |
| `transcript/captions.vtt` | WebVTT captions, speaker in a `<v>` tag, cues of 7 seconds or less |
| `speakers.csv` | One row per speaker: `speaker_name, speaker_role, category, turns, talk_seconds, first_heard_hms` |
| `legistar/` | 47 documents from Legistar plus `manifest.csv` with each document's Legistar URL and last-modified time. 6 more are listed in `manifest.csv` and link to the Council's site instead of being copied here, because they include a member of the public's personal contact details |
| `media/` | 16 kbps Opus audio, and pointers to the video and the full-quality MP3 |
| `panels.json` | The hearing's parts in order: `[{panel_id, title, start_hms, end_hms, turn_ids, members:[{name, role, org}]}]`. `turn_ids` are `turn_id`s in `turns.csv`; each turn is in at most one panel |
| `panels.html` | Who spoke, panel by panel: a timeline of every turn and talk time per panel (built by `scripts/build_panels.py`) |
| `lexicon.txt` | The keyterms sent to Deepgram for this hearing, with their sources |

Times are seconds from the start of the Council's recording (00:00:00 is the first frame,
not 10:00 am).

## Bills and topics heard

| File | Subject | Lead sponsor |
|---|---|---|
| Int 0162-2026 | Adding a 311 complaint category for dog runs | Carmen De La Rosa |
| Int 0169-2026 | Creating a mobile application to support the efficient handling of 311 service requests by city employees | Eric Dinowitz |
| Int 0170-2026 | Requiring the 311 customer service center to provide live chat functionality | Eric Dinowitz |
| Int 0487-2026 | Requiring human translation of the 311 app | Sandra Ung |
| Int 0720-2026 | A top-level domain name requirement for websites maintained by city agencies | Yusef Salaam |
| Int 0852-2026 | Requiring the 311 customer service center to indicate that an agency is unable to respond to a service request or complaint and implement protocols providing proof of action | Nantasha Williams |

## Context

The committee report states that the Committee on Technology, chaired by Council Member Carmen De La Rosa, would hold a hearing on six bills (Int. No. 162, De La Rosa; Int. Nos. 169 and 170, Dinowitz; Int. No. 487, Ung; Int. No. 720, Salaam; Int. No. 852, Deputy Speaker Williams), and that those invited to testify included representatives from the Office of Technology and Innovation (OTI), the 311 Customer Service Center, and members of the public. It states that OTI manages 311's operations and technology. (Source: Committee Report, Int 0162-2026, Committee on Technology, December 15, 2026, Introduction and Background (Legistar attachment, last modified 2026-12-15), legistar/int-0162-2026-committee-report-12-15-26.docx.)

Council Members heard on the recording: Carmen De La Rosa (Council Member); Yusef Salaam (Council Member). From the speaker labels (who is heard on the recording), not the committee roster. The Council's meeting minutes list the same two as attending. Carmen De La Rosa chairs the Committee on Technology (Legistar). Council Member Sandra Ung, Int 0487's sponsor, did not attend; the chair read her statement as part of the opening (00:00:42).

## Counts

- Turns: 54; speakers (name and role pairs): 8; words (unedited Deepgram transcript): 7081
- Speaker-name confidence by turn: high 53, medium 0, low 1
- Turns with no identified speaker (category `unidentified`): 1

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `council` | Council Member or Speaker | 2 |
| `council-staff` | Council staff | 2 |
| `city-official` | City official | 1 |
| `state-or-other-elected` | State or other elected | 0 |
| `ai-company` | AI company | 0 |
| `witness` | Other witness | 2 |
| `unidentified` | Unidentified | 1 |

<!-- panels:start -->
## Who spoke, panel by panel

[`panels.html`](panels.html) shows every speaker turn on a timeline of the hearing, with the
panels as bands, and each panel's talk time by speaker, Council and witnesses side by side.
Built by `scripts/build_panels.py` from `panels.json` and `transcript/turns.csv`.
<!-- panels:end -->

<!-- wordclouds:start -->
## What each group talked about

[`wordclouds/index.html`](wordclouds/index.html) shows, for each speaker group and for some
individual speakers, the phrases they used far more than everyone else at the hearing, as a
word cloud, a bar chart and a table. Each `wordclouds/<group>.csv` (and
`wordclouds/people/<person>.csv`) lists every phrase that passed: `phrase, group_count,
others_count, z`. Built by `scripts/build_wordclouds.py`; groups and word lists are in
`scripts/meta/2026-12-15-technology-adding-311-complaint-category-wordclouds.json` (which builds on `scripts/meta/wordclouds.json`).

[`city-qa.html`](city-qa.html) lists every question Council Members asked the City's panel,
with the administration's answers from the transcript. Built by
`scripts/build_qa.py`; question headlines and follow-ups are in
`scripts/meta/2026-12-15-technology-adding-311-complaint-category-city-qa.json`.
<!-- wordclouds:end -->

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 1 turns are labeled Unidentified: short interjections, audience
  remarks, off-mic presiding remarks, and a few witnesses whose names were not audible.
- Speaker names come from self-introductions, the chair calling on people, a Zoom name label read from a video frame, written testimony, the Council's own captions, and voice clusters. Names were assigned by AI assistants working from these sources, at BetaNYC's direction. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person.
- Joe Morrisroe's name and title (Deputy Commissioner, NYC 311) follow the 2026-09-30 hearing, where they were taken from OTI's written testimony. "Lyon Amor Brave" follows the witness's Zoom name label (video frame at 00:41:30) and signed written testimony in Legistar; the transcription heard "Leon Amor Brave". "Irene Byhovsky" follows the committee report. The Council had not posted its official transcript when this was made (2026-12-26). Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate because 24 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv` and `[more than one voice]` after the name in the transcripts; check the video before quoting one of them.
- Speaker names, panels, the clean verbatim edit and the Q&A page were made by AI assistants and passed the automatic checks. A person has not yet reviewed every name and every meaning-changing edit against the video (docs/PIPELINE.md stage 8).
- "Kevin Conan" is the spelling the transcription and the Council's captions both heard when the chair called the witness. No written source confirms it.
- Turn 0 (00:00:01) is one stray sound before the hearing opens. Its speaker is not known.
- The sponsor says Int 0720-2026 gives agencies 120 days before it takes effect (00:23:59). The bill text posted in Legistar says 180 days, and the committee report says six months.
- At 00:28:09 the Deputy Commissioner offers to take something back to his colleagues; the word is not clear in the transcription ("those quest") or the captions, so the clean copy leaves it out.
- The word lists for this hearing's word clouds were not reviewed by hand. They reuse the stopwords made for the 2026-10-05 hearing.
- The video has not been uploaded to the Internet Archive yet.
- The full-quality MP3 has not been published as a GitHub Release yet.
