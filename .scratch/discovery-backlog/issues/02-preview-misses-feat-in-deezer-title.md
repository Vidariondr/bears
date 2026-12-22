# 02: Preview finds nothing when Deezer's title carries the "(feat. …)" credit

**What's wrong:** "Yeah!" by Usher gets "No preview found", though Deezer has it. Deezer titles
it "Yeah! (feat. Lil Jon & Ludacris)", and `best_preview`
(`backend/bears/modules/discovery/preview.py`) wants the normalised title to equal one of
`_titles(result)`: the full title, plus `title_short` only when `title_version` says remaster.
Here `title_short` is the same feat. title and `title_version` is empty.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found at /manual-test

Commit tested: `24496dd`. Case "No preview found":

> On the same Playlist, press ▶ on **Piercing Light (Mako remix)** (League of Legends feat. Mako,
> row 12), then on **Yeah!** (Usher, row 1).
>
> Expected: [...] **Yeah!**: it plays a clip. Deezer has it as "Yeah! (feat. Lil Jon & Ludacris)".

Result: fail. The user's note (its second half is discovery-backlog 03):

> no preview for yeah!. Also - is not really intuitive to mean no preview. Maybe a toast notificatiion?

## Evidence

Bears' log: `GET /api/discovery/tracks/51/preview HTTP/1.1" 404 Not Found` (and track 62, Piercing
Light, 404 as expected).

Deezer `GET https://api.deezer.com/search/track?q=Usher%20Yeah!`, first results
(title | title_short | title_version | artist | duration | has preview):

```
'Yeah! (feat. Lil Jon & Ludacris)' | 'Yeah! (feat. Lil Jon & Ludacris)' | '' | Usher | 250 | True
'Yeah! (feat. Lil Jon & Ludacris)' | 'Yeah! (feat. Lil Jon & Ludacris)' | '' | Usher | 250 | True
'Yeah! (feat. Lil Jon & Ludacris)' | 'Yeah! (feat. Lil Jon & Ludacris)' | '' | Usher | 250 | True
'Yeah! (Made Popular By Usher ft. Lil Jon & Ludacris) [Karaoke Version]' | ... | Party Tyme Karaoke | 250 | True
"Usher - Yeah! (1960's Soul)" | ... | Rock and Funk | 145 | True
```

Near-misses that must still not match: the karaoke and "1960's Soul" results (other artists, so
the artist rule already drops them), and Piercing Light's case (Deezer has only the original, not
the "(Mako remix)").
