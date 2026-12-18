# 04: Check UI copy literals for GLOSSARY terms and status values

**What to build:** CODING_STANDARDS.md "User-facing copy" keeps capitalised `GLOSSARY.md` terms
("Incoming track", "Candidate") and status values out of visible text. Today only the reviewer
enforces it, and housekeeping 02 repeated hand-written assertions for it in several test files
(`"Incoming" not in detail`). The literal half is mechanical: a pre-commit check can read the
terms from `GLOSSARY.md` and the status values from `modules/importer/status.py`, and scan the
string literals that are user copy.

**Blocked by:** None

**Status:** needs-triage

- [ ] Decide which literals count as user copy: `HTTPException(detail=...)`, Accept `warning`
  returns, and messages of exceptions whose docstring says the message is for the user
- [ ] Decide the 404 copy: "Incoming track not found" appears in 13 `detail=` sites. Is it ever
  shown in the UI (a stale page?), or only to API callers?
- [ ] `.githooks/pre-commit` runs the check, with the same inline `# exc-text-ok`-style marker
  for allowed sites (the industry-term and cover-source exceptions in CODING_STANDARDS.md)

## Comments

Found in the retro after housekeeping 02.
