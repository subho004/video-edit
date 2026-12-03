# Screen-demo playbook (product / SaaS demo from a screen recording)

For: a browser or desktop screen recording turned into a launch-grade demo. Engine: `scripts/demo_stage.py` (Python, numpy + Pillow + ffmpeg pipes). Same
gate flow as the rest of the skill (brief -> map -> plan -> approve -> render -> verify).
Source tags: **[S]** from a read source (list at the bottom, mostly vendor guides: treat as starting points), **[I]** our own tuning from renders, **[X]** known craft practice (not verified in a fetched page).

## 1. The look: what "expensive" means
- Chrome off, window floated on a dark gradient **stage** with rounded corners, soft shadow, hairline rim light, vignette, dither (no banding). Screen-recorder tools expose exactly these knobs: background, padding, rounded corners, inset, shadow **[S: screen.studio help]**.
- One shot = one idea; let each scene breathe **[S]**. Real product footage, not abstract motion; product visible in the first 10 s, no logo card **[S: flowjam]**.
- Original UI is never restyled. Keep dark UIs dark; do not add a grade.

## 2. Structure and length
- Launch/demo length **30-90 s** (flowjam: 12 of its top 15 launch videos) **[S]**; investor/YC-style cuts are shorter is better, hook first, product second, ask last **[S, secondary]**. Ours ~60-75 s for a full workflow; cut to ~30 s for a single feature.
- Order: hook (outcome or brand line, 0-6 s) -> core loop in the order a user does it (capture -> process -> result) -> breadth (templates, evidence, integrations) -> the "wow" deliverable (document, share) -> pull back to wide + end frame.
- Cut dead time before adding effects: loading, idle cursor, restarts, repeated clicks **[S: techsmith, clueso, screenhance]**. Show 3-5 meaningful actions per flow max **[S]**.
- A visual change about every ~10 s when the screen would sit still (zoom, pan, cut) **[S: capcut]**.
- Sound-off design: silent output here; the story must read without audio. No per-shot labels unless asked (this repo: captions only when requested).

## 3. Camera (zoom / pan) rules
| rule | value |
|---|---|
| zoom level | 1.4-2.2x on UI targets; up to ~2.2x only for small UI. Auto-zoom tools default 1.5x on click, 1.6x on typing **[S: recast]**. Prefer 1.2-1.5x for tall dialogs (keep the whole dialog in frame). |
| zoom move duration | 0.2-0.3 s feels snappy, **0.5-0.8 s feels cinematic** **[S: recast]**; we use 0.9-1.8 s for hero pushes, 1.0-2.4 s for pans **[I]** |
| curve | ease-in-out as default; zoom-in on a target = fast launch + long settle ("out" expo); pans/drifts = "soft"; never linear **[S: recast, google earth studio, lottie]**. Rest-to-rest profile (zero velocity at both ends) **[S]**. |
| smoothing | after keyframe interpolation, Gaussian-smooth the whole path (sigma 0.10-0.15 s) so velocity never kinks at keyframes **[I]** |
| anticipation | start the move just before the target acts; settle before the click / text appears **[S: capcut]**; hold >= 0.5 s before cutting away when something must be read **[S]** |
| anchor | on the element (headline block, dialog, text column), not screen centre; use `centerBias`-style nudging: bias 0.2-0.3 toward the action **[S: recast]** |
| digital push | static pushes 8-15 % are subtle; do not exceed 110-120 % on plain footage **[S: nikon, capcut]**; screen UIs tolerate more because text re-rasterises sharp from the source if the source is 4K (ours is upscaled 1080p: keep <= 2.2x) **[I]** |
| continuous drift | slow 4-8 % drift during holds (text-heavy shots) keeps frames alive **[I]** |
| wide moments | show the whole stage (z 1.0) at the open, between sections and at the end so the frame breathes **[I]** |
| follow typing | pan down with growing text at the pace of the text, not ahead of it **[I]** |

