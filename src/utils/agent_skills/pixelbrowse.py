"""
Tool: pixelbrowse — read a web page or a PDF as screenshots (SIMP-L3-083)
Purpose: runs `pixelshot` (StarTrail-org/PixelRAG, Apache-2.0, installed with `uv tool`)
         with the settings the pixelbrowse skill reads best: 1568-px strips, a wait for
         the page to settle, a browser found on every OS. pixelshot's own search misses
         Playwright's current macOS browsers (Chrome for Testing and the headless shell),
         so this finds one and hands it over as CHROME_PATH.

Usage:
    venv/bin/python src/utils/agent_skills/pixelbrowse.py <url-or-file>... --out <dir> [--wide] [--dpi N] [--no-text]
    venv/bin/python src/utils/agent_skills/pixelbrowse.py --check

Output: one block per capture: its folder, the strip count, whether the whole page was
captured, the page's text file (web pages; pixelshot --extract-text, on by default because a
sticky header or cookie banner covers part of every strip), then every strip's path, top of the
page first. Exit 1 when pixelshot is missing,
a target starts with '-', or no capture was written.

Standard library only: the brain's venv holds nothing of PixelRAG's (pip_guard).
"""

import argparse
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

# The release on PyPI (0.4.0) captures only the first screen of pages whose body box is
# one viewport tall (Wikipedia among them); upstream fixed it after (PixelRAG #131).
PIXELRAG_PIN = "a4a7894ac1949a6f2d94f7831a8adaa2f16b3e45"
INSTALL = f'uv tool install "pixelrag[pdf] @ git+https://github.com/StarTrail-org/PixelRAG@{PIXELRAG_PIN}"'
BROWSER_INSTALL = "uvx playwright install chromium"
TILE_HEIGHT = "1568"        # strip height; one 875x1568 strip costs 32x56 = 1,792 image tokens
PDF_DPI = "120"             # a US-letter page at 120 dpi is 1020x1320: 37x48 = 1,776 image tokens; 200 hits the 4,784 cap
WIDE_VIEWPORT = "1280"


def find_pixelshot() -> Optional[str]:
    """The pixelshot command: on PATH, else uv's tool folder (~/.local/bin)."""
    found = shutil.which("pixelshot")
    if found:
        return found
    for name in ("pixelshot", "pixelshot.exe"):
        candidate = Path.home() / ".local" / "bin" / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _newest_first(pattern: str) -> list:
    """Glob matches, the highest Playwright revision (the number after the last '-'
    of the revision folder) first."""
    def revision(path: str) -> int:
        for part in Path(path).parts:
            if part.startswith(("chromium-", "chromium_headless_shell-")):
                try:
                    return int(part.rsplit("-", 1)[1])
                except ValueError:
                    return -1
        return -1
    return sorted(glob.glob(pattern), key=revision, reverse=True)


def browser_candidates(system: str, home: Path, env: dict) -> list:
    """Paths to try, best first: CHROME_PATH, Playwright's headless shell (fastest),
    Playwright's full browser (Chrome for Testing, then the older Chromium layout),
    then an installed Chrome or Chromium."""
    paths = []
    if env.get("CHROME_PATH"):
        paths.append(env["CHROME_PATH"])
    if system == "Darwin":
        cache = home / "Library" / "Caches" / "ms-playwright"
        paths += _newest_first(str(cache / "chromium_headless_shell-*" / "chrome-headless-shell-mac*"
                                   / "chrome-headless-shell"))
        paths += _newest_first(str(cache / "chromium-*" / "chrome-mac*" / "Google Chrome for Testing.app"
                                   / "Contents" / "MacOS" / "Google Chrome for Testing"))
        paths += _newest_first(str(cache / "chromium-*" / "chrome-mac*" / "Chromium.app" / "Contents"
                                   / "MacOS" / "Chromium"))
        paths += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    elif system == "Windows":
        local = env.get("LOCALAPPDATA", "")
        if local:
            cache = Path(local) / "ms-playwright"
            paths += _newest_first(str(cache / "chromium_headless_shell-*" / "chrome-headless-shell-win*"
                                       / "chrome-headless-shell.exe"))
            paths += _newest_first(str(cache / "chromium-*" / "chrome-win*" / "chrome.exe"))
        for base in (env.get("PROGRAMFILES", r"C:\Program Files"),
                     env.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), local):
            if base:
                paths.append(str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"))
    else:
        cache = home / ".cache" / "ms-playwright"
        paths += _newest_first(str(cache / "chromium_headless_shell-*" / "chrome-headless-shell-linux*"
                                   / "chrome-headless-shell"))
        paths += _newest_first(str(cache / "chromium-*" / "chrome-linux*" / "chrome"))
        paths += ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
                  "/usr/bin/chromium-browser", "/usr/bin/chromium"]
    return paths


def find_browser(system: Optional[str] = None, home: Optional[Path] = None,
                 env: Optional[dict] = None) -> Optional[str]:
    """The first candidate that is an executable file, or None. On linux-x64 None is
    fine: pixelshot then downloads its own headless shell."""
    system = system or platform.system()
    home = home or Path.home()
    env = os.environ if env is None else env
    for path in browser_candidates(system, home, env):
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def status() -> tuple:
    """(ready, detail) for simplex doctor: ready when pixelshot and a browser are found
    (or pixelshot can fetch its own, linux-x64)."""
    shot = find_pixelshot()
    if not shot:
        return False, (f"pixelshot not installed; to use the pixelbrowse skill: {INSTALL}, then {BROWSER_INSTALL}; "
                       "for PDFs also poppler (brew install poppler / apt-get install poppler-utils)")
    browser = find_browser()
    if browser:
        return True, f"pixelshot {shot}, browser {browser}"
    if platform.system() == "Linux" and platform.machine() == "x86_64":
        return True, f"pixelshot {shot}; it downloads its own browser on first use"
    return False, f"pixelshot {shot} but no browser found; run: {BROWSER_INSTALL}"


