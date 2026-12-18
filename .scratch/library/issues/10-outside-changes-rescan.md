Type: grilling

# Notice changes made outside Bears to the music folder

## Question

How does the Library find out about files added, removed, retagged or moved in the music folder
by something other than Bears (another tagger, a manual copy, Navidrome-side tools)? Which
triggers: a file watcher (like the importer's on the import folder), a periodic scan, a "Rescan"
button, or a mix? What makes a scan incremental at tens of thousands of tracks (mtime + size,
folder mtimes)? How does an outside change meet Bears' own state: a Pending move whose file
vanished or was edited, an Undo record whose "before" no longer matches the file, a Release
link on an album whose tags now name a different release? And what does the first scan of a
library look like (progress, partial results while it runs)?
