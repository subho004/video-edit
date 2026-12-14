# Headshot playbook (AI profile photos, portrait cut-outs for a website hero)

Use when the user wants profile pictures made from a video or photos, or a background-removed portrait for a page.
Scripts: `scripts/headshot_gen.py` (OpenRouter image model), `scripts/portrait_cutout.py` (transparent PNG, macOS),
`scripts/tools/face_landmarks.swift` (measure eye line / face centre), `scripts/tools/person_mask.swift`.
Key = `OPENROUTER_API_KEY` in `.env` (never print it; sending someone's photos to an outside model only on their request).

## 0. Be honest first
- It is an AI edit of the person's likeness. LinkedIn-style sites want a real likeness; some viewers dislike AI headshots when told.
  Say so once, offer the real-photo alternative (window light, 1.5-3 m, long lens) and keep going.
- The evidence for "colour X gets more clicks" is thin; do not invent a best colour. State sourced vs inferred, suggest an A/B test
  (swap photos for 1-2 weeks and compare profile views, or a rating service).

## 1. Research (subagents + web search; cite URLs; label sourced vs inference)
Run 2-3 in parallel: (a) background colour/psychology and brand colours, (b) composition for a circular crop, (c) best image
model for likeness. What held up: plain uncluttered backdrop, luminance contrast with dark hair/clothes, avoid pure white and
near-black, soft even front light, direct eye contact, natural slight smile; verification badges matter more than photo tweaks.
Weak/folklore: "blue = trust", exact face-fill percentages, golden-ratio faces, red attracts. No public likeness benchmark exists:
**test candidate models on the user's own frames** and pick by eye (nano-banana-3 kept identity best here; others slimmed the
face, lightened skin, widened the smile or went stern).

## 2. Source frames (the most important step)
- Sample frames every few seconds and choose 3-4 where the person looks straight at the lens, sharp, evenly lit, neutral/slight smile.
- **Phone/webcam at arm's length widens and darkens the face and adds colour casts and screen reflections.** If the user has a
  real profile photo with the true face shape, use it as the identity reference and use the video frames only for clothing/glasses.
  Say so in the prompt: "use image 1 for face shape and skin tone; images 2-3 only for clothing and glasses".
- Write a short **feature-lock** (face shape/width, skin tone in plain words, hairline, brows, eye shape, beard, glasses, clothes)
  and paste it into every prompt.

## 3. Generate
- Model default `google/gemini-nano-banana-3`; `--size 2K` for real detail (1K softens when enlarged).
- Max 3 parallel calls (402 `in_flight_budget_exhausted` otherwise). ~$0.05/image.
- Order: one identity master (grey backdrop) -> **background-only edits from the master** (keeps the face identical across
  colours) -> skin/white-balance fix -> pose/reframe -> eye fix. One change per pass; each pass can drift the face, so re-check.
- Skin tone: describe in plain words ("fair-wheatish, neutral warmth, no red/orange cast"), lighten in small steps (~1 stop), keep
  texture ("no smoothing"). Reflections/colour cast from the video make skin look darker and redder than it is.
- Backdrops: 2-stop gradients, lighter centre behind the head, desaturated. Coloured backdrops must not tint skin: put colour at
  the edges, say "do not reflect onto skin/glasses". Colours that worked: blue family (LinkedIn blue #4F86BF->#0A5299, slate
  navy, cool grey-blue), dark purple (#5B3F9E->#24123F) with a wine-red edge glow. Avoid warm beige/peach/orange (skin cast).

## 4. Body language and framing (from user feedback)
- **Open and approachable beats guarded.** Crossed or clasped hands read as closed/intimate; AI hands often have wrong fingers.
  Default: arms relaxed at the sides, **no hands in frame**, cut at mid-chest above the elbows, shoulders dropped and turned about
  15 deg, head back to the lens with a ~4 deg tilt, slight forward lean, warm smile (a hint of teeth is the most approachable).
- Keep the face **centred** and shoulders balanced around it: a 25 deg torso turn put the shoulders ~40 px off the face centre and
  the picture looked lopsided. Measure with `face_landmarks` (nose/eye midpoint vs frame centre) and the torso mask; 10 deg turn.
- Circular crop spec (convention, 1200 px square): head (hair top to chin) 50-60% of height, ~10% headroom, eye line ~38% from
  top, both shoulders reaching the frame edges, nothing important beyond radius 540 from the centre. Avoid close-ups (camera too near
  rated less trustworthy/competent in a published study).
- **Never let the sides crop the shoulders/arms.** If the model keeps tight framing, place the picture on a larger grey canvas
  (about 80% scale, top-aligned) and ask it to outpaint the grey: it adds full shoulders and sleeves.
- Do not cut a body part off in a way that looks mutilated: either show it whole or end the crop well before it (before hands).

## 5. Visual QA (the user will notice what you skip)
Zoom, do not eyeball the thumbnail:
1. **Eyes at 2-3x**: both pupils centred in the eye opening, equal white either side, matching catchlights, not looking sideways.
   Angled poses often drift one pupil outward: run an eyes-only fix pass ("both irises centred, looking at the lens, equal white,
   same catchlight, natural lids") and re-zoom. A "straight" thumbnail can still look wrong zoomed.
2. Glasses: no warped frames, no green/screen reflection in the lenses (it is inherited from the source frames).
3. Hair/ear edges: no halo, no cut-out fringe; skin texture kept; no extra fingers anywhere.
4. Face width/hairline/skin versus the identity reference; centre line; circle-crop preview at 300/88/44 px.
Report what you verified and what you could not (likeness is the user's call).

## 6. Cut-out for a page hero (`portrait_cutout.py`)
- Run on the final picture (2048 px working size). Check the hair edge on a light and a dark backdrop at 200%; purple/red backdrop
  fringe on flyaway hair is the usual defect (the script desaturates dark edge pixels).
- Crop to the subject box with a small side margin; bottom edge flat. Keep the real aspect ratio (do not force a square) and update
  the page's `width`/`height` props and display width to match; compare head size with the old image so it does not shrink.
- Put it under a new file name (image optimisers cache by URL) and point the page at the local file, not a remote absolute URL.
- Test the page at 390, 768, 1024, 1366, 1920 and 2560 px wide **after the entrance animations finish (wait ~10 s)**; check the
  arms/shoulders are not clipped by the image box or the section edge. Reset the viewport afterwards.
- Hydration warnings after hot reload usually come from a stale already-running dev server, not the change; do not kill a server you
  did not start (use the port it already serves, or start your own on another port).

## 7. Deliver
Folder `headshots/final/` with the chosen picture(s) as 1200 px square JPG (<8 MB) plus the transparent PNG if a page uses it;
keep earlier rounds in `previous/`. Ask which one; offer: more/less red, stronger angle, lighter skin, bigger head.
Keep names, places and personal details out of skill/docs files; work files stay in the work folder.
