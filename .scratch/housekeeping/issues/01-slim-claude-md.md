# 01: Slim CLAUDE.md down to pointers

**What to build:** CLAUDE.md loads into every agent's context, and its "Current state" section has grown into a feature-by-feature description of the importer (endpoints, 409 behaviour, the 7-day purge). Move that description into `docs/importer.md` and leave a one-line pointer. "Current state" keeps only what's built, what's verified, and what's next.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Importer detail lives in `docs/importer.md`, reached by one pointer line in CLAUDE.md
- [ ] Nothing in the new doc restates what the code, `GLOSSARY.md` or `docs/architecture.md` already says
