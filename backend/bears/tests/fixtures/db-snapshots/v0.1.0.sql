PRAGMA foreign_keys=OFF;
BEGIN TRANSACTION;
CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL,
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
INSERT INTO alembic_version VALUES('c5a1f7e3b9d4');
CREATE TABLE jobs (
	id VARCHAR NOT NULL,
	type VARCHAR NOT NULL,
	status VARCHAR NOT NULL,
	payload TEXT NOT NULL,
	error TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id)
);
CREATE TABLE settings (
	"key" VARCHAR NOT NULL,
	value TEXT NOT NULL,
	PRIMARY KEY ("key")
);
CREATE TABLE IF NOT EXISTS "pending_imports" (
	id VARCHAR NOT NULL,
	source_path VARCHAR NOT NULL,
	status VARCHAR NOT NULL,
	candidates_json TEXT NOT NULL,
	error TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	matching_step VARCHAR,
	rejected_path VARCHAR,
	handled_at DATETIME,
	final_tags_json TEXT,
	library_path VARCHAR,
	chosen_cover_source VARCHAR,
	chosen_cover_url VARCHAR,
	chosen_candidate_id VARCHAR, download_request_id INTEGER, incoming_album_id VARCHAR,
	PRIMARY KEY (id)
);
CREATE TABLE library_tracks (
	id INTEGER NOT NULL,
	path VARCHAR NOT NULL,
	size INTEGER NOT NULL,
	mtime_ns INTEGER NOT NULL,
	title VARCHAR,
	artist VARCHAR,
	album VARCHAR,
	album_artist VARCHAR,
	track INTEGER,
	disc INTEGER,
	year INTEGER,
	musicbrainz_trackid VARCHAR,
	musicbrainz_releasetrackid VARCHAR,
	musicbrainz_albumid VARCHAR,
	artists TEXT,
	album_artists TEXT,
	isrc VARCHAR,
	format VARCHAR NOT NULL,
	bitrate INTEGER,
	length FLOAT,
	album_key VARCHAR NOT NULL,
	scanned_at DATETIME NOT NULL, genre TEXT, disc_total INTEGER, album_comment VARCHAR,
	PRIMARY KEY (id),
	UNIQUE (path)
);
CREATE TABLE library_albums (
	id INTEGER NOT NULL,
	"key" VARCHAR NOT NULL,
	album VARCHAR,
	album_artist VARCHAR,
	year INTEGER,
	track_count INTEGER NOT NULL,
	scattered BOOLEAN NOT NULL,
	scattered_folders TEXT, release_track_count INTEGER, missing_count INTEGER,
	PRIMARY KEY (id),
	UNIQUE ("key")
);
CREATE TABLE library_scan_state (
	id INTEGER NOT NULL,
	started_at DATETIME,
	finished_at DATETIME,
	added INTEGER NOT NULL,
	removed INTEGER NOT NULL,
	changed INTEGER NOT NULL,
	unreadable INTEGER NOT NULL,
	unreadable_paths TEXT NOT NULL,
	first_scan_done BOOLEAN NOT NULL,
	PRIMARY KEY (id)
);
CREATE TABLE library_edits (
	id INTEGER NOT NULL,
	label VARCHAR NOT NULL,
	created_at DATETIME NOT NULL,
	undone BOOLEAN NOT NULL,
	undo_of INTEGER,
	folder_covers TEXT NOT NULL, file_moves TEXT DEFAULT '[]' NOT NULL, prune_folders BOOLEAN DEFAULT '0' NOT NULL, carry_companions BOOLEAN DEFAULT '0' NOT NULL,
	PRIMARY KEY (id)
);
CREATE TABLE library_edit_files (
	id INTEGER NOT NULL,
	edit_id INTEGER NOT NULL,
	track_id INTEGER NOT NULL,
	before_tags TEXT NOT NULL,
	after_tags TEXT NOT NULL,
	before_path VARCHAR NOT NULL,
	after_path VARCHAR NOT NULL,
	move_to VARCHAR,
	before_size INTEGER NOT NULL,
	before_mtime_ns INTEGER NOT NULL,
	set_aside_audio VARCHAR,
	cover_changed BOOLEAN NOT NULL,
	set_aside_cover VARCHAR,
	outcome VARCHAR NOT NULL,
	note VARCHAR, companions TEXT, after_size INTEGER, after_mtime_ns INTEGER,
	PRIMARY KEY (id),
	FOREIGN KEY(edit_id) REFERENCES library_edits (id)
);
CREATE TABLE library_release_links (
	id INTEGER NOT NULL,
	album_key VARCHAR NOT NULL,
	source VARCHAR NOT NULL,
	release_id VARCHAR NOT NULL,
	origin VARCHAR NOT NULL, not_found_at DATETIME,
	PRIMARY KEY (id),
	UNIQUE (album_key)
);
CREATE TABLE library_release_tracklists (
	link_id INTEGER NOT NULL,
	title VARCHAR,
	date VARCHAR,
	status VARCHAR,
	type VARCHAR,
	tracks TEXT NOT NULL,
	fetched_at DATETIME NOT NULL,
	PRIMARY KEY (link_id),
	FOREIGN KEY(link_id) REFERENCES library_release_links (id) ON DELETE CASCADE
);
CREATE TABLE download_requests (
	id INTEGER NOT NULL,
	track_id INTEGER,
	album_key VARCHAR,
	release_track_id VARCHAR,
	status VARCHAR NOT NULL,
	job_id VARCHAR,
	import_path VARCHAR,
	error TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL, recording_id VARCHAR, match_key VARCHAR, video_url VARCHAR,
	PRIMARY KEY (id)
);
CREATE TABLE library_proposed_releases (
	id INTEGER NOT NULL,
	album_key VARCHAR NOT NULL,
	kind VARCHAR NOT NULL,
	fingerprint VARCHAR NOT NULL,
	tried_at DATETIME NOT NULL,
	source VARCHAR,
	release_id VARCHAR,
	tracklist TEXT,
	editions INTEGER,
	missing_count INTEGER,
	results TEXT,
	PRIMARY KEY (id),
	UNIQUE (album_key)
);
CREATE TABLE discovery_playlists (
	id INTEGER NOT NULL,
	mbid VARCHAR NOT NULL,
	series VARCHAR NOT NULL,
	date DATETIME NOT NULL,
	opened BOOLEAN NOT NULL,
	created_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (mbid)
);
CREATE TABLE discovery_playlist_tracks (
	id INTEGER NOT NULL,
	playlist_id INTEGER NOT NULL,
	position INTEGER NOT NULL,
	title VARCHAR NOT NULL,
	artist VARCHAR NOT NULL,
	album VARCHAR,
	duration INTEGER,
	recording_mbid VARCHAR,
	caa_release_mbid VARCHAR,
	caa_id BIGINT,
	PRIMARY KEY (id),
	FOREIGN KEY(playlist_id) REFERENCES discovery_playlists (id) ON DELETE CASCADE
);
CREATE TABLE discovery_deleted_playlists (
	mbid VARCHAR NOT NULL,
	deleted_at DATETIME NOT NULL,
	PRIMARY KEY (mbid)
);
CREATE TABLE downloader_requests (
	id INTEGER NOT NULL,
	download_request_id INTEGER NOT NULL,
	artist VARCHAR NOT NULL,
	title VARCHAR NOT NULL,
	album VARCHAR,
	duration FLOAT,
	recording_id VARCHAR,
	origin VARCHAR NOT NULL,
	album_key VARCHAR,
	state VARCHAR NOT NULL,
	source_index INTEGER NOT NULL,
	current_attempt_id INTEGER,
	bytes_done BIGINT,
	progress FLOAT,
	speed FLOAT,
	progressed_at DATETIME,
	youtube_options JSON,
	error TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	finished_at DATETIME,
	PRIMARY KEY (id),
	UNIQUE (download_request_id)
);
CREATE TABLE downloader_attempts (
	id INTEGER NOT NULL,
	request_id INTEGER NOT NULL,
	source VARCHAR NOT NULL,
	peer VARCHAR,
	file VARCHAR NOT NULL,
	size BIGINT,
	quality VARCHAR,
	transfer_id VARCHAR,
	folder VARCHAR,
	outcome TEXT,
	created_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(request_id) REFERENCES downloader_requests (id) ON DELETE CASCADE
);
CREATE TABLE downloader_unverified (
	id INTEGER NOT NULL,
	request_id INTEGER NOT NULL,
	attempt_id INTEGER,
	path VARCHAR NOT NULL,
	file_name VARCHAR NOT NULL,
	quality VARCHAR,
	peer VARCHAR,
	reason VARCHAR NOT NULL,
	heard_as VARCHAR,
	created_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(request_id) REFERENCES downloader_requests (id) ON DELETE CASCADE
);
CREATE TABLE incoming_albums (
	id VARCHAR NOT NULL,
	folder VARCHAR,
	state_json TEXT NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id)
);
CREATE TABLE library_spelling_dismissals (
	id INTEGER NOT NULL,
	"key" VARCHAR NOT NULL,
	spellings TEXT NOT NULL,
	created_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	UNIQUE ("key", spellings)
);
CREATE INDEX ix_jobs_type ON jobs (type);
CREATE INDEX ix_pending_imports_source_path ON pending_imports (source_path);
CREATE INDEX ix_library_tracks_album_key ON library_tracks (album_key);
CREATE INDEX ix_library_edit_files_edit_id ON library_edit_files (edit_id);
CREATE INDEX ix_library_edit_files_track_id ON library_edit_files (track_id);
CREATE INDEX ix_download_requests_track_id ON download_requests (track_id);
CREATE INDEX ix_download_requests_album_key ON download_requests (album_key);
CREATE INDEX ix_download_requests_import_path ON download_requests (import_path);
CREATE INDEX ix_discovery_playlists_series ON discovery_playlists (series);
CREATE INDEX ix_discovery_playlist_tracks_playlist_id ON discovery_playlist_tracks (playlist_id);
CREATE INDEX ix_discovery_playlist_tracks_recording_mbid ON discovery_playlist_tracks (recording_mbid);
CREATE INDEX ix_download_requests_recording_id ON download_requests (recording_id);
CREATE INDEX ix_download_requests_match_key ON download_requests (match_key);
CREATE INDEX ix_downloader_requests_album_key ON downloader_requests (album_key);
CREATE INDEX ix_downloader_requests_state ON downloader_requests (state);
CREATE INDEX ix_downloader_requests_finished_at ON downloader_requests (finished_at);
CREATE INDEX ix_downloader_attempts_request_id ON downloader_attempts (request_id);
CREATE INDEX ix_downloader_unverified_request_id ON downloader_unverified (request_id);
CREATE INDEX ix_incoming_albums_folder ON incoming_albums (folder);
CREATE INDEX ix_pending_imports_incoming_album_id ON pending_imports (incoming_album_id);
CREATE INDEX ix_download_requests_video_url ON download_requests (video_url);
COMMIT;
