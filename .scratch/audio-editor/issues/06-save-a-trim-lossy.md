# 06: Save a Trim (lossy formats)

**What to build:** Save works for MP3, AAC (m4a), Ogg Vorbis and Opus tracks: re-encoded once
with the same codec, sample rate and channels, and the bitrate matched to the source, so the
quality loss is as small as it can be. Spec: `.scratch/audio-editor/spec.md` (stories 43, 45;
"Rendering a Trim", lossy bullet; "Further Notes" on encoders).

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] Constant-bitrate sources are encoded at the same bitrate; variable-bitrate sources stay
      variable, aimed at the source's average bitrate. Say under `## Comments` how each codec's
      bitrate mode is detected.
- [ ] Tags copied in full as in 05 (ID3 for MP3, MP4 atoms for AAC, Vorbis comments + pictures
      for Vorbis/Opus); track gain re-measured (Opus also gets `R128_TRACK_GAIN`, as
      `bears.core.replaygain` already does).
- [ ] The Docker image's and the dev shell's ffmpeg have the needed encoders (libmp3lame,
      the native aac encoder, libvorbis, libopus, and flac/alac from 05). Quote `ffmpeg -encoders`
      from both under `## Comments`; if one lacks an encoder, fix the image or flake and run
      `scripts/manual-env check`.
- [ ] Backend HTTP tests with real ffmpeg, for each lossy format: new length = `end − start`
      within one frame; codec, sample rate and channels match; bitrate within a small tolerance of
      the source's (CBR and VBR MP3 both covered); every tag and the Embedded cover identical;
      Undo restores the original bytes.
