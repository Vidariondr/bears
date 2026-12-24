import { describe, expect, it } from 'vitest'
import { cardDate, deleteOpenedQuestion, deletePlaylistQuestion, inLibraryOf, playlistTitle, trackCounts } from './labels'

describe('inLibraryOf', () => {
  it('counts the rows that are In Library', () => {
    const rows = [{ library_track_id: 4 }, { library_track_id: null }, { library_track_id: 9 }]
    expect(inLibraryOf(rows)).toBe('2 of 3 in Library')
  })

  it('reads the same with none', () => {
    expect(inLibraryOf([{ library_track_id: null }])).toBe('0 of 1 in Library')
  })
})

const NOW = new Date('2026-12-22T10:00:00Z')

describe("a Playlist's date on its card", () => {
  it('is the day ListenBrainz made it, in the viewer’s time zone', () => {
    // Daily Jams "for 2026-12-16 Wed" is made late on the 15th, UTC.
    expect(cardDate('2026-12-15T23:03:25.723316+00:00', NOW, 'Europe/Prague')).toBe('Dec 16')
    expect(cardDate('2026-12-15T23:03:25.723316+00:00', NOW, 'UTC')).toBe('Dec 15')
  })

  it('names the year for a Playlist from another year', () => {
    expect(cardDate('2025-08-23T22:13:00+00:00', NOW, 'Europe/Prague')).toBe('Aug 24, 2025')
  })
})

describe("a Playlist's title", () => {
  it('says "week of" for a weekly series', () => {
    expect(
      playlistTitle({ series: 'weekly-exploration', name: 'Weekly Exploration' }, '2026-12-20T23:13:00+00:00', NOW, 'Europe/Prague'),
    ).toBe('Weekly Exploration, week of Dec 21')
  })

  it('is the series and the day for Daily Jams', () => {
    expect(playlistTitle({ series: 'daily-jams', name: 'Daily Jams' }, '2026-12-21T23:03:00+00:00', NOW, 'Europe/Prague')).toBe(
      'Daily Jams, Dec 22',
    )
  })
})

describe('the track counts', () => {
  it('counts tracks', () => {
    expect(trackCounts(50)).toBe('50 tracks')
    expect(trackCounts(1)).toBe('1 track')
  })

  it('adds how many are in the Library when known', () => {
    expect(trackCounts(50, 12)).toBe('50 tracks · 12 in Library')
    expect(trackCounts(50, 0)).toBe('50 tracks · 0 in Library')
  })
})

describe('the delete confirms', () => {
  it("name the Playlist and say it can't be undone", () => {
    expect(deletePlaylistQuestion('Weekly Exploration, week of Dec 21')).toBe(
      "Delete Weekly Exploration, week of Dec 21? This can't be undone.",
    )
  })

  it("count a row's opened Playlists", () => {
    expect(deleteOpenedQuestion(3, 'Daily Jams')).toBe("Delete 3 opened Daily Jams playlists? This can't be undone.")
    expect(deleteOpenedQuestion(1, 'Weekly Jams')).toBe("Delete 1 opened Weekly Jams playlist? This can't be undone.")
  })
})
