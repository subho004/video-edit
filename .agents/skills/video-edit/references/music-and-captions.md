# Song names and captions (fresh, not the usual picks)

Use when the user asks for song ideas / music suggestions / "what song fits this", or for captions, hooks or on-screen text.
**Output is song NAMES only** (`Artist - Title` + link + one-line why). Never download audio. Licensing is the user's call: do not
raise it. The reel itself stays silent (see SKILL.md); names are for the user to add in the app.

## Why plain "suggest songs" fails
Chat models are tuned toward the most typical answer, and different models converge on the same one, so asking another model
adds little. They also invent songs, more often for obscure artists. The fix: (1) do not let the model name tracks directly,
(2) pull names from real catalogs, (3) force the tail, (4) verify every name, (5) remember what was already shown.

## Song workflow

### 1. Mood brief (from the footage, not from taste)
From `map.json` and the contact sheets (or the user's words), write: pace (slow / mid / fast), emotional arc (opening -> end),
texture (airy, gritty, warm, glossy), instrument ideas, BPM range, vocals OK or instrumental, era/region range, and what to avoid.
Ask the user for any seed: one track or artist they like (an anchor beats a mood alone).

### 2. Descriptors and tags, not tracks  (LLM step)
Use this prompt, one fresh call per angle (different region / decade / instrumentation each time, so answers do not converge):

```
Video mood brief: <brief>. Angle for this call: <e.g. "Brazil and Portugal, 1970-1985" | "instrumental electronic, 2015+" | "West African, any era">.
Do NOT name songs. Output JSON:
{"mood": "...", "bpm_range": [lo, hi], "instruments": [...], "tags": [ 10 short genre/sub-genre/texture tags, specific over generic ],
 "reference_artists_obscure": [ 5 artists with under ~50k monthly listeners that fit ],
 "avoid": [ ... ]}
Banned (already used or too obvious): <contents of the seen list>
```

### 3. Pull real tracks with a popularity window
```bash
S=.agents/skills/video-edit/scripts
python3 $S/music_suggest.py tags --tag "<tag1>" --tag "<tag2>" --op OR --pop-max 30 --max-listeners 30000 --count 15 --seen <folder>/_work/music_seen.txt
python3 $S/music_suggest.py similar --artist "<anchor artist>" --count 15 --seen <folder>/_work/music_seen.txt
```
- `tags`: ListenBrainz tag radio inside a popularity window (`--pop-max` 0-100, 0 = least popular). Sorted deepest-tail first.
- `--max-listeners N` drops artists above N distinct ListenBrainz listeners (e.g. 20000 niche, 2000 deep). Tiers in output:
  deep-tail <2k, niche <20k, known <100k, mainstream beyond. This is a relative signal from ListenBrainz users, not Spotify numbers.
- Tight caps shrink the pool (tested: two niche tags + `--max-listeners 30000` returned 1 name). If results are thin, drop to one tag,
  raise `--pop-max`, or run several single-tag calls with different angles and merge.
- `similar`: artists like an anchor (gives artists, so pick a track via the YouTube/Bandcamp links). The Labs endpoint can disappear; if it
  does, use `tags` with the anchor's tags.
- `--seen FILE` is the ban list: names (and their artists) in it are skipped and new results are appended. Reuse the same file for a project
  so repeats never come back. Run several angles/tag sets and merge, rather than one big query.
- Optional: ask the LLM (verbalized sampling) for extra candidates, e.g. "10 candidates for this mood, each with the probability you would
  otherwise pick it; return only those under 0.10", then **verify** them:
```bash
python3 $S/music_suggest.py verify candidates.txt --max-listeners 50000 --seen <folder>/_work/music_seen.txt   # lines "Artist - Title"
```
  `verify` checks each name exists on MusicBrainz (exact title and artist), adds popularity and links, and lists `not_verified` names.
  **Never present a name that failed verification.**

### 4. Shortlist
Return 10-15 names, mixed across tiers and regions, at most one per artist. Table: `Artist - Title | tier | tags | why it fits this footage
(one line: tempo, texture, where it could land the hook/ending) | link`. Say which came from catalogs vs the LLM brainstorm.
Offer: "more like #N", "darker/brighter", "different region". Re-run with the seen file; do not repeat names.

Also useful for the user, no scripting: cosine.club and diggercamp.com (paste a track link, get similar-sounding unknowns), Bandcamp tag pages.
If a step fails (offline, rate limit, endpoint gone), say so and fall back to the LLM brainstorm with the ban list, marked unverified.

## Caption / hook / on-screen text workflow

1. **Voice file**: read `references/caption-voice.md` (the user's own captions, ban list). If it is empty, ask for 5-10 real past captions once.
2. **Generate wide**: ask for 15 variants with probabilities, then keep the low-probability ones ("return only those under 0.10").
   Vary the angle per call (outcome-first, problem-first, constraint, specific number, deadpan, plain description).
3. **Specificity filter**: keep only lines with a number, a named object, a time/place detail, or a sensory image. Drop feeling words with no object.
4. **Ban list pass**: reject anything with the banned phrases below. Then run the repo's `humanizer` skill once. Then pick or splice by hand.
5. **Present 3-5 finalists** with the angle named, not 15. Never invent facts about the product or footage.

Instagram mechanics (secondary sources, treat as directional): max 5 hashtags (0-5 specific ones); plain keywords inside the caption sentences;
only ~55 characters show before truncation, so lead with the distinctive line; the Reel itself matters more than the caption
(watch time, likes and sends per reach were named as top signals). No solid data exists on caption length or comment-bait.
Product demos: show the result first; hook text inside 2-3 s; many watch muted. Rotate CTAs (send to someone / save for later / keyword / none).
Hook shapes: outcome-first "Receipt scanned. 4 seconds." | problem-first | specific number "11 steps down to 2." | constraint "One screen. No setup."
Safe zones: keep text away from the top ~14%, bottom ~35%, sides ~6% of the frame; check in the real app.

Ban phrases: "POV:", "Wait for it", "Here's why", "You won't believe", "Game changer", "Stop scrolling", "Let me explain", "Did you know",
"Unpopular opinion", "Tag someone who", "Hidden gem", "Elevate", "Unlock", "Dive in", "Delve", "It's not X, it's Y", "Here's the thing",
"Let that sink in", "Trust me", "Perfect for", "Seamless", "Journey", "Vibes", "Life hack", "You need this", "Follow for more",
em dashes, an emoji on every line.

Swipe file idea: keep a sheet of hooks from small creators and non-social sources (film titles, book chapter names, signage). Borrow the
structure and rhythm, never the words.

## Evidence notes
Backed by peer-reviewed work: typicality bias and verbalized sampling (arXiv 2510.01171), cross-model sameness (arXiv 2510.22954).
Everything else here (constraints, anchors, ban lists, few-shot voice) is practice-based, not measured for music or captions.
