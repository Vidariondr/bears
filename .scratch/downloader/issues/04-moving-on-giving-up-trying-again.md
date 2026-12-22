# 04: Moving on, giving up, trying again

**What to build:** one bad peer doesn't stall or fail a request: Bears moves on to the next
Soulseek result by itself, gives up after a few tries, and a failed request can be tried again
from the Downloader page or its Library/Discovery row. The user sees what was tried. Spec:
`.scratch/downloader/spec.md` ("Transfers and retries", "Source order and running out",
"Ownership and the module boundary" last bullet).

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] Move to the next qualifying file when the transfer fails or is rejected, the peer is
      offline, or no bytes arrive for the stuck timeout — whether queued at the peer or
      mid-transfer. The abandoned transfer is cancelled in slskd and its partial file removed.
- [x] Each attempt is recorded (source, peer, file, quality, outcome text) and shown on the page
      as "What was tried".
- [x] At most 5 Soulseek attempts per request; then (with no other source yet) the request is
      failed with a reason the user reads. The time limit and the attempt limit don't conflict:
      each attempt gets the full stuck timeout, and the 5-attempt limit counts attempts, not
      time.
- [x] Settings: stuck timeout in minutes (default 10, 1–120) and downloads at once (default 3,
      1–10, replacing ticket 02's constant; read each time a slot frees).
- [x] Try again on a failed request, on the Downloader page and on its Library/Discovery row,
      makes a new Download request (as rows do today for a failed one); the downloader carries
      over the Soulseek files already tried for the same target and skips them.
- [x] A clock seam so the stuck timeout is tested without waiting.
- [x] Tests at the seam: each failure kind moves on; stuck while queued and stuck mid-transfer;
      the 5th failure fails the request; Try again from the page and from a Library row skips
      tried files; downloads-at-once setting respected when raised and lowered.

## Comments

- Review fix (2026-12-22): slskd not answering about a running transfer counts as that attempt
  failing ("couldn't reach Soulseek"): the transfer is cancelled best-effort, its folder removed,
  and the next file is tried. Outcomes no longer name slskd: "cancelled outside Bears" (was
  "cancelled in slskd"), "the download went missing" (was "slskd lost the download").
