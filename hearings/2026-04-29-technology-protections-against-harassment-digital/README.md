# NYC Council Committee on Women and Gender Equity, jointly with the Committee on Technology: Oversight - Protections against harassment in digital and physical spaces for women and gender expansive people

**2026-04-29, 10:00, Committee Room, City Hall, New York, NY.** Legistar event
[22393](https://nyc.legistar.com/MeetingDetail.aspx?LEGID=22393&GID=61&G=2FD004F1-D85B-4588-A648-0A736C77D6E3). Video length 01:09:10.

- Internet Archive copy: [archive.org](https://archive.org/details/nyc-council-women-gender-equity-technology-harassment-2026-04-29) (The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.)
- Council's own video: [councilnyc.viebit.com](https://councilnyc.viebit.com/vod/?s=true&v=NYCC-PV-CH-COM_260429-101752.mp4)

This is a machine transcript with speaker names added by BetaNYC. **It is not an official
record.** Check the video before quoting anyone.

## Files

| File | What it is |
|---|---|
| `hearing.json` | Machine-readable metadata: body, date, Legistar ids, video links, bills heard, counts |
| `transcript/transcript.txt` | Unedited transcript, one turn per paragraph: `[HH:MM:SS] Name: text` |
| `transcript/transcript-clean.txt` | Clean verbatim: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. |
| `transcript/turns.csv`, `turns.json` | One row per speaker turn: `turn_id, start_sec, end_sec, start_hms, end_hms, speaker_name, speaker_role, confidence, deepgram_cluster, text_clean, text_unedited, mixed`. `mixed` is `true` when the speaker labels record more than one voice in the turn; the turn is credited to the person named on it |
| `transcript/words.json` | Every word with its start and end time in seconds and its `turn_id` (unedited words) |
| `transcript/captions.vtt` | WebVTT captions, speaker in a `<v>` tag, cues of 7 seconds or less |
| `speakers.csv` | One row per speaker: `speaker_name, speaker_role, category, turns, talk_seconds, first_heard_hms` |
| `legistar/` | 61 documents from Legistar plus `manifest.csv` with each document's Legistar URL and last-modified time |
| `media/` | 16 kbps Opus audio, and pointers to the video and the full-quality MP3 |
| `panels.json` | The hearing's parts in order: `[{panel_id, title, start_hms, end_hms, turn_ids, members:[{name, role, org}]}]`. `turn_ids` are `turn_id`s in `turns.csv`; each turn is in at most one panel |
| `panels.html` | Who spoke, panel by panel: a timeline of every turn and talk time per panel (built by `scripts/build_panels.py`) |
| `lexicon.txt` | The keyterms sent to Deepgram for this hearing, with their sources |

Times are seconds from the start of the Council's recording (00:00:00 is the first frame,
not 10:00 AM).

## Bills and topics heard

Oversight topic: T2026-1644, Oversight - Protections against harassment in digital and physical spaces for women and gender expansive people.

| File | Subject | Lead sponsor |
|---|---|---|
| Int 0884-2026 | Reporting on efforts to combat sexual harassment and equal employment opportunity violations at city agencies, and to repeal local law number 101 for the year 2018 | Nantasha Williams |
| Res 0099-2026 | Declaring May 28 as Menstrual Hygiene Day | Farah Louis |
| Res 0250-2026 | Calling on the State to protect LGBTQ+ young people in K-12 schools, as called for in GLSEN’s 2023-2024 “Rise Up for Youth” campaign | Crystal Hudson |
| Res 0251-2026 | Calling on Congress to pass the LGBTQIA+ package of legislation currently before Congress | Crystal Hudson |
| Res 0252-2026 | Celebrating the contributions of Marsha P. Johnson and Sylvia Rivera to the LGBTQ+ rights movement in the United States | Crystal Hudson |
| Res 0352-2026 | Calling on Congress to pass the DEFIANCE Act of 2025 (H.R. 3562) | Amanda Farías |
| Res 0393-2026 | Calling on Congress to pass Virginia’s Law (H.R.7467/S.3815) | Amanda Farías |
| Res 0449-2026 | Calling on the State to pass the CREEP (ceasing repeated and extremely egregious predatory) Behavior Act (S.3394-A/A.3226-A) | Sandra Ung |

## Context

The committee report states that the Committee on Women and Gender Equity, chaired by Council Member Amanda Farías, and the Committee on Technology, chaired by Council Member Carmen De La Rosa, would hold a joint oversight hearing on protections against harassment in digital and physical spaces for women and gender expansive people, and hear one bill (then Preconsidered T2026-1761, Deputy Speaker Nantasha Williams; now Int 0884-2026) and seven resolutions. It states that those invited to testify included representatives from the Mayor's Office to End Domestic and Gender-Based Violence (ENDGBV), as well as advocates, researchers and other interested stakeholders. (Source: Committee Report, T2026-1644, Committee on Women and Gender Equity jointly with the Committee on Technology, April 29, 2026, Introduction (Legistar attachment, last modified 2026-04-28), legistar/t2026-1644-committee-report.docx.)

Council Members heard on the recording: Amanda Farías (Council Member); Carmen De La Rosa (Council Member); Kevin Riley (Council Member); Shirley Aldebol (Council Member). From the speaker labels (who is heard on the recording), not the committee roster. Amanda Farías chairs the Committee on Women and Gender Equity and Carmen De La Rosa the Committee on Technology (Legistar). The Council's video is filed under the Committee on Women and Gender Equity's meeting; the Legistar documents here are from the Committee on Technology's meeting (event 22393).

## Counts

- Turns: 86; speakers (name and role pairs): 14; words (unedited Deepgram transcript): 11314
- Speaker-name confidence by turn: high 81, medium 3, low 2
- Turns with no identified speaker (category `unidentified`): 1

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `council` | Council Member or Speaker | 4 |
| `council-staff` | Council staff | 2 |
| `city-official` | City official | 2 |
| `state-or-other-elected` | State or other elected | 0 |
| `ai-company` | AI company | 0 |
| `witness` | Other witness | 5 |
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
`scripts/meta/2026-04-29-technology-protections-against-harassment-digital-wordclouds.json` (which builds on `scripts/meta/wordclouds.json`).

[`city-qa.html`](city-qa.html) lists every question Council Members asked the City's panel,
with the administration's answers from the transcript. Built by
`scripts/build_qa.py`; question headlines and follow-ups are in
`scripts/meta/2026-04-29-technology-protections-against-harassment-digital-city-qa.json`.
<!-- wordclouds:end -->

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 1 turns are labeled Unidentified: short interjections, audience
  remarks, off-mic presiding remarks, and a few witnesses whose names were not audible.
- Speaker names come from self-introductions, the chair calling on people, the Council's own captions, the Council's official transcript and its list of appearances, and voice clusters. Names were assigned by AI agents working from these sources, at BetaNYC's direction. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person.
- Witness names and affiliations follow the list of appearances in the Council's official transcript (Legistar attachment "Hearing Transcript"), which was also used as a second source for names and disputed words. Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate: 14 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv`; check the video before quoting one of them.
- Speaker names, panels and the clean verbatim edit are AI drafts that passed the automatic checks (scripts/hearing_drafts.py, on the open pull request #26). A person has not yet reviewed every name and every meaning-changing edit against the video (docs/PIPELINE.md stage 8).
- The witness from the Ali Forney Center gave one name, Galloway, at the hearing and in the official transcript's list of appearances, so the label is "Galloway".
- The word lists for this hearing's word clouds were not reviewed by hand. They reuse the stopwords made for the 2026-10-05 hearing.
- The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.
