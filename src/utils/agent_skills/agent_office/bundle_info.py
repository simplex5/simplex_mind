"""
Tool: Bundle info — tie the committed office page bundle to its source
Purpose: office/dist/ is the ready-built page and is committed, so the office
         runs with no Node (SIMP-D2-161). This records a hash of the page's
         source beside the bundle; the test suite compares the two, so editing
         office/src without rebuilding fails a test on a machine with no Node.

Usage (after `npm run build` in office/):
    python src/utils/agent_skills/agent_office/bundle_info.py --write
    python src/utils/agent_skills/agent_office/bundle_info.py --check   # exit 1 when stale
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from .._common import REPO_ROOT
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT

OFFICE_DIR = REPO_ROOT / "office"
SOURCE_FILES = ("index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json")
INFO_NAME = "BUILD_INFO.json"
# Files an OS or an editor drops into a folder; never part of the page, never in git.
IGNORED_NAMES = ("Thumbs.db", "desktop.ini")


def source_files(office_dir: Path) -> list:
    files = [p for p in (office_dir / "src").rglob("*")
             if p.is_file() and not p.name.startswith(".") and p.name not in IGNORED_NAMES]
    files += [office_dir / name for name in SOURCE_FILES if (office_dir / name).is_file()]
    return sorted(files, key=lambda p: p.relative_to(office_dir).as_posix())


def compute_source_hash(office_dir: Path = OFFICE_DIR) -> str:
    """sha256 over every source file's relative path and bytes. CRLF is read as
    LF so a Windows checkout and a Linux one agree."""
    digest = hashlib.sha256()
    for path in source_files(office_dir):
        digest.update(path.relative_to(office_dir).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def recorded_hash(office_dir: Path = OFFICE_DIR) -> str:
    try:
        info = json.loads((office_dir / "dist" / INFO_NAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    return str(info.get("source_sha256", "")) if isinstance(info, dict) else ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Record or check the office page bundle's source hash")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="Record the current source hash in dist/")
    group.add_argument("--check", action="store_true", help="Exit 1 when the bundle is older than the source")
    parser.add_argument("--office-dir", type=Path, default=OFFICE_DIR)
    args = parser.parse_args()

    current = compute_source_hash(args.office_dir)
    if args.write:
        dist = args.office_dir / "dist"
        if not (dist / "index.html").is_file():
            print(f"ERROR no bundle at {dist} - run `npm run build` in {args.office_dir} first",
                  file=sys.stderr)
            return 1
        info = {"source_sha256": current,
                "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        (dist / INFO_NAME).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        print(f"OK recorded {current[:12]} in {dist / INFO_NAME}")
        return 0
    if recorded_hash(args.office_dir) == current:
        print(f"OK bundle matches source ({current[:12]})")
        return 0
    print("STALE office/dist was built from different source - run `npm run build` in office/, "
          "then bundle_info.py --write", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
