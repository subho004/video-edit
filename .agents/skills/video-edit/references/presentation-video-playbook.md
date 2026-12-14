# Presentation video playbook (slide deck + spoken recording -> one edited video)

Use when the user has a deck (PPTX/PDF) and a recording of them presenting (often a phone video with a webcam-style face)
and wants a finished talk video: slides full frame, small circular speaker video, cleaned audio, optional subtitles.
The spec the user gives wins over the 4K default (a 1920x1080 / 30 fps / H.264+AAC deliverable is normal here): say so in the report.

## Pipeline (each step resumable; keep everything in `<folder>/working/`, finals in `<folder>/final/`)
1. **Inventory**: ffprobe the recording (rotation, HDR/PQ, fps, audio), list slides (`pdftoppm` after LibreOffice PPTX->PDF;
   only slides in presentation order count). Never modify originals. Free disk first (`brew cleanup`, delete caches): the job needs
   tens of GB and ENOSPC mid-render wastes hours.
2. **Transcribe with timing you can trust**: whole-file whisper word timestamps drift on audio with long pauses. Detect pauses
   (smoothed energy, e.g. -34 dB, >= 0.5 s), cut into chunks, transcribe each chunk, add the chunk offset. Compare with the user's
   script if there is one (global difflib alignment) to find omitted slides, repeats and typos; keep what was actually said.
3. **Edit decision list** (EDL): drop the start/end noise, failed takes and repeated sentences (the user's last full take wins),
   noises, throat clears; shorten every pause > 0.8 s to ~0.6 s **by trimming half the excess from each side** (cutting the centre
   0.6 s instead of keeping 0.6 s was a real bug). Keep the EDL as JSON so audio, webcam and slide timeline all derive from it.
4. **Slide timeline**: map spoken sections to slides from the transcript and the deck text; write start times in edited time.
   Slides never spoken (references, thanks) are skipped, say so.
5. **Audio**: assemble from the EDL with 20 ms equal-power crossfades, then the chain below, then two-pass `loudnorm` to
   about -16 LUFS, true peak <= -1 dBTP, limiter after it. Measure SNR before/after.
   Noisy phone audio chain that worked: 2x highpass 90 Hz -> `arnndn` (RNNoise model, mix 1) -> second `arnndn` mix 0.8 ->
   `afftdn nr=10 nf=-52 tn=1` -> `agate` range 0.18 -> gentle EQ (-1 dB 250 Hz, +2 dB 3.2 kHz, -1.5 dB 7.5 kHz) -> compressor 2:1.
   Too strong sounds underwater: compare the two versions and tell the user which to pick; a light and a strong pass are cheap.
6. **Speaker video**: autorotate, crop a square around the face, scale, tone-map HDR with the LUT in `vlib.make_luts`, background
   blur with `scripts/tools/bgblur.swift` (Vision person mask, temporal smoothing; raw BGRA in/out), x264 crf 16. Render **per
   segment and resumable** (3 workers): hardware encoders and long jobs die when the laptop sleeps or the session ends.
7. **Compose**: slide image full width, readable text; circular speaker video (mask + soft shadow + thin ring PNGs) in empty slide
   space; 0.3 s dissolves between slides. If the circle must be larger than the empty space, **scale the slide down (~90%) over a
   blurred copy of itself** instead of covering content. Detect free space by edge/variance maps, then confirm by looking at every slide.
8. **Subtitles** (optional second file + `.srt`): render each line as a PNG (PIL) and overlay via a concat list (this ffmpeg has no
   `subtitles`/`drawtext`). Align final-audio words to the script, snap to speech activity, <= 2 lines, bottom strip clear of the circle.
9. **QA (mandatory, on the output file)**: ffprobe (codec, size, fps, duration match audio/video), full decode with no errors,
   `blackdetect`, `freezedetect`, `silencedetect` (no gap > ~1.2 s), loudnorm measurement, re-transcribe the final audio (repeated
   take gone, ending intact), and **view a frame sheet of every shown slide** (circle clears content, subtitles readable).
   Say what was not checked (a human listen-through of every cut).

## Report (`EDITING_REPORT.md`)
Inputs, what was cut and why (counts, total removed), slide timeline, audio chain and measured LUFS/TP/SNR, placement decisions,
QA results, known minor issues, assumptions. No personal names or places.

## Gotchas
- ffmpeg 9 (Homebrew): `-filter_script:v` is gone (use `-/filter:v file`); `-ss` before `-i` resets timestamps (add `-copyts`);
  `hevc_videotoolbox` can fail with "Generic error" on long jobs; x265 dylib missing after upgrades -> `brew reinstall x265`.
- macOS: no `setsid`; `sed -i ''`; zsh arrays are 1-based; background jobs started with `nohup` die with the session, so keep
  resumable state on disk and re-launch.
- Models (`models/`, git-ignored) may be deleted to free space: re-download whisper/RNNoise files when needed.
- Ask nothing the user already answered; when they say "status/eta" reply with real numbers (frames done / total).
