Type: research
Status: resolved

# Is the git history safe to publish?

## Question

Across all 504 commits (every branch to be pushed), is there anything that must not go public:
secrets (API keys, the AcoustID key, Navidrome/slskd passwords, tokens in recorded HTTP
fixtures under `backend/bears/tests/fixtures/http/`), personal data (real names, emails,
usernames such as a ListenBrainz account, home paths, private IPs/hostnames like the Forgejo
host), or copyrighted material (real audio, cover art)? Result: a list of locations and kinds
(never the values), each marked "harmless", "remove from the tree" or "needs a history
rewrite", and a verdict: keep the history as-is, rewrite selected paths, or squash.

## Answer

Findings: `docs/research/history-safe-to-publish.md` on branch `research/history-safe-to-publish`
(commit `a6adbc1`, never merged).

- **No secrets, no copyrighted media** in any of the 512 commits on all branches, checked with
  gitleaks plus pattern searches. Every gitleaks hit is a made-up slskd test key or a placeholder.
  The recorded HTTP fixtures hold no credentials.
- **Two pieces of personal data are in the history:**
  - The maintainer's own ListenBrainz username: in 8 commits from `f861fd0` on, and still in
    the tree (`docs/manual-test-cases.md`, `.scratch/discovery-backlog/issues/05-…`).
  - The OS username (a first name) in two home/scratch paths in
    `.scratch/importer-backlog/smoke-check-reference/api.sh` (added `dee9a2e`, deleted
    `1f755f9`).
- **Harmless:** commit authors (GitHub noreply plus Anthropic co-author), the silent audio
  fixtures, Soulseek peer names in the fixtures, the public ListenBrainz account `rob`, track
  names from the library in `.scratch` notes, and 78 commit messages that link to private
  Claude Code sessions (they need a login to open). The Forgejo IP/username exist only in
  `.git/config`.
- **Fix if wanted:** one `git filter-repo --replace-text` pass on a fresh clone, before the first
  push. About 430 commits get new hashes and lose their SSH signatures. Or accept the
  ListenBrainz account being linked to the GitHub handle, and fix only the current tree.
- Never publish with `git push --mirror`, because it would carry the Forgejo remote-tracking refs.
- Whether to rewrite, and whether to re-sign, is decided in **What does the public repo contain?**
