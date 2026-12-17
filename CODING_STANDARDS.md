# Coding standards

Judgement calls for review. Anything mechanical is enforced by `.githooks/pre-commit` instead.

## User-facing copy

UI text speaks to the user in plain words about what happens to *their* music: "Replacing it is safe: favorites, ratings and playlists carry over", not "priority field present and untouched".

Internal names stay out of visible text: service names (AcoustID, MusicBrainz), Navidrome PID field names, status values, and capitalised `GLOSSARY.md` terms ("Candidate"). Put technical detail in a tooltip, a log line, or the API response instead.

- Exception: industry terms the user already knows from other music software (ReplayGain, FLAC, Opus) are fine in visible text, even when they are also `GLOSSARY.md` terms.
- Exception: cover tiles and cover captions name the service a cover comes from ("From iTunes", "Cover Art Archive") on purpose; the user asked to see each cover's source.