def build_command(pixelshot: str, targets: list, out: str, wide: bool = False, dpi: str = PDF_DPI,
                  text: bool = True) -> list:
    """pixelshot's argument list. Each target is one argument; nothing passes through a shell.
    `text` saves each web page's text beside its strips (text.md): fixed headers and banners
    are drawn on every strip and hide what lies under them, the text does not."""
    cmd = [pixelshot, *targets, "--output", out, "--tile-height", TILE_HEIGHT, "--wait-network-idle",
           "--dpi", str(dpi)]
    if wide:
        cmd += ["--viewport-width", WIDE_VIEWPORT]
    if text:
        cmd.append("--extract-text")
    return cmd


def captures_since(out: Path, since: float) -> list:
    """Manifests (tiles.json) under `out` written at or after `since`, oldest first."""
    found = []
    for manifest in out.glob("*.tiles/tiles.json"):
        try:
            if manifest.stat().st_mtime >= since:
                found.append(manifest)
        except OSError:
            continue
    return sorted(found, key=lambda p: p.stat().st_mtime)


def describe(manifest: Path) -> str:
    """One capture as the lines the skill reads: folder, strip count, complete or not, strip paths."""
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"CAPTURE {manifest.parent}\n  ERROR unreadable tiles.json: {exc}"
    tiles = data.get("tiles") or []
    lines = [f"CAPTURE {manifest.parent}",
             f"  source: {data.get('url') or data.get('source') or '?'}",
             f"  strips: {len(tiles)}" + (f", page height {data['page_height']} px" if data.get("page_height") else "")]
    if data.get("complete") is False:
        lines.append("  INCOMPLETE: only part of the page was captured; say so in the answer"
                     + (f" ({data['reason']})" if data.get("reason") else ""))
    elif str(data.get("url") or "").startswith(("http://", "https://")):
        lines.append("  complete: the whole page height (a sticky header or cookie banner may still cover part of"
                     " every strip; check the text file when a strip looks cut)")
    else:
        lines.append("  complete: the whole page")
    text_file = manifest.parent / "text.md"
    if text_file.is_file():
        lines.append(f"  text: {text_file} ({text_file.stat().st_size} bytes)")
    lines += [f"  {manifest.parent / name}" for name in tiles]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read a web page or PDF as screenshots (pixelshot).")
    ap.add_argument("targets", nargs="*", help="URLs, PDFs, HTML or image files")
    ap.add_argument("--out", help="folder for the captures (the ticket's .work/<ID>/pixelbrowse)")
    ap.add_argument("--wide", action="store_true", help=f"desktop width ({WIDE_VIEWPORT} px) instead of 875")
    ap.add_argument("--dpi", type=int, default=int(PDF_DPI),
                    help=f"PDF resolution (default {PDF_DPI}; 200 for small print, at about 2.7x the tokens)")
    ap.add_argument("--no-text", action="store_true",
                    help="skip saving the page text (text.md); by default it is saved, since overlays hide part of the strips")
    ap.add_argument("--check", action="store_true", help="say whether pixelshot and a browser are ready")
    args = ap.parse_args(argv)

    if args.check:
        ready, detail = status()
        print(("OK " if ready else "MISSING ") + detail)
        return 0 if ready else 1
    if not args.targets or not args.out:
        ap.error("give one or more targets and --out <dir>")
    bad = [t for t in args.targets if t.startswith("-")]
    if bad:
        print(f"ERROR a target may not start with '-': {bad[0]}", file=sys.stderr)
        return 1
    pixelshot = find_pixelshot()
    if not pixelshot:
        print(f"ERROR pixelshot not installed. Install it: {INSTALL}, then {BROWSER_INSTALL}", file=sys.stderr)
        return 1

    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    browser = find_browser(env=env)
    if browser:
        env["CHROME_PATH"] = browser
    started = time.time() - 1
    proc = subprocess.run(build_command(pixelshot, args.targets, str(out), args.wide, args.dpi,
                                        text=not args.no_text),
                          env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    manifests = captures_since(out, started)
    for manifest in manifests:
        print(describe(manifest))
    log = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    failed = failures(log)
    if proc.returncode != 0 or len(manifests) < len(args.targets) or failed:
        print(f"ERROR {len(manifests)} of {len(args.targets)} target(s) captured (pixelshot exit {proc.returncode})",
              file=sys.stderr)
        for line in failed or log.strip().splitlines()[-5:]:
            print(f"  {line}", file=sys.stderr)
        if not browser and "No Chrome binary" in log:
            print(f"  no browser found: run {BROWSER_INSTALL}", file=sys.stderr)
        if "pdf2image" in log or "poppler" in log.lower():
            print(f"  PDF support missing: {INSTALL} --force, "
                  "and poppler (macOS: brew install poppler; Linux: apt-get install poppler-utils)", file=sys.stderr)
        return 1
    return 0


def failures(log: str) -> list:
    """pixelshot's per-target failure lines ('Failed to render <target>: <why>'), timestamps cut."""
    found = []
    for line in log.splitlines():
        if "Failed to render" in line:
            found.append(line[line.index("Failed to render"):])
    return found


if __name__ == "__main__":
    sys.exit(main())
