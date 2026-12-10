# NYC Council Committee on Technology, jointly with the Committees on Public Safety, Fire and Emergency Management, and Governmental Operations, State & Federal Legislation: Oversight - Examining New York City’s 911 Emergency System Outage

**2026-09-09, 10:00, Council Chambers, City Hall, New York, NY.** Legistar event
[22696](https://nyc.legistar.com/MeetingDetail.aspx?LEGID=22696&GID=61&G=2FD004F1-D85B-4588-A648-0A736C77D6E3). Video length 03:11:26.

- Internet Archive copy: [archive.org](https://archive.org/details/nyc-council-technology-911-outage-2026-09-09) (The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.)
- Council's own video: [councilnyc.viebit.com](https://councilnyc.viebit.com/vod/?s=true&v=NYCC-PV-CH-CHA_260909-102709.mp4)

This is a machine transcript with speaker names added by BetaNYC. **It is not an official
record.** Check the video before quoting anyone.

BetaNYC, which built these pages, submitted written testimony for this hearing (in the Council's hearing testimony attachment). It did not speak at the hearing.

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
| `legistar/` | 4 documents from Legistar plus `manifest.csv` with each document's Legistar URL and last-modified time. 1 more are listed in `manifest.csv` and link to the Council's site instead of being copied here, because they include a member of the public's personal contact details |
| `media/` | 16 kbps Opus audio, and pointers to the video and the full-quality MP3 |
| `panels.json` | The hearing's parts in order: `[{panel_id, title, start_hms, end_hms, turn_ids, members:[{name, role, org}]}]`. `turn_ids` are `turn_id`s in `turns.csv`; each turn is in at most one panel |
| `panels.html` | Who spoke, panel by panel: a timeline of every turn and talk time per panel (built by `scripts/build_panels.py`) |
| `lexicon.txt` | The keyterms sent to Deepgram for this hearing, with their sources |

Times are seconds from the start of the Council's recording (00:00:00 is the first frame,
not 10:00 AM).

## Bills and topics heard

Oversight topic: T2026-2481, Oversight - Examining New York City’s 911 Emergency System Outage.

No bills were on the agenda; this was an oversight hearing only.

## Context

The committee report states that the Committee on Technology, chaired by Council Member Carmen De La Rosa, jointly with the Committee on Public Safety (Oswald Feliz), the Committee on Fire and Emergency Management (Joann Ariola) and the Committee on Governmental Operations, State & Federal Legislation (Gale Brewer), would hold an oversight hearing examining New York City's 911 emergency system outage. It states that on August 18, 2026 about 1,700 calls failed to reach the Bronx Public Safety Answering Center (PSAC II), and that among those invited to testify were representatives from OTI, the NYPD, the FDNY, relevant stakeholders and community members. (Source: Committee Report, T2026-2481, Committee on Technology jointly with three committees, September 9, 2026, Introduction and "The August 18 Outage" (Legistar attachment, last modified 2026-09-09), legistar/t2026-2481-committee-report.docx.)

Council Members heard on the recording: Carmen De La Rosa (Council Member); Joann Ariola (Council Member); Oswald Feliz (Council Member); Gale Brewer (Council Member); Phil Wong (Council Member); Frank Morano (Council Member); Shahana Hanif (Council Member); Shaun Abreu (Council Member); Susan Zhuang (Council Member); Althea Stevens (Council Member); Virginia Maloney (Council Member); Kevin Riley (Council Member); Lincoln Restler (Council Member). From the speaker labels (who is heard on the recording), not the committee roster. Carmen De La Rosa chairs the Committee on Technology (Legistar). Shaun Abreu is the Council's Majority Leader (Legistar).

## Counts

- Turns: 383; speakers (name and role pairs): 25; words (unedited Deepgram transcript): 28695
- Speaker-name confidence by turn: high 347, medium 32, low 4
- Turns with no identified speaker (category `unidentified`): 4

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `council` | Council Member or Speaker | 13 |
| `council-staff` | Council staff | 2 |
| `city-official` | City official | 6 |
| `state-or-other-elected` | State or other elected | 0 |
| `ai-company` | AI company | 0 |
| `witness` | Other witness | 3 |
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
`scripts/meta/2026-09-09-technology-911-emergency-system-outage-wordclouds.json` (which builds on `scripts/meta/wordclouds.json`).

[`city-qa.html`](city-qa.html) lists every question Council Members asked the City's panel,
with the administration's answers from the transcript. Built by
`scripts/build_qa.py`; question headlines and follow-ups are in
`scripts/meta/2026-09-09-technology-911-emergency-system-outage-city-qa.json`.
<!-- wordclouds:end -->

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 4 turns are labeled Unidentified: short interjections, audience
  remarks, off-mic presiding remarks, and a few witnesses whose names were not audible.
- Speaker names come from self-introductions, the chair calling on people, the Council's own captions, the Council's official transcript and its list of appearances, and voice clusters. Names were assigned by AI agents working from these sources, at BetaNYC's direction. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person.
- Witness names and titles follow the list of appearances in the Council's official transcript (Legistar attachment "Hearing Transcript"), which was also used as a second source for names and disputed words. "Michele Blondmonville" follows that list for this hearing (she says "Michele Ann" when she introduces herself). Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate: 82 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv`; check the video before quoting one of them.
- Speaker names, panels and the clean verbatim edit are AI drafts that passed the automatic checks (scripts/hearing_drafts.py, on the open pull request #26). A person has not yet reviewed every name and every meaning-changing edit against the video (docs/PIPELINE.md stage 8).
- Turns 264 and 266 (02:18:12, 02:19:11) are labeled Council Member Lincoln Restler. BetaNYC staff checked them against the video on 2026-12-09, and the label is right. The official transcript heads them COUNCIL MEMBER RILEY.
- The Majority Leader is called only "Abreu" at the hearing; his first name, Shaun, comes from the Legistar roster.
- Lincoln Restler and Shaun Abreu are not in the official transcript's list of Council Members present; the meeting minutes list both.
- The word lists for this hearing's word clouds were not reviewed by hand. They reuse the stopwords made for the 2026-10-05 hearing.
- The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.
