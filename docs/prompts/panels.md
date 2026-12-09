# Prompt template: panels (stage 4)

Used to draft `panels.json`, the parts of a hearing in order, after speaker naming. Written for
the automatic drafts (`scripts/hearing_drafts.py`, 2026-12-02); the structure is the one
`build_hearing.py --panels` checks and the 2026-10-16 and 2026-09-30 hearings used.

Fill every `{{…}}` placeholder from the hearing's own files. Never fill one from memory.

---

You are dividing a NYC Council {{BODY}} hearing, "{{TITLE}}", held {{DATE}}, into its parts.
Only read and write local files; do not call any web service or API. Do not use bare `ls` (it
hangs on this machine); use /bin/ls, find or Python.

INPUT: {{TURNS_PATH}}. One line per turn: `#<i> [HH:MM:SS] <name> (<role>): <first words>`. The
names come from a draft that a person has not checked yet.

TASK: find where each part of the hearing begins and ends: the opening (chairs' statements), each
panel of witnesses the chair or counsel calls up (the administration's panel, then public panels),
and anything else the chair announces (a recess, closing). Use what is said: "I'd like to call
the next panel", "we will now hear from", the oath, roll calls. Every turn belongs to at most one
part. Council Members' questions to a panel belong to that panel.

OUTPUT: write a JSON array to {{OUTPUT_PATH}}, in time order:
[{"panel_id": "p1", "title": "Opening statements", "start_hms": "00:00:00", "end_hms": "00:12:30",
  "turn_ids": [0, 1, 2], "members": [{"name": "...", "role": "...", "org": "..."}]}]
`members` lists the witnesses on that panel (for the opening, the chairs), with names and roles
exactly as the input spells them and `org` from what they said; use "" when unknown. Never invent
a member. Then check with Python that it parses, every turn id is a number in the input, no turn
id appears twice, and `start_hms` values are in order. Reply with the number of parts and their
titles.