## 4. Cursor
Cursor must be visible, slightly bigger, move slower than natural, pause before/after clicks, idle still, no trails **[S: clueso, screen.studio]**. Smooth jitter at record time: record with a trackpad-calm hand, 110-125 % UI zoom **[S: clueso]**. Tools use spring-physics smoothing + click bounce **[S: reframed/openscreen READMEs; constants not published]**. In `demo_stage.py` the cursor is baked in the source: we do not retime or redraw it. Future: detect it and re-render a smoothed cursor + click ripple (200-300 ms pulse, low opacity) **[S: clueso]**.

## 5. Transitions that feel smooth
- Default: **dissolve <= 0.3 s** (6-7 frames at 24 fps), eased; hard cuts between similar framings **[S: clueso <=0.3 s; techsmith: resist transitions until the cut is clean]**.
- **Push / whip** (0.35-0.45 s): outgoing slides left, incoming enters from the right, same direction and speed, directional motion blur peaking mid-move, cut at the blur midpoint **[S: nikon, capcut]**. Use once or twice per video, on section changes (e.g. "analysis" -> "document"). Overuse reads as a template **[S]**.
- **Match the camera**: end a shot on a framing/zoom that matches the start of the next (we end a shot at z 1.1 and start the next at z 1.1) so the dissolve is invisible **[I]**.
- **Match cut** on shape/position (card -> card) works when the UI actually lines up **[S: capcut]**.
- Speed ramps: typing, spinners and streaming text at **3-6x**; keep dialogs and results at 1x-1.6x; do not ramp anything people must read **[I]**. For slow-motion hits record 60 fps **[S: nikon]** (this repo outputs the highest source fps, max 60).
- J/L-cuts matter once audio exists (voice-over leads the picture) **[S]**; not applicable to silent output.
- Intro: fade from black 0.5-0.7 s; outro: pull back to wide + fade 1.2-1.5 s **[I]**.

