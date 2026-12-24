# Where Logic files go: ~/logic-work for temporary work, one folder per song for project copies (user rule, 2026-12-24)

Mind map node `rule-logic-file-locations`.

The user, 2026-12-24: the Logic folder is only for projects and their audio; no temporary files there and none in iCloud.

- `~/logic-work/<song>/mix vN`, `master vN`, `throwaway/`: bounces, stems, tests, records. Not in iCloud.
- `~/Music/Logic/<song>/`: project copies and the one notes file. The original stays in place, because copies refer to samples inside it.
- `~/Documents/production/...`: finished files only (iCloud).

Enforced by logic-skills `skills/logic-mix/scripts/folders.py`; see [[repo-logic-skills]]. First applied to [[song-too-familair]]; undo log: `~/logic-work/moved-2026-12-24.json`.
