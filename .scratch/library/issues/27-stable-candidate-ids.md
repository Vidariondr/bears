# 27: Stable Candidate ids in the importer

**What to build:** Every Candidate gets a stable id; Accept, the pre-Accept check, cover picks and
the stored choice refer to it instead of a list position, so Candidates can be added and re-sorted
(Library Candidates, issue 29) without the selection shifting.

**Blocked by:** None

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: Implementation Decisions (build order 4). Decision: ticket 03 point 7.

## Agent Brief

**Summary:** Replace `candidate_index` / `chosen_index` with Candidate ids, end to end.

**Current behavior** (grep on 2026-12-18):
- `PendingImport.candidates_json` stores the list; `PendingImport.chosen_index` (`models.py:21`).
- `schemas.py`: `chosen_index: int | None` (line 82); `candidate_index: int | None = None` on the
  accept / library-target requests (line 118; line 132: "the Candidate at `candidate_index` plus any
  `tags_override`").
- `router.py:237` library-target check takes `candidate_index` as a query parameter.
- `service.py`: `_candidate_at(pending, body.candidate_index)` (lines 248, 485);
  `pending.chosen_index = body.candidate_index` (581).
- `matcher.py:136`: a comment on rows holding a `candidate_index` into the list "selected in the UI,
  or mid-flight in an accept", which is why the list order must stay stable today.
- Frontend: `ReviewPanel.tsx:88` (`candidateIndex = ... selectedIndex`), `useLibraryTarget.ts`,
  `ChangeCover.tsx` (`track.candidates[candidateIndex]`, cover picks
  `{ kind: 'candidate', candidate_index: i }` and `{ kind: 'folder', candidate_index: … }`),
  `CoverPreview.tsx:110`.
- Tests: many `AcceptRequest(candidate_index=0)` / `json={"candidate_index": 0}` in
  `backend/bears/tests/modules/importer/` (`test_service.py`, `test_library_target_http.py`,
  `test_accept_history_http.py`, `test_replaygain_on_accept_http.py`, `covers/scene.py`).

**Desired behavior:**
- Each Candidate carries an `id`, assigned when it is created (matching, manual search) and stored
  with it; stable for the row's life. Ids are opaque strings.
- Requests take `candidate_id`; the stored choice is `chosen_candidate_id` (Alembic migration;
  existing rows: convert `chosen_index` to the id of the Candidate at that index, `NULL` if out of
  range).
- An unknown id is refused with 409 and a message telling the user to reload ("This Candidate is
  gone; reload the track").
- Manual search results keep being appended in order.
- Frontend selects, accepts and picks covers by id; selection survives the list changing order.

**Acceptance criteria:**
- [ ] Tests rewritten to ids (not deleted); an unknown id → 409 with the reload message
- [ ] A Candidate inserted at the top of the stored list (simulated) doesn't change which Candidate
      an Accept with an existing id uses
- [ ] Migration test or manual check: a row with `chosen_index = 1` gets the second Candidate's id
- [ ] The importer smoke checks pass unchanged in behaviour
- [ ] The full pre-commit hook passes

**Out of scope:** Library Candidates themselves (29).
