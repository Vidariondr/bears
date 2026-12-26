Type: research

# Is the git history safe to publish?

## Question

Across all 504 commits (every branch to be pushed), is there anything that must not go public:
secrets (API keys, the AcoustID key, Navidrome/slskd passwords, tokens in recorded HTTP
fixtures under `backend/bears/tests/fixtures/http/`), personal data (real names, emails,
usernames such as a ListenBrainz account, home paths, private IPs/hostnames like the Forgejo
host), or copyrighted material (real audio, cover art)? Result: a list of locations and kinds
(never the values), each marked "harmless", "remove from the tree" or "needs a history
rewrite", and a verdict: keep the history as-is, rewrite selected paths, or squash.
