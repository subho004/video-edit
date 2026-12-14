"""Compile-on-demand helper for the Swift tools in scripts/tools (macOS only)."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
def tool(name):
    src = os.path.join(HERE, "tools", name + ".swift")
    out = os.path.join(tempfile.gettempdir(), "video-edit-tools", name)
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        r = subprocess.run(["swiftc", "-O", src, "-o", out], capture_output=True, text=True)
        if r.returncode: sys.exit("swiftc failed (needs Xcode command line tools on macOS):\n" + r.stderr[-800:])
    return out
