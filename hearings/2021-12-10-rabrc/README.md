# Report and Advisory Board Review Commission: 2021 Public Hearing

**2021-12-10, 13:00, an online video call.** Meeting page:
[www.nyc.gov](https://www.nyc.gov/site/operations/programs/rabrc.page). Video length 00:32:47.

- Watch: the Internet Archive copy has not been uploaded yet.
- Source video: [s-media.nyc.gov](https://s-media.nyc.gov/agencies/operations/rabrc/Dec-10-2021-Recording.mp4)
- All RABRC meetings and documents, and the reports the commission reviewed: [betanyc.github.io/hearings-transcripts/rabrc/](https://betanyc.github.io/hearings-transcripts/rabrc/)

This is a machine transcript. **Speaker names were assigned by AI assistants and have not
been reviewed by BetaNYC staff.** **It is not an official record.** Check the video before
quoting anyone.

## Files

| File | What it is |
|---|---|
| `hearing.json` | Machine-readable metadata: body, date, source page, video links, counts |
| `transcript/transcript.txt` | Unedited transcript, one turn per paragraph: `[HH:MM:SS] Name: text` |
| `transcript/transcript-clean.txt` | Clean verbatim: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. |
| `transcript/turns.csv`, `turns.json` | One row per speaker turn: `turn_id, start_sec, end_sec, start_hms, end_hms, speaker_name, speaker_role, confidence, deepgram_cluster, text_clean, text_unedited, mixed`. `mixed` is `true` when the speaker labels record more than one voice in the turn; the turn is credited to the person named on it |
| `transcript/words.json` | Every word with its start and end time in seconds and its `turn_id` (unedited words) |
| `transcript/captions.vtt` | WebVTT captions, speaker in a `<v>` tag, cues of 7 seconds or less |
| `speakers.csv` | One row per speaker: `speaker_name, speaker_role, category, turns, talk_seconds, first_heard_hms` |
| `documents/` | 2 documents copied from the meeting's source page plus `manifest.csv`: each document's kind, title, source URL, last-modified time (when known) and the day BetaNYC copied it. 1 more is listed in `manifest.csv` and links to the source instead of being copied here, for the reason in its `note` column |
| `media/` | Pointers to the video and the full-quality MP3 (the 16 kbps Opus audio is not published yet) |
| `lexicon.txt` | The keyterms sent to Deepgram for this hearing, with their sources |

Times are seconds from the start of the recording (00:00:00 is the first frame,
not 1:00 PM).

## Counts

- Turns: 111; speakers (name and role pairs): 10; words (unedited Deepgram transcript): 4407
- Speaker-name confidence by turn: high 94, medium 14, low 3
- Turns with no identified speaker (category `unidentified`): 2

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `board-member` | Board member | 7 |
| `council` | Council Member or Speaker | 0 |
| `council-staff` | Council staff | 0 |
| `city-official` | City official | 2 |
| `state-or-other-elected` | State or other elected | 0 |
| `ai-company` | AI company | 0 |
| `witness` | Other witness | 0 |
| `unidentified` | Unidentified | 1 |

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 2 turns are labeled Unidentified: remarks whose speaker
  neither the recording nor the meeting's documents show.
- Speaker names come from self-introductions, roll calls, Zoom name labels read from video frames, the waiver determination posted for this meeting, and voice clusters. Names were assigned by AI agents working from these sources, at BetaNYC's direction. Speaker names have not been reviewed by BetaNYC staff.
- Name spellings follow on-screen name tiles and the City's meeting documents where the transcription heard a name differently. Where those sources disagree, the label follows one of them. Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate: 25 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv`; check the video before quoting one of them.
- The one-word votes rest on roll-call order, backed by the Zoom label or the voice cluster; the clusters were unreliable for them.
- Two members are labeled `Bradley Reid` and `Zachary Pyle` here, as this meeting's waiver determination names them; the other meetings' labels say `Brad Reid` and `Zach Pyle`.
- The video has not been uploaded to the Internet Archive yet.
- The full-quality MP3 has not been published as a GitHub Release yet.
- The small Opus audio file has not been published yet.
