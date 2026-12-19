# Report and Advisory Board Review Commission, May 19, 2021: Public Meeting #8

**May 19, 2021**, 3:00 pm to 4:00 pm, an online video call. Meeting page:
[www.nyc.gov](https://www.nyc.gov/site/operations/programs/rabrc.page). Video length 00:16:24.

- Watch: the Internet Archive copy has not been uploaded yet.
- Source video: [s-media.nyc.gov](https://s-media.nyc.gov/agencies/operations/rabrc/May-19-2021-Recording.mp4)
- All RABRC meetings and documents, and the reports the commission reviewed: [betanyc.github.io/hearings-transcripts/rabrc/](https://betanyc.github.io/hearings-transcripts/rabrc/)

This is a machine transcript. **Speaker names were assigned by AI assistants and have not
been reviewed by BetaNYC staff.** **It is not an official record.** Check the recording before
quoting anyone.

## Files

| File | What it is |
|---|---|
| `hearing.json` | Machine-readable metadata: body, date, source page, video links, counts |
| `transcript/transcript.txt` | Unedited transcript, one turn per paragraph: `[HH:MM:SS] Name: text` |
| `transcript/transcript-clean.txt` | Clean verbatim, an AI-assisted edit: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. |
| `transcript/turns.csv`, `turns.json` | One row per speaker turn: `turn_id, start_sec, end_sec, start_hms, end_hms, speaker_name, speaker_role, confidence, deepgram_cluster, text_clean, text_unedited, mixed`. `mixed` is `true` when the speaker labels record more than one voice in the turn; the turn is credited to the person named on it |
| `transcript/words.json` | Every word with its start and end time in seconds and its `turn_id` (unedited words) |
| `transcript/captions.vtt` | WebVTT captions, speaker in a `<v>` tag, cues of 7 seconds or less |
| `speakers.csv` | One row per speaker: `speaker_name, speaker_role, category, turns, talk_seconds, first_heard_hms` |
| `documents/` | 0 documents copied from the meeting's source page plus `manifest.csv`: each document's kind, title, source URL, last-modified time (when known) and the day BetaNYC copied it. 1 more is listed in `manifest.csv` and links to the source instead of being copied here, for the reason in its `note` column |
| `media/` | Pointers to the video and the full-quality MP3 (the 16 kbps Opus audio is not published yet) |
| `lexicon.txt` | The keyterms sent to Deepgram for this meeting, with their sources |

Times are seconds from the start of the recording (00:00:00 is the first frame,
not 3:00 pm).

## Counts

- Turns: 27; speakers (name and role pairs): 5; words (unedited Deepgram transcript): 2017
- Speaker-name confidence by turn: high 23, medium 2, low 2
- Turns with no identified speaker (category `unidentified`): 2

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
| `board-member` | Board or advisory member | 3 |
| `city-official` | City official | 1 |
| `unidentified` | Unidentified | 1 |

## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- 2 turns are labeled Unidentified: remarks whose speaker
  neither the recording nor the meeting's documents show.
- Speaker names come from the Zoom active-speaker label read from video frames, who was addressed by name, and voice clusters (there were no introductions and no documents were posted for this meeting). Names were assigned by AI assistants working from these sources, at BetaNYC's direction. Speaker names have not been reviewed by BetaNYC staff.
- Name spellings follow on-screen name tiles and the City's meeting documents where the transcription heard a name differently. Where those sources disagree, the label follows one of them. Corrections are welcome as GitHub issues.
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate because 4 turns contain two voices. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn. They are marked `mixed` in `turns.csv` and `[more than one voice]` after the name in the transcripts; check the video before quoting one of them.
- Nobody in this recording states their agency, so John Russell and Brad Reid are labeled `RABRC member` without the appointing office. Other meetings' documents list them for the City Council.
- Pauline Toole is labeled `RABRC advisory member, DORIS`, as other meetings' documents list her (DORIS Commissioner, an advisory member). In this recording the agenda slide (00:02:26) names a DORIS recommendation, which she presents for her agency.
- The video has not been uploaded to the Internet Archive yet.
- The full-quality MP3 has not been published as a GitHub Release yet.
- The small Opus audio file has not been published yet.
