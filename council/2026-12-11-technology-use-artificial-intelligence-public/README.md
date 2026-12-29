# NYC Council Committee on Technology, jointly with the Committee on Health and the Committee on Hospitals: Oversight - The Use of Artificial Intelligence in Public Health and Healthcare

**December 11, 2026**, 10:00 am, 250 Broadway, 8th Floor, Hearing Room 3, New York, NY. Legistar event
[22929](https://nyc.legistar.com/MeetingDetail.aspx?LEGID=22929&GID=61&G=2FD004F1-D85B-4588-A648-0A736C77D6E3). Video length 02:52:10.

- Watch: the Internet Archive copy has not been uploaded yet.
- Council's own video: [councilnyc.viebit.com](https://councilnyc.viebit.com/vod/?s=true&v=NYCC-250-8-3_261211-100904.mp4)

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
| `legistar/` | 9 documents from Legistar plus `manifest.csv` with each document's Legistar URL and last-modified time. 3 more are listed in `manifest.csv` and link to the Council's site instead of being copied here, because they include a member of the public's personal contact details |
| `media/` | Pointers to the video and the full-quality MP3 (the 16 kbps Opus audio is not published yet) |
| `panels.json` | The hearing's parts in order: `[{panel_id, title, start_hms, end_hms, turn_ids, members:[{name, role, org}]}]`. `turn_ids` are `turn_id`s in `turns.csv`; each turn is in at most one panel |
| `panels.html` | Who spoke, panel by panel: a timeline of every turn and talk time per panel (built by `scripts/build_panels.py`) |
| `lexicon.txt` | The keyterms sent to Deepgram for this hearing, with their sources |

Times are seconds from the start of the Council's recording (00:00:00 is the first frame,
not 10:00 am).

## Bills and topics heard

Oversight topic: T2026-2980, Oversight - The Use of Artificial Intelligence in Public Health and Healthcare.

| File | Subject | Lead sponsor |
|---|---|---|
| Res 0777-2026 | Calling on the Centers for Medicare & Medicaid Services to approve New York State's request for a five-year extension of its Medicaid Section 1115 Demonstration Waiver, including continued support for the Social Care Network program | Lynn Schulman |
| Res 0778-2026 | Calling on the United States Congress to pass and the President to sign H.R. 11193, known as the Patients Before Algorithms Act | Lynn Schulman |

## Context

The committee report states that the Committee on Health, chaired by Council Member Lynn Schulman, the Committee on Hospitals, chaired by Council Member Mercedes Narcisse, and the Committee on Technology, chaired by Council Member Carmen De La Rosa, would hold a hearing on the use of artificial intelligence in public health and healthcare, and on two resolutions sponsored by Council Member Schulman. (Source: Committee Report, T2026-2980, December 11, 2026, Introduction (Legistar attachment, last modified 2026-12-11), legistar/t2026-2980-committee-report.docx.)

Council Members heard on the recording: Lynn Schulman (Council Member); Mercedes Narcisse (Council Member); Carmen De La Rosa (Council Member); Selvena Brooks-Powers (Council Member); Jennifer Gutiérrez (Council Member); Shirley Aldebol (Council Member). From the speaker labels (who is heard on the recording), not the committee roster. The Council's meeting minutes also list Council Members Ariola, Epstein, Felder, Hanif, Marte and Wilson as attending, and list Riley as absent and Won as on medical leave. The chair also greeted Council Members Gennaro and Farías, whom the minutes do not list. Schulman chairs the Committee on Health, Narcisse the Committee on Hospitals and De La Rosa the Committee on Technology.

## Counts

- Turns: 249; speakers (name and role pairs): 31; words (unedited Deepgram transcript): 26537
- Speaker-name confidence by turn: high 237, medium 5, low 7
- Turns with no identified speaker (category `unidentified`): 6

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `council` | Council Member or Speaker | 6 |
| `council-staff` | Council staff | 2 |
| `city-official` | City official | 1 |
| `state-or-other-elected` | State or other elected | 0 |
| `ai-company` | AI company | 0 |
| `witness` | Other witness | 19 |
| `unidentified` | Unidentified | 3 |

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
`scripts/meta/2026-12-11-technology-use-artificial-intelligence-public-wordclouds.json` (which builds on `scripts/meta/wordclouds.json`).
<!-- wordclouds:end -->

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 6 turns are labeled Unidentified: short interjections, audience
  remarks, off-mic presiding remarks, and a few witnesses whose names were not audible.
- Speaker names come from self-introductions, the chair calling on people, name plates and Zoom name labels read from video frames, the Council's meeting minutes, written testimony, the Council's own captions, and voice clusters. Names were assigned by AI assistants working from these sources, at BetaNYC's direction. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person.
- Names follow each witness's written testimony in Legistar where there is one: Ammu Menon, Jeffrey Yoskowitz (the transcription heard "Oskowitz"), Mercy Mallari ("Mallory"), Erin DuPree, Zachariah Hennessey, Ajeet Singh, Donna Kiel, Brigit Cann, Alexandra Dahlberg, Devon Price, Meghan Peterson, Lyon Amor Brave, JP Pollak and Demetre Daskalakis ("Dmitry"). Joseph Conte follows the Zoom name label at 02:42:50 ("Conti"). No written source was found for Anna Myers, Victoria Bedell, Eric Diaz, Damian Archbold or Leon Crane: those are the spellings the transcription heard, checked against the Council's captions, which disagree on Bedell ("Beadle") and Archbold (the chair read "Archibald"). The Council had not posted its official transcript when this was made (2026-12-29). Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate because 104 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv` and `[more than one voice]` after the name in the transcripts; check the video before quoting one of them.
- Speaker names, panels and the clean verbatim edit were made by AI assistants and passed the automatic checks, and a second AI assistant compared the clean copy with the unedited one. A person has not yet reviewed every name and every meaning-changing edit against the video (docs/PIPELINE.md stage 8).
- A Department of Health and Mental Hygiene (DOHMH) representative read the department's testimony (00:23:04). The chair did not give a name, so the turn is labeled Unidentified Witness.
- Council staff named in the opening statements follow the committee report where it lists them. "Frey Familia" (00:10:06), "Sammy New", "Jonathan Boucher" and "Kevin McAleer" (00:00:56) and "Hailey Bundridge" (00:56:43) are as the transcription heard them, with no written source.
- At 02:33:04 a witness cites a 2017 report whose name is not clear in the transcription ("Neisner") or the captions, so the clean copy marks it [inaudible]. Other unclear words are marked the same way.
- There is no "What the City said" page for this hearing yet.
- The word lists for this hearing's word clouds were not reviewed by hand. They reuse the stopwords made for the 2026-10-05 hearing.
- The video has not been uploaded to the Internet Archive yet.
- The full-quality MP3 has not been published as a GitHub Release yet.
- The small Opus audio file has not been published yet.
