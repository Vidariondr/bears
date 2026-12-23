# 06: Save a Trim (lossy formats)

**What to build:** Save works for MP3, AAC (m4a), Ogg Vorbis and Opus tracks: re-encoded once
with the same codec, sample rate and channels, and the bitrate matched to the source, so the
quality loss is as small as it can be. Spec: `.scratch/audio-editor/spec.md` (stories 43, 45;
"Rendering a Trim", lossy bullet; "Further Notes" on encoders).

**Blocked by:** 05

**Status:** resolved (implemented 2026-12-23; manual check pending)

- [x] Constant-bitrate sources are encoded at the same bitrate; variable-bitrate sources stay
      variable, aimed at the source's average bitrate. Say under `## Comments` how each codec's
      bitrate mode is detected.
- [x] Tags copied in full as in 05 (ID3 for MP3, MP4 atoms for AAC, Vorbis comments + pictures
      for Vorbis/Opus); track gain re-measured (Opus also gets `R128_TRACK_GAIN`, as
      `bears.core.replaygain` already does).
- [x] The Docker image's and the dev shell's ffmpeg have the needed encoders (libmp3lame,
      the native aac encoder, libvorbis, libopus, and flac/alac from 05). Quote `ffmpeg -encoders`
      from both under `## Comments`; if one lacks an encoder, fix the image or flake and run
      `scripts/manual-env check`.
- [x] Backend HTTP tests with real ffmpeg, for each lossy format: new length = `end − start`
      within one frame; codec, sample rate and channels match; bitrate within a small tolerance of
      the source's (CBR and VBR MP3 both covered); every tag and the Embedded cover identical;
      Undo restores the original bytes.

## Comments

**Bitrate mode, per codec** (`trim._bitrate`; encode settings in `trim._encode_args`). The
average is the audio packets' bytes over the duration (ffprobe), so tags and cover art don't
count.

- MP3: the Xing/VBRI/LAME header via mutagen's `bitrate_mode` (VBR or ABR = variable; no header
  = CBR). CBR: `-b:a` at the header's bitrate. VBR: LAME's VBR mode, `-q:a` at the quality that
  reproduces the source's bitrate, bisected on a 30 s excerpt from the middle (at most 7 short
  encodes, stops within 2%). The MP3 doesn't record its quality: ffmpeg's LAME header leaves the
  quality field 0. LAME's ABR (`-abr 1`) was tried first and undershot the target by 14–20%.
- Vorbis: the identification header's bitrate bounds. upper = nominal = lower means CBR: `-b:a
  -minrate -maxrate` all at that rate. Otherwise VBR: managed `-b:a <average>` with a ceiling of
  twice that. `-b:a` alone turns management off and undershot by ~15%.
- Opus: the header has no bitrate, so the packets decide. One packet size throughout (the last
  aside) means CBR: `-vbr off` at size × 8 / frame duration. Otherwise `-vbr constrained` at the
  average. Plain `-vbr on` undershot by ~25%.
- AAC: no mode is read. The native encoder's only bitrate mode is an average aimed at `-b:a`; its
  `-q:a` VBR is experimental and takes no bitrate. So every AAC is encoded at `-b:a <average>`,
  and its frame sizes vary like the source's.

**`ffmpeg -encoders`** (filtered to `mp3lame|opus|vorbis| aac|flac|alac`), the same 8 lines in
both, so no image or flake change:

- Dev shell (`nix develop`, ffmpeg 9.0.2):
- Docker image (`python:3.12-slim` + apt `ffmpeg`, ffmpeg 7.1.6-0+deb13u1):

```
 A....D aac                  AAC (Advanced Audio Coding)
 A....D alac                 ALAC (Apple Lossless Audio Codec)
 A....D flac                 FLAC (Free Lossless Audio Codec)
 A....D libmp3lame           libmp3lame MP3 (MPEG audio layer 3) (codec mp3)
 A..X.D opus                 Opus
 A....D libopus              libopus Opus (codec opus)
 A..X.D vorbis               Vorbis
 A....D libvorbis            libvorbis (codec vorbis)
```

**Tests:** `test_a_lossy_trim_keeps_codec_bitrate_mode_and_tags_and_undo_restores_it` in
`backend/bears/tests/modules/audio_editor/test_save_trim_http.py`. It covers CBR and VBR for
MP3, Vorbis and Opus, plus AAC, on 4 s of pink noise. Each case checks: length within one frame
(ffprobe), the same codec, sample rate and channels, bitrate within 10%, the same bitrate mode
(read independently), the identical tag block and cover, re-measured track gain (and
`R128_TRACK_GAIN` for Opus), and Undo restoring the original bytes.

**Known gap, outside this ticket:** the Trim's response `length` (and the editor's length
everywhere: `service.audio_info`) is mutagen's. For MP3 and AAC that includes the encoder delay
and padding, so it reads about 20–40 ms longer than the audio ffmpeg decodes (2.04 s for a
2.00 s file). The saved file itself is exact.
