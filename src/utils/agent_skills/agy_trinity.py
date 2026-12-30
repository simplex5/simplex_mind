"""
Tool: Antigravity-only Trinity runner (SIMP-D1-338)
Purpose: Invoke the Antigravity-only read-only sparring partner `trinity` on
         `claude-opus-5-5-high` (`Claude Opus 5.5 (High)`) via headless `agy`,
         maintaining multi-turn `--resume` sessions and writing structured JSON +
         Markdown discussion transcripts for Neo <-> Trinity (or Orchestrator <->
         Trinity) debates and the future discussion visualizer (SIMP-D1-339).

Why headless `agy`: on `agy 1.6.4`, `invoke_subagent`'s `Model` enum does not expose
Claude models and `.agents/agents/*.md` frontmatter `model:` drops non-tier strings,
whereas `agy --model claude-opus-5-5-high --mode plan --output-format json` runs
genuine Claude Opus 5.5 (High) in read-only plan mode and returns `conversation_id`
for multi-turn `--resume`.

Strictly Antigravity-only: no files in `.claude/agents/` or `.hermes/agents/`.

Usage:
    venv/bin/python src/utils/agent_skills/agy_trinity.py ask \\
        --prompt "Let's review the caching design..." \\
        [--speaker neo] [--speaker-model "Gemini Neon (XHigh)"] \\
        [--session-file .work/TICKET/discussions/topic.session.json] \\
        [--transcript .work/TICKET/discussions/topic.json] \\
        [--topic "Caching design"] [--cwd /path] [--timeout 300] [--json]

    venv/bin/python src/utils/agent_skills/agy_trinity.py conclude \\
        --transcript .work/TICKET/discussions/topic.json \\
        --agreed "..." [--disagreed "..."] [--open "..."]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from ._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

TRINITY_MODEL_SLUG = "claude-opus-5-5-high"
TRINITY_MODEL_DISPLAY = "Claude Opus 5.5 (High)"
TRINITY_PROMPT_REL = ".agents/custom/trinity.md"
DEFAULT_TIMEOUT_SECS = 300
_RESUME_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_STRIPPED_AGY_ENV = (
    "ANTIGRAVITY_CONVERSATION_ID",
    "ANTIGRAVITY_ROOT_CONVERSATION_ID",
    "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_CSRF_TOKEN",
    "ANTIGRAVITY_TRAJECTORY_ID",
    "ANTIGRAVITY_SOURCE_METADATA",
)

DEFAULT_SPEAKER_MODELS: Dict[str, str] = {
    "neo": "Gemini Neon (XHigh)",
    "neo-low": "Gemini Neon (Low)",
    "agent-smith": "Gemini Neon (XHigh)",
    "orchestrator": "Antigravity Orchestrator",
}


class TrinityError(RuntimeError):
    """Raised when `trinity` cannot be invoked or returns an invalid result."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_trinity_instructions(repo: Path = REPO_ROOT) -> str:
    """Read `.agents/custom/trinity.md`."""
    path = Path(repo) / TRINITY_PROMPT_REL
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise TrinityError(f"missing {TRINITY_PROMPT_REL} under {repo}: {exc}") from None
    if not text:
        raise TrinityError(f"{TRINITY_PROMPT_REL} is empty")
    return text


def build_turn_prompt(
    message: str,
    *,
    speaker: str,
    instructions: Optional[str],
    is_first_turn: bool,
    topic: Optional[str] = None,
) -> str:
    """Format the prompt sent to `agy -p=...` for turn 1 or a resumed turn."""
    body = (message or "").strip()
    if not body:
        raise TrinityError("prompt message cannot be empty")
    who = (speaker or "orchestrator").strip()
    header = f"[Discussion partner: {who}]"
    if topic:
        header += f"\n[Topic: {topic.strip()}]"
    if is_first_turn:
        if not instructions:
            raise TrinityError("trinity instructions required on first turn")
        return f"{instructions}\n\n---\n{header}\n\n{body}"
    return f"{header}\n\n{body}"


