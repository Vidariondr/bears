# Recorded real responses

Real replies from the services Bears calls, recorded once on 2026-12-18 through Bears' own client
functions (so the request is exactly what Bears sends) and saved as JSON, one folder per service.
Each folder's README says which request each file came from. Tests read them with
`bears.tests.http_wire.recorded("<service>/<name>")`.

Lists are trimmed to their first 3 entries to keep the files small, unless the folder README
says a recording keeps more (for the entries a test needs); nothing else is edited.
The opt-in live test (`uv run pytest -m live`, `tests/live/`) checks that the real services still
answer with the fields Bears reads from these. To re-record, make the same request once (mind the
service's rate limit) and update the README's date.
