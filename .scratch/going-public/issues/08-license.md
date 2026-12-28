Type: grilling
Blocked by: 07

# Which license does Bears use?

## Question

Given the dependency licenses and obligations, which license does Bears ship under (and its
image), what notices go where, and does the README say anything about Soulseek/yt-dlp use being
the user's responsibility?

From the license research (issue 07): mutagen is GPL-2.0+, so the shipped whole is GPL either way.
The real choice is GPL-3.0 vs AGPL-3.0 vs a permissive license for Bears's own files only. Also to
decide: how the image meets its GPL source duty (an `apt-get source` bundle per release vs pointing
at snapshot.debian.org), and the frontend third-party notices file.

## Comments

- From [How open is Bears to outside contributions?](04-contribution-policy.md): no CLA or DCO,
  so the license chosen here is effectively permanent from the first outside PR. Decide
  "-only" vs "-or-later" with that in mind.
