# NYC Council Committee on Education, jointly with the Committee on Technology: Oversight - Artificial Intelligence, Student Data, and Privacy in NYC Public Schools

**2026-06-24, 13:00, Council Chambers, City Hall, New York, NY.** Legistar event
[22555](https://nyc.legistar.com/MeetingDetail.aspx?LEGID=22555&GID=61&G=2FD004F1-D85B-4588-A648-0A736C77D6E3). Video length 05:09:27.

- Internet Archive copy: [archive.org](https://archive.org/details/nyc-council-education-technology-ai-student-data-2026-06-24) (The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.)
- Council's own video: [councilnyc.viebit.com](https://councilnyc.viebit.com/vod/?s=true&v=NYCC-PV-CH-CHA_260624-130421.mp4)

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
| `legistar/` | 52 documents from Legistar plus `manifest.csv` with each document's Legistar URL and last-modified time. 6 more are listed in `manifest.csv` and link to the Council's site instead of being copied here, because they include a member of the public's personal contact details |
| `media/` | 16 kbps Opus audio, and pointers to the video and the full-quality MP3 |
| `panels.json` | The hearing's parts in order: `[{panel_id, title, start_hms, end_hms, turn_ids, members:[{name, role, org}]}]`. `turn_ids` are `turn_id`s in `turns.csv`; each turn is in at most one panel |
| `panels.html` | Who spoke, panel by panel: a timeline of every turn and talk time per panel (built by `scripts/build_panels.py`) |
| `lexicon.txt` | The keyterms sent to Deepgram for this hearing, with their sources |

Times are seconds from the start of the Council's recording (00:00:00 is the first frame,
not 1:00 PM).

## Bills and topics heard

Oversight topic: T2026-2085, Oversight - Artificial Intelligence, Student Data, and Privacy in NYC Public Schools.

| File | Subject | Lead sponsor |
|---|---|---|
| Int 0412-2026 | Requiring the disclosure of school admissions policies and procedures | Kevin Riley |
| Int 0684-2026 | Study on how language access needs and geographic location affect access to early elementary gifted and talented programs | Susan Zhuang |
| Int 0853-2026 | Requiring a study on how social and economic factors affect access to special education programs and services | Susan Zhuang |
| Int 0959-2026 | Annual reporting on algorithmic tools approved for use in schools | Eric Dinowitz |
| Int 0960-2026 | Quarterly reporting on data breaches of algorithmic tools in schools | Eric Dinowitz |

## Context

The committee report states that the Committee on Education, chaired by Council Member Eric Dinowitz, and the Committee on Technology, chaired by Council Member Carmen De La Rosa, would hold an oversight hearing on artificial intelligence, student data and privacy in NYC Public Schools, and hear five bills: Int. No. 412 (Riley), Int. No. 684 and Int. No. 853 (Zhuang), and two preconsidered bills by Dinowitz on algorithmic tools in schools (now Int 0959-2026 and Int 0960-2026). It states that those invited to testify included representatives from the Department of Education and the Office of Technology and Innovation, industry representatives and experts, advocacy and legal organizations, students, parents, educators, unions and other members of the public. (Source: Committee Report, T2026-2085, Committee on Education jointly with the Committee on Technology, June 24, 2026, Introduction (Legistar attachment), legistar/t2026-2085-committee-report.docx.)

Council Members heard on the recording: Eric Dinowitz (Council Member); Carmen De La Rosa (Council Member); Susan Zhuang (Council Member); Alexa Avilés (Council Member); Phil Wong (Council Member); Shahana Hanif (Council Member); Jennifer Gutiérrez (Council Member); Rita Joseph (Council Member); Virginia Maloney (Council Member). From the speaker labels (who is heard on the recording), not the committee roster. Eric Dinowitz chairs the Committee on Education and Carmen De La Rosa the Committee on Technology (Legistar). The Council's video is filed under the Committee on Education's meeting; the Legistar documents here are from the Committee on Technology's meeting (event 22555).

## Counts

- Turns: 488; speakers (name and role pairs): 63; words (unedited Deepgram transcript): 48116
- Speaker-name confidence by turn: high 409, medium 70, low 9
- Turns with no identified speaker (category `unidentified`): 3

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `council` | Council Member or Speaker | 9 |
| `council-staff` | Council staff | 1 |
| `city-official` | City official | 10 |
| `state-or-other-elected` | State or other elected | 0 |
| `ai-company` | AI company | 0 |
| `witness` | Other witness | 41 |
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
`scripts/meta/2026-06-24-technology-artificial-intelligence-student-data-wordclouds.json` (which builds on `scripts/meta/wordclouds.json`).

[`city-qa.html`](city-qa.html) lists every question Council Members asked the City's panel,
with the administration's answers from the transcript. Built by
`scripts/build_qa.py`; question headlines and follow-ups are in
`scripts/meta/2026-06-24-technology-artificial-intelligence-student-data-city-qa.json`.
<!-- wordclouds:end -->

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 3 turns are labeled Unidentified: short interjections, audience
  remarks, off-mic presiding remarks, and a few witnesses whose names were not audible.
- Speaker names come from self-introductions, the chair calling on people, the Council's own captions, the Council's official transcript and its list of appearances, and voice clusters. Names were assigned by AI agents working from these sources, at BetaNYC's direction. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person.
- Witness names follow the list of appearances in the Council's official transcript (Legistar attachment "Hearing Transcript"), which was also used as a second source for names and disputed words; affiliations follow what each witness said at the hearing. "Michelle Blomingville" follows that list for this hearing. Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate: 90 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv`; check the video before quoting one of them.
- Speaker names, panels and the clean verbatim edit are AI drafts that passed the automatic checks (scripts/hearing_drafts.py, on the open pull request #26). A person has not yet reviewed every name and every meaning-changing edit against the video (docs/PIPELINE.md stage 8).
- Turns 197, 315, 317 and 319 (02:02:10, 02:50:01, 02:51:28, 02:52:25) are labeled Tara Carrozza (NYC Public Schools). BetaNYC staff checked them against the video on 2026-12-09, and the label is right. The official transcript gives these words to other NYC Public Schools witnesses (Suzanne Sanchez, Miatheresa Pate, Veronica Chellar).
- Turn 397 (03:44:54) is labeled Travis Proof (Fordham University). BetaNYC staff checked it against the video on 2026-12-09, and the label is right. The official transcript gives these words to Edgar Troudt.
- Lisbeth Lucero said at the hearing that she spoke for the Urban Assembly; the official transcript's list of appearances lists her under MOUSE. Her label follows what she said.
- The witness from the Alliance for Quality Education gave one name, Kaiser, at the hearing and in the list of appearances, so the label is "Kaiser".
- The word lists for this hearing's word clouds were not reviewed by hand. They reuse the stopwords made for the 2026-10-05 hearing.
- The Internet Archive copy is still being processed and may not play yet; until it does, watch the Council's video.
