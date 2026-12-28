Type: grilling
Blocked by: 15
Status: resolved

# Which metadata-API terms block launch?

## Question

Given the facts in
[What do the metadata APIs' terms require of a public, self-hosted Bears?](15-metadata-api-terms.md),
decide for each of Deezer, iTunes and Discogs what Bears does before going public:

- keep the source as it is, keep it with a README/`docs/install.md` caveat, put it behind an
  off-by-default setting, require the user's own credentials, or remove it;
- which of those changes block launch (and become cutover build issues) versus land later;
- what the public docs say about the user's own responsibility for the services Bears calls on
  their behalf (alongside the responsible-use line decided in
  [Which license does Bears use?](08-license.md)).

## Answer

Decided 2026-12-28 (grilling).

- **Who is bound:** each user who runs Bears. The project publishes code and never calls these
  APIs itself, so its duties are to tell users honestly what their instance calls, and to meet
  the concrete technical duties it can meet cheaply (attribution, User-Agent, rate limits).
- **Deezer:** kept exactly as it is: on by default, no key, 30 s previews in Bears' own player,
  covers saved into files. `docs/install.md` adds a caveat: Deezer's 2026 terms require an
  approved app and forbid local copies and previews outside Deezer's widget, and each user's
  instance calls Deezer under that user's own responsibility. No launch-blocking code change.
  An off-by-default setting would gut Discovery, and dropping Deezer covers would lose the best
  source over terms that nobody enforces against peers.
- **iTunes:** kept as it is, plus a one-line `docs/install.md` caveat that Apple licenses album
  art as store promotion only.
- **Discogs:** kept, still opt-in through the user's own token (the user agreed to Discogs'
  terms under their own account). Its duties are met before launch:
  - the "This application uses Discogs' API but is not affiliated with, sponsored or endorsed by
    Discogs. 'Discogs' is a trademark of Zink Media, LLC." notice in `docs/install.md`;
  - "Data provided by Discogs", linked (no `nofollow`) to the release's discogs.com page, on
    Discogs tiles in Change cover;
  - the unique User-Agent: ticket 12's repo-URL default already covers it, so the build issue
    only checks that Discogs requests carry it.

  The picked image saved in the user's own files counts as personal use under the user's
  licence: one caveat line.
- **Public docs:** `docs/install.md` gets a **"Services Bears calls"** section listing every
  outside service (ListenBrainz, MusicBrainz, Cover Art Archive, AcoustID, Deezer, iTunes,
  Discogs, and slskd/YouTube as download sources) with what each is used for, whether it needs
  a key, a link to its terms, and the caveats above. It ends with a line saying Bears is not
  affiliated with any of them. Services are named only, with no logos. The README's
  responsible-use sentence ([Which license does Bears use?](08-license.md)) widens to: users
  are responsible for complying with the laws and terms of service that apply to what they
  download **and to the services their instance calls**. It links to that section. Nothing
  about legality.
- **Launch blockers (for [the cutover](18-cutover-checklist.md)):** one small build issue,
  covering the Discogs attribution in Change cover, the User-Agent check, the "Services Bears
  calls" section, and the widened responsible-use line. It sits beside the
  `docs/install.md`/README work from
  [What does the README tell a stranger?](12-readme-for-strangers.md).
- **Later (backlog issues filed at cutover):** a per-source off switch for metadata and cover
  sources, and telling a lasting Deezer refusal apart from a passing outage. Checked
  2026-12-28: Discovery already degrades gracefully. Search and the album and artist pages
  return 502 "Couldn't reach Deezer" on any Deezer error, a preview raises `PreviewFailed`, and
  the Importer Candidate sources and Library "Link all" log and carry on. A permanent block
  would show the same message, which reads as a temporary outage.