def build_agy_command(
    prompt_text: str,
    *,
    resume_id: Optional[str] = None,
    agy_bin: str = "agy",
) -> List[str]:
    """Construct the read-only headless `agy` CLI command pinned to Claude Opus 5.5 High."""
    cmd = [
        agy_bin,
        "--model",
        TRINITY_MODEL_SLUG,
        "--mode",
        "plan",
        "--output-format",
        "json",
        "--dangerously-skip-permissions",
        "--disable-slash-commands",
    ]
    if resume_id is not None and str(resume_id) != "":
        rid = str(resume_id)
        if not _RESUME_ID_RE.fullmatch(rid):
            raise TrinityError(f"invalid resume_id: {rid!r}")
        cmd.extend(["--resume", rid])
    cmd.append(f"-p={prompt_text}")
    return cmd


def parse_agy_json(stdout: str) -> Dict[str, Any]:
    """Extract the JSON payload emitted by `agy --output-format json`."""
    text = (stdout or "").strip()
    if not text:
        raise TrinityError("agy returned empty stdout")
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    # Fallback: scan lines from the end for a standalone JSON object (in case agy logged preamble text).
    for line in reversed(text.splitlines()):
        stripped = line.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    return parsed
            except ValueError:
                continue
    raise TrinityError(f"could not parse JSON from agy output: {text[:300]!r}")


