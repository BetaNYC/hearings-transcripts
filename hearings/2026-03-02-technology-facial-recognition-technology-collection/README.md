# NYC Council Committee on Technology: Oversight - Facial Recognition Technology and the Collection of Biometric Data

**2026-03-02, 10:00, 250 Broadway, 8th Floor, Hearing Room 2, New York, NY.** Legistar event
[22228](https://nyc.legistar.com/MeetingDetail.aspx?LEGID=22228&GID=61&G=2FD004F1-D85B-4588-A648-0A736C77D6E3). Video length 03:02:26.

- Internet Archive copy: [archive.org](https://archive.org/details/nyc-council-technology-facial-recognition-2026-03-02) (The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.)
- Council's own video: [councilnyc.viebit.com](https://councilnyc.viebit.com/vod/?s=true&v=NYCC-250-8-2_260302-101149.mp4)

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
| `legistar/` | 26 documents from Legistar plus `manifest.csv` with each document's Legistar URL and last-modified time |
| `media/` | 16 kbps Opus audio, and pointers to the video and the full-quality MP3 |
| `panels.json` | The hearing's parts in order: `[{panel_id, title, start_hms, end_hms, turn_ids, members:[{name, role, org}]}]`. `turn_ids` are `turn_id`s in `turns.csv`; each turn is in at most one panel |
| `panels.html` | Who spoke, panel by panel: a timeline of every turn and talk time per panel (built by `scripts/build_panels.py`) |
| `lexicon.txt` | The keyterms sent to Deepgram for this hearing, with their sources |

Times are seconds from the start of the Council's recording (00:00:00 is the first frame,
not 10:00 AM).

## Bills and topics heard

Oversight topic: T2026-1164, Oversight - Facial Recognition Technology and the Collection of Biometric Data.

| File | Subject | Lead sponsor |
|---|---|---|
| Int 0213-2026 | Prohibiting places or providers of public accommodation from using biometric recognition technology and protecting any biometric identifier information collected | Shahana Hanif |
| Int 0428-2026 | Limiting the use of facial recognition technology in residential buildings | Pierina Sanchez |

## Context

The committee report states that the Committee on Technology would hold an oversight hearing on facial recognition technology and the collection of biometric data, and hear Proposed Int. No. 213-A (Hanif), on prohibiting places or providers of public accommodation from using biometric recognition technology, and Int. No. 428 (Pierina Sanchez), on limiting the use of facial recognition technology in residential buildings. It states that those invited to testify included representatives from the Office of Technology and Innovation (OTI), the Department of Housing Preservation and Development (HPD) and the Department of Consumer and Worker Protection (DCWP), industry representatives and experts, and others. (Source: Committee Report, T2026-1164, Committee on Technology, March 2, 2026, Introduction (Legistar attachment, last modified 2026-03-02), legistar/t2026-1164-committee-report.docx.)

Council Members heard on the recording: Carmen De La Rosa (Council Member); Shahana Hanif (Council Member); Pierina Sanchez (Council Member). From the speaker labels (who is heard on the recording), not the committee roster. Carmen De La Rosa chairs the Committee on Technology (Legistar). Public Advocate Jumaane Williams also spoke.

## Counts

- Turns: 277; speakers (name and role pairs): 22; words (unedited Deepgram transcript): 29454
- Speaker-name confidence by turn: high 247, medium 26, low 4
- Turns with no identified speaker (category `unidentified`): 3

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `council` | Council Member or Speaker | 3 |
| `council-staff` | Council staff | 2 |
| `city-official` | City official | 2 |
| `state-or-other-elected` | State or other elected | 1 |
| `ai-company` | AI company | 0 |
| `witness` | Other witness | 12 |
| `unidentified` | Unidentified | 2 |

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
`scripts/meta/2026-03-02-technology-facial-recognition-technology-collection-wordclouds.json` (which builds on `scripts/meta/wordclouds.json`).

[`city-qa.html`](city-qa.html) lists every question Council Members asked the City's panel,
with the administration's answers from the transcript. Built by
`scripts/build_qa.py`; question headlines and follow-ups are in
`scripts/meta/2026-03-02-technology-facial-recognition-technology-collection-city-qa.json`.
<!-- wordclouds:end -->

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 3 turns are labeled Unidentified: short interjections, audience
  remarks, off-mic presiding remarks, and a few witnesses whose names were not audible.
- Speaker names come from self-introductions, the chair calling on people, the Council's own captions, the Council's official transcript and its list of appearances, and voice clusters. Names were assigned by AI agents working from these sources, at BetaNYC's direction. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person.
- Witness names and affiliations follow the list of appearances in the Council's official transcript (Legistar attachment "Hearing Transcript"), which was also used as a second source for names and disputed words. "Michele Anne Blondmonville" follows that list. Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate: 50 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv`; check the video before quoting one of them.
- Speaker names, panels and the clean verbatim edit are AI drafts that passed the automatic checks (scripts/hearing_drafts.py, on the open pull request #26). A person has not yet reviewed every name and every meaning-changing edit against the video (docs/PIPELINE.md stage 8).
- Turn 270 (02:55:09) is labeled "Unidentified Witness": the official transcript gives these words ("Thank you") to a member of the public, but Deepgram puts them in the chair's voice cluster, so the name is not published for this turn.
- Turn 140 (Nina Lashkajian, "Okay") is low confidence: the official transcript gives her these words, but Deepgram groups the turn with the previous witness's voice.
- The word lists for this hearing's word clouds were not reviewed by hand. They reuse the stopwords made for the 2026-10-05 hearing.
- The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.