## 6. Motion blur (the thing that makes camera moves look filmed)
Synthetic blur by **sub-frame accumulation**: render N sub-frames across the shutter window and average. 180-degree shutter = open half the frame interval, centred on the frame **[S: blender/blenderproc/remotion docs]**. Screen Studio exposes separate blur for cursor, zoom and screen movement; open-source clones use ~0.35 of a 0-1 slider **[S: openscreen #207/#221]**. In `demo_stage.py`: `blur` 0.5 default, gated to frames where the camera moves > ~2.5 px at output scale, 3-9 sub-frames **[I]**. Static frames stay perfectly sharp (text legibility).

## 7. Recording setup (tell the user before they record)
UI zoom 110-125 %, clean desktop/profile, 1:1 pixels, 30-60 fps (60 for fast scrolling), record at the highest resolution (4K source = sharp close-ups), hide bookmarks/notifications/personal tabs, use demo data **[S: clueso, focusee]**. Move slowly, pause on results for 1-2 s, do one flow per take.

## 8. Privacy checks before render (always)
Scan the sheets for: email addresses, usernames in sidebars, patient/customer names, file-picker dialogs showing personal files, recorder windows, notifications. Cut or reframe (zoom lower, shorten the shot to before the state flips); do not blur. List what remains in the report.

## 9. Plan file (`<folder>/_work/demo_plan.json`)
`demo_stage.py --example` prints a skeleton. Fields:
```jsonc
{ "source": "../rec.mp4", "out": "../Name_Demo.mp4", "fps": 24,
  "crop": {"x":0,"y":128,"w":1920,"h":908},               // app area after removing browser chrome (measure on a frame)
  "stage": {"win_frac":0.927,"radius":16,"glow":[[x,y,r,g,b],...]},
  "defaults": {"ease":"inout","smooth":0.12,"blur":0.5,"trans":{"type":"dissolve","d":0.25}},
  "shots": [ {"n":"hero","src":5.0,"sp":1,"d":6.2,"fadein":0.6,"fadeout":0,
              "trans":{"type":"push","d":0.4},               // transition INTO this shot: dissolve | push | dip
              "keys":[[t,fx,fy,zoom,"out"?],...] } ] }      // fx,fy in app pixels (after crop); t = output seconds; ease per key: inout|soft|out|in|linear|[x1,y1,x2,y2]
```
`src` = source start second; `sp` = playback speed; `d` = visible output seconds. Frames beyond `d` are used for the next dissolve.
Workflow: contact sheets with timestamps (`peek.py` or any frame grid) -> pick windows -> write plan -> `--q 0.5` draft (1080p, ~2 min) -> check frames of every move, every transition, every send/share dialog -> `--q 1.0` final (4K, ~6-8 min) -> `verify`-style checks (ffprobe tags, silent, duration, frame grid) -> 1080p H.264 copy for compatibility on request (`-profile:v high -crf 18 -pix_fmt yuv420p -movflags +faststart`).

## 10. Mistakes to avoid
Effects before cutting dead time; zoom that covers half a dialog; same zoom level on every shot (vary 1.0 / 1.3 / 1.6 / 2.1); linear moves; whip on every cut; shots that start mid-spinner for no reason; ending hard without a wide frame; personal data in frame; recorder/OS UI in frame; text blurred by a zoom that is still moving when the text must be read (settle first).

## Sources read (2026-12)
Vendor and tutorial pages, not research: screen.studio help; playwright-recast zoom-and-focus guide (defaults 1.5x/1.6x, 400 ms, ease-in-out, 200-300 snappy / 500-800 cinematic); openscreen PR #207/#221 (cubic-bezier/expo easing, blur from camera movement, 0.35 slider); clueso "tasteful screen-capture videos" (transition <= 0.3 s, zoom 5-10 %, click pulse 200-300 ms, 0.25-0.4 s after clicks); screenhance and techsmith demo guides (cut first, 1080p H.264 baseline); capcut tutorial-zoom, whip-pan and camera-transition guides (8-15 % push, visual change ~10 s, match direction); nikon pace-and-energy edits (110-120 % digital push, whip pan, 60 fps ramps); flowjam launch-video lists (30-90 s, product in first 10 s); blender/blenderproc/remotion docs (180-degree shutter = half frame, sub-frame samples); UI motion guides (easing matters more than duration; 100-200 / 200-400 / ~500 ms tiers; bounce 0.1-0.3 if any). Not found in any source: exact Screen Studio spring constants, dissolve frame counts, whip blur length: those are tuned by us.

## 11. Action-driven zoom + subtitles (preferred over fixed pushes)
Users read constant zooming as "maddening". Default: **stay wide** (z 1.0, whole window on the stage). Zoom **only when the cursor does something**: punch in ~0.7 s *before* the click, follow the cursor (focus nudged 25 % toward the centre), hold ~1.3 s after the click, ease out ~0.9 s, back to wide. Beats closer than ~1.3 s merge into one connected zoom. Zoom 1.75 default; read-only screens (reports, dashboards) stay wide.
- Track: `scripts/cursor_events.py <video> _work/ev.json` (8 fps frame-difference: cursor path = tiny diffs, click = UI-change burst; app-area crop fixed at 1920x908, edit the crop line for other layouts). No cv2 needed.
- Plan: set `"cursor": "ev.json"`; per shot `"beats": "auto"` (stops after a real move + click-like events, `max_beats`, `gap`) or explicit `[{"at": <source s>, "pos": [x,y]}]` (pos pins the focus when the cursor cannot be tracked, e.g. while video plays). `demo_stage.py <plan> --suggest` prints what auto picked.
- Subtitles: `"subtitles": {"size":0.024,"y":0.945,"pill":105}`; per shot `"sub": "text"` or `"subs": [[t0,t1,"text"]]`. <= 6 words, sentence case, soft pill, 0.25 s fades, screen-fixed in the stage margin; source them from the user's notes, describe the action ("Length annotation", "Switch between draft and all").
- Limits: auto beats find nothing when the picture is changing constantly (video playing, loading): pin a beat or leave the shot wide. Check every shot's contact sheet for dead zooms.
