"""Hermes on_session_end adapter: ingest Hermes sessions after every turn (SIMP-D1-198).

Hermes fires on_session_end at the end of every turn (agent/turn_finalizer.py)
and ignores its answer. This runs `conversation_ingest.py --source hermes
--log` (incremental: the per-session watermark lives in ingest_state) so the
conversation history holds the turn without waiting for cron. Output is
ignored and every failure is silent; the ingest writes its own log line.

Turns can end faster than an ingest finishes: while an earlier run of this
adapter holds INGEST_LOCK (an OS file lock, released when its process ends,
so a killed run leaves nothing stale), the turn's ingest is skipped; the next
turn's run, or cron, picks up what it left.
"""
import contextlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import REPO_ROOT, read_payload, run_script

INGEST_LOCK = REPO_ROOT / "database" / "hermes_bridge" / "ingest.lock"
INGEST_TIMEOUT = 25   # seconds


def _try_lock(f) -> bool:
    """Take a non-blocking exclusive lock on the open file `f`; False when another process holds it."""
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(f) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


@contextlib.contextmanager
def ingest_lock():
    """Yields True while this process holds INGEST_LOCK, False when another one does
    (or the lock file cannot be opened)."""
    try:
        INGEST_LOCK.parent.mkdir(parents=True, exist_ok=True)
        f = open(INGEST_LOCK, "a+b")
    except OSError:
        yield False
        return
    try:
        held = _try_lock(f)
        try:
            yield held
        finally:
            if held:
                _unlock(f)
    finally:
        f.close()


def run_ingest() -> None:
    """The incremental Hermes ingest, output ignored, killed after INGEST_TIMEOUT."""
    run_script("conversation/conversation_ingest.py", {}, timeout=INGEST_TIMEOUT,
               args=("--source", "hermes", "--log"))


def main() -> int:
    read_payload()   # the payload names the session; the ingest reads every session that changed
    with ingest_lock() as held:
        if held:
            run_ingest()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