def _read_json_file(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_json_file(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def render_transcript_markdown(doc: Dict[str, Any]) -> str:
    """Render a structured discussion transcript dict into readable Markdown."""
    lines: List[str] = []
    topic = doc.get("topic") or "Discussion"
    lines.append(f"# {topic}")
    lines.append("")
    meta_bits = []
    if doc.get("created_at"):
        meta_bits.append(f"Started: {doc['created_at']}")
    if doc.get("trinity_conversation_id"):
        meta_bits.append(f"Trinity conversation: `{doc['trinity_conversation_id']}`")
    if meta_bits:
        lines.append(" · ".join(meta_bits))
        lines.append("")

    outcome = doc.get("outcome")
    if isinstance(outcome, dict) and any(outcome.get(k) for k in ("agreed", "disagreed", "open")):
        lines.append("## Outcome")
        lines.append("")
        if outcome.get("agreed"):
            lines.append(f"- **Agreed:** {outcome['agreed']}")
        if outcome.get("disagreed"):
            lines.append(f"- **Disagreed:** {outcome['disagreed']}")
        if outcome.get("open"):
            lines.append(f"- **Open:** {outcome['open']}")
        lines.append("")

    lines.append("## Transcript")
    lines.append("")
    for entry in doc.get("turns") or []:
        tnum = entry.get("turn", "?")
        speaker = entry.get("speaker", "unknown")
        model = entry.get("model") or ""
        ts = entry.get("timestamp") or ""
        dur = entry.get("duration_seconds")
        dur_str = f" · {dur:.1f}s" if isinstance(dur, (int, float)) else ""
        head = f"### Turn {tnum} — {speaker}"
        if model:
            head += f" ({model})"
        if ts or dur_str:
            head += f" — {ts}{dur_str}"
        lines.append(head)
        lines.append("")
        lines.append((entry.get("content") or "").strip())
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def append_transcript_exchange(
    transcript_path: Path,
    *,
    topic: Optional[str],
    speaker: str,
    speaker_model: str,
    prompt_text: str,
    trinity_response: str,
    conversation_id: Optional[str],
    duration_seconds: Optional[float],
    usage: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Append a speaker + trinity exchange to the JSON transcript and update its companion `.md`."""
    doc = _read_json_file(transcript_path)
    if not doc:
        doc = {
            "version": 1,
            "topic": topic or transcript_path.stem,
            "created_at": _utc_now(),
            "participants": [],
            "trinity_model": TRINITY_MODEL_DISPLAY,
            "trinity_model_slug": TRINITY_MODEL_SLUG,
            "trinity_conversation_id": conversation_id,
            "turns": [],
            "outcome": None,
        }
    if topic and not doc.get("topic"):
        doc["topic"] = topic
    if conversation_id:
        doc["trinity_conversation_id"] = conversation_id
    doc["updated_at"] = _utc_now()

    participants: List[Dict[str, str]] = list(doc.get("participants") or [])
    known_names = {p.get("name") for p in participants if isinstance(p, dict)}
    for pname, pmodel in ((speaker, speaker_model), ("trinity", TRINITY_MODEL_DISPLAY)):
        if pname not in known_names:
            participants.append({"name": pname, "model": pmodel})
            known_names.add(pname)
    doc["participants"] = participants

    turns: List[Dict[str, Any]] = list(doc.get("turns") or [])
    next_turn = len(turns) + 1
    now = _utc_now()
    turns.append({
        "turn": next_turn,
        "speaker": speaker,
        "model": speaker_model,
        "timestamp": now,
        "content": prompt_text.strip(),
    })
    trinity_turn: Dict[str, Any] = {
        "turn": next_turn + 1,
        "speaker": "trinity",
        "model": TRINITY_MODEL_DISPLAY,
        "model_slug": TRINITY_MODEL_SLUG,
        "timestamp": now,
        "duration_seconds": round(float(duration_seconds), 2) if isinstance(duration_seconds, (int, float)) else None,
        "conversation_id": conversation_id,
        "content": trinity_response.strip(),
    }
    if isinstance(usage, dict) and usage:
        trinity_turn["usage"] = usage
    turns.append(trinity_turn)
    doc["turns"] = turns

    _write_json_file(transcript_path, doc)
    md_path = transcript_path.with_suffix(".md")
    md_path.write_text(render_transcript_markdown(doc), encoding="utf-8")
    return doc


def record_outcome(
    transcript_path: Path,
    *,
    agreed: str,
    disagreed: str = "",
    open_items: str = "",
) -> Dict[str, Any]:
    """Attach the final Agreed / Disagreed / Open summary to an existing transcript."""
    doc = _read_json_file(transcript_path)
    if not doc:
        raise TrinityError(f"transcript not found or invalid JSON: {transcript_path}")
    doc["outcome"] = {
        "agreed": agreed.strip(),
        "disagreed": disagreed.strip(),
        "open": open_items.strip(),
        "recorded_at": _utc_now(),
    }
    doc["updated_at"] = _utc_now()
    _write_json_file(transcript_path, doc)
    transcript_path.with_suffix(".md").write_text(render_transcript_markdown(doc), encoding="utf-8")
    return doc


def ask_trinity(
    prompt: str,
    *,
    speaker: str = "orchestrator",
    speaker_model: Optional[str] = None,
    session_file: Optional[Path] = None,
    transcript: Optional[Path] = None,
    topic: Optional[str] = None,
    cwd: Optional[Path] = None,
    timeout: int = DEFAULT_TIMEOUT_SECS,
    repo: Path = REPO_ROOT,
    agy_bin: Optional[str] = None,
    runner=subprocess.run,
) -> Dict[str, Any]:
    """Send one discussion turn to Trinity (`claude-opus-5-5-high`) via headless `agy`."""
    resolved_bin = agy_bin or shutil.which("agy")
    if not resolved_bin:
        raise TrinityError("`agy` CLI not found on PATH (trinity is Antigravity-only)")

    session_data = _read_json_file(session_file) if session_file else {}
    resume_id = session_data.get("conversation_id")
    is_first = not bool(resume_id)
    instructions = load_trinity_instructions(repo) if is_first else None
    full_prompt = build_turn_prompt(
        prompt,
        speaker=speaker,
        instructions=instructions,
        is_first_turn=is_first,
        topic=topic or session_data.get("topic"),
    )
    cmd = build_agy_command(full_prompt, resume_id=resume_id, agy_bin=resolved_bin)
    run_cwd = str(cwd) if cwd else str(Path.cwd())
    child_env = {k: v for k, v in os.environ.items() if k not in _STRIPPED_AGY_ENV}
    child_env["SIMPLEX_AGY_NO_TAB"] = "1"

    t0 = time.monotonic()
    try:
        proc = runner(
            cmd,
            cwd=run_cwd,
            env=child_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise TrinityError(f"trinity timed out after {timeout}s") from None
    except OSError as exc:
        raise TrinityError(f"failed to launch agy: {exc}") from None

    elapsed = time.monotonic() - t0
    if proc.returncode != 0:
        err_detail = (proc.stderr or proc.stdout or "").strip()[:400]
        raise TrinityError(f"agy exited {proc.returncode}: {err_detail}")

    parsed = parse_agy_json(proc.stdout)
    status = str(parsed.get("status") or "").upper()
    if status and status != "SUCCESS":
        raise TrinityError(f"trinity run status={status}: {parsed.get('error') or parsed.get('response') or ''}")
    response = str(parsed.get("response") or "").strip()
    if not response:
        raise TrinityError("trinity returned an empty response")

    conv_id = parsed.get("conversation_id") or resume_id
    dur = parsed.get("duration_seconds")
    if not isinstance(dur, (int, float)):
        dur = elapsed
    usage = parsed.get("usage") if isinstance(parsed.get("usage"), dict) else None

    if session_file:
        new_session = {
            "conversation_id": conv_id,
            "model": TRINITY_MODEL_SLUG,
            "model_display": TRINITY_MODEL_DISPLAY,
            "topic": topic or session_data.get("topic"),
            "turns": int(session_data.get("turns") or 0) + 1,
            "created_at": session_data.get("created_at") or _utc_now(),
            "updated_at": _utc_now(),
        }
        _write_json_file(session_file, new_session)

    eff_speaker_model = speaker_model or DEFAULT_SPEAKER_MODELS.get(speaker.lower(), speaker)
    if transcript:
        append_transcript_exchange(
            transcript,
            topic=topic or session_data.get("topic"),
            speaker=speaker,
            speaker_model=eff_speaker_model,
            prompt_text=prompt,
            trinity_response=response,
            conversation_id=conv_id,
            duration_seconds=dur,
            usage=usage,
        )

    return {
        "ok": True,
        "agent": "trinity",
        "model": TRINITY_MODEL_DISPLAY,
        "model_slug": TRINITY_MODEL_SLUG,
        "conversation_id": conv_id,
        "resumed": not is_first,
        "duration_seconds": round(float(dur), 2),
        "response": response,
        "usage": usage,
        "session_file": str(session_file) if session_file else None,
        "transcript": str(transcript) if transcript else None,
    }


def _read_text_or_file(text: Optional[str], file_path: Optional[str], label: str) -> str:
    if file_path:
        try:
            return Path(file_path).read_text(encoding="utf-8")
        except OSError as exc:
            raise TrinityError(f"could not read {label} file {file_path}: {exc}") from None
    return text or ""


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Antigravity-only read-only sparring partner `trinity` (Claude Opus 5.5 High)."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ask = sub.add_parser("ask", help="Send one discussion turn to trinity (auto-resumes if --session-file exists).")
    p_ask.add_argument("--prompt", help="Discussion message for trinity.")
    p_ask.add_argument("--prompt-file", help="Path to a text file containing the prompt for trinity.")
    p_ask.add_argument("--speaker", default="orchestrator", help="Who is talking to trinity (e.g. neo, orchestrator).")
    p_ask.add_argument("--speaker-model", help="Optional display model of the speaker (e.g. 'Gemini Neon (XHigh)').")
    p_ask.add_argument("--session-file", type=Path, help="Session JSON file for multi-turn --resume continuity.")
    p_ask.add_argument("--transcript", type=Path, help="Discussion transcript JSON path (also writes companion .md).")
    p_ask.add_argument("--topic", help="Short title for the discussion transcript.")
    p_ask.add_argument("--cwd", type=Path, help="Working directory for agy (default: current directory).")
    p_ask.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECS, help="Timeout in seconds (default: 300).")
    p_ask.add_argument("--json", action="store_true", help="Print full JSON result instead of plain response text.")

    p_end = sub.add_parser("conclude", help="Record the final Agreed / Disagreed / Open summary on a transcript.")
    p_end.add_argument("--transcript", type=Path, required=True, help="Existing discussion transcript JSON path.")
    p_end.add_argument("--agreed", required=True, help="What the participants agreed on.")
    p_end.add_argument("--disagreed", default="", help="Any remaining points of disagreement.")
    p_end.add_argument("--open", dest="open_items", default="", help="Open questions or checks left for the user.")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "ask":
            prompt_text = _read_text_or_file(args.prompt, args.prompt_file, "prompt")
            result = ask_trinity(
                prompt_text,
                speaker=args.speaker,
                speaker_model=args.speaker_model,
                session_file=args.session_file,
                transcript=args.transcript,
                topic=args.topic,
                cwd=args.cwd,
                timeout=args.timeout,
            )
            if args.json:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            else:
                print(result["response"])
            return 0
        if args.cmd == "conclude":
            doc = record_outcome(
                args.transcript,
                agreed=args.agreed,
                disagreed=args.disagreed,
                open_items=args.open_items,
            )
            print(f"OK recorded outcome on {args.transcript} ({len(doc.get('turns') or [])} turns)")
            return 0
    except TrinityError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
