# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| SDR file plays dark / ffprobe says smpte2084 | PQ tag leaked: the chain must end with `setparams=...bt709`. Re-render; `verify.py` flags it |
| `analyze.py` : cv2 FaceDetector assertion | detector shared across threads or sizes: already locked; if you edit, keep one detector per size under a lock |
| HEIC fails | `sips` missing (non-macOS): convert to PNG first (ImageMagick/libheif) |
| Photo orientation wrong | sips keeps the EXIF tag; ffmpeg autorotates PNG/JPG, so crop AFTER rotation (render does) |
| Flash looks blown out in HDR | `fx:"flash"` uses 0x949494; if sources are very dim lower it in render.py |
| Cache not refreshing | segments are keyed by shot + source size/mtime + render version; bump `version` in `render.py` or delete `<folder>/_work/segments` |
| Two shots the same look | check `duplicates` in map.json and `plan.py validate` warnings |
| Text too low/high | `text.y` (default 330 of 1920), keep inside safe zones; <= 22 chars per line at size 84 |
| `read_raw` returns nothing | seek beyond clip end, or hw decode failure: scripts retry without `-hwaccel`; check `ffprobe` duration |
| Remotion render times out first time | headless Chrome downloads on the first run: retry |
| `zsh` loop `for s in $x` does not split | zsh does not word-split unquoted variables: use arrays |
| macOS sed | `sed -i ''` needs the empty string |
| Parallel ffmpeg jobs | use `&` + `wait` in a bash loop (xargs + nested quoting breaks); lavfi/audio inputs go BEFORE `-filter_complex`/`-map` |
| Python `hash()` cache misses | randomised per run: use `vlib.md5` |
| ffmpeg `dyld ... libx265` error after a Homebrew upgrade | `brew reinstall x265` (then `ffmpeg -version`) |
| ffmpeg 9: `-filter_script:v` rejected | use `-/filter:v <file>`; no `subtitles`/`drawtext`/`zscale`: overlay PIL PNGs |
| Seeking with `-ss` restarts timestamps in a filter graph | add `-copyts` (or seek after the filters) |
| `hevc_videotoolbox` "Generic error" / job dies with the session | render per segment with libx264 and make the job resumable; relaunch with `nohup` |
| ENOSPC mid-render | `df -h`; `brew cleanup`, delete `_work` caches/models; keep ~20 GB free for 4K/1080p talk jobs |
| whisper word times wrong on audio with long pauses | transcribe pause-delimited chunks and add offsets (see presentation playbook) |
| Pause shortening removes the wrong part | keep `KEEP_GAP` total by trimming `(gap-KEEP_GAP)/2` from each side of the pause |
| OpenRouter image call HTTP 402 `in_flight_budget_exhausted` | too many parallel calls: max 3; `headshot_gen.py` retries with back-off |
| Image model returns no image | prompt hit a safety/format filter: simplify, send fewer references, retry |
| AI portrait: one pupil off-centre / green glare in glasses / odd fingers | zoom QA; eyes-only fix pass; crop above hands; the glare comes from the source frames |
| Cut-out has coloured fringe on hair | `portrait_cutout.py` neutralises it; still check on light and dark backgrounds at 200% |
| Page still shows the old image / hydration warning after an edit | new file name (optimiser cache) and restart the dev server you started; a warning from a server you did not start is stale SSR |
