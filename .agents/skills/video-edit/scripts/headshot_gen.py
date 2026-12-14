#!/usr/bin/env python3
"""Generate or edit a portrait with an OpenRouter image model (default google/gemini-nano-banana-3).

  headshot_gen.py --prompt-file p.txt --ref frame1.jpg --ref frame2.jpg --out out.png [--size 2K] [--aspect 1:1]

Key: OPENROUTER_API_KEY from the environment or the repo's .env. It is never printed or logged. Sending a person's
photos to an outside model is only done when the user asked for it and supplied the key.
Use at most 3 parallel jobs (more gives HTTP 402 'in_flight_budget_exhausted'); this script retries with back-off.
Prints one JSON line {ok, out} (no response text)."""
import argparse, base64, json, mimetypes, os, sys, time, urllib.request, urllib.error

def key():
    k = os.environ.get("OPENROUTER_API_KEY")
    if k: return k
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (os.getcwd(), os.path.join(here, "..", "..", "..", "..")):
        p = os.path.join(d, ".env")
        if os.path.exists(p):
            for l in open(p):
                if l.startswith("OPENROUTER_API_KEY="): return l.split("=", 1)[1].strip().strip('"')
    sys.exit("OPENROUTER_API_KEY not set (put it in .env, see .env.sample)")

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="google/gemini-nano-banana-3")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--prompt"); g.add_argument("--prompt-file")
    ap.add_argument("--ref", action="append", default=[], help="reference/input image (repeat); the first is the main one")
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="2K", help="1K, 2K or 4K (omit to use the model default)")
    ap.add_argument("--aspect", default="1:1")
    ap.add_argument("--retries", type=int, default=4)
    a = ap.parse_args()
    prompt = a.prompt or open(a.prompt_file).read()
    content = [{"type": "text", "text": prompt}]
    for p in a.ref:
        mt = mimetypes.guess_type(p)[0] or "image/png"
        content.append({"type": "image_url", "image_url": {"url": f"data:{mt};base64," + base64.b64encode(open(p, "rb").read()).decode()}})
    body = {"model": a.model, "modalities": ["image", "text"], "messages": [{"role": "user", "content": content}]}
    if a.size: body["image_config"] = {"aspect_ratio": a.aspect, "image_size": a.size}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key(), "Content-Type": "application/json"})
    for i in range(a.retries):
        try:
            r = json.load(urllib.request.urlopen(req, timeout=400)); break
        except urllib.error.HTTPError as e:
            print(f"retry {i+1}: HTTP {e.code}", file=sys.stderr); time.sleep(8 * (i + 1))
        except Exception as e:
            print(f"retry {i+1}: {type(e).__name__}", file=sys.stderr); time.sleep(8 * (i + 1))
    else:
        print(json.dumps({"ok": False})); sys.exit(1)
    ims = r["choices"][0]["message"].get("images") or []
    if not ims:
        print(json.dumps({"ok": False, "reason": "model returned no image (refusal or safety filter)"})); sys.exit(1)
    open(a.out, "wb").write(base64.b64decode(ims[0]["image_url"]["url"].split(",", 1)[1]))
    print(json.dumps({"ok": True, "out": a.out}))
main()
