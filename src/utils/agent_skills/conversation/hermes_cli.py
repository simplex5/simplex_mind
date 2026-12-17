"""
Tool: conversation_ingest.py's Hermes half (SIMP-D2-060, SIMP-L3-003,
      SIMP-D1-198, SIMP-D1-246)
Purpose: the `--source claude|hermes|all` handling of conversation_ingest.py, reached from
develop's main() by seam lines marked `# hermes-seam (SIMP-D1-246)`, so a merge of develop
applies to conversation_ingest.py cleanly. Each seam is one call on the Seam object main()
makes before it parses its arguments:

    hermes = Seam(<conversation_ingest module>, parser)   # adds --source
    if hermes.handled(args): return                        # resolves the source; the Hermes-only run
    line = hermes.claude_log_line(args, line, stamp, result)   # --log: no Claude folders is no error
    line = hermes.log_line(args, line)                     # --log: "; <the Hermes half>"
    if hermes.finished(args, result): return               # no Claude folders / --quiet: Hermes, then done
    hermes.run(args)                                       # after the Claude summary

--source defaults to 'all' when the Hermes state.db exists, else 'claude'; 'claude' leaves
develop's main() exactly as it is. The module object is passed in, never imported back:
conversation_ingest.py runs as __main__, as `conversation_ingest` and as a package member,
and the seam must read (and tests patch) the copy that is running.
"""

import datetime
import sys
import traceback

import yaml


def _hermes_allowed_cwds(ci) -> set:
    """Normalised cwd set for Hermes session scoping: every projects.yaml
    project path plus the simplex_mind repo root."""
    cwds = {ci._norm_path_key(ci._REPO_ROOT)}
    config_path = ci._REPO_ROOT / "projects.yaml"
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}
        for info in (config.get("projects") or {}).values():
            p = info.get("path")
            if p:
                cwds.add(ci._norm_path_key(p))
    except (OSError, yaml.YAMLError):
        pass  # repo root alone still scopes correctly
    return cwds


def run_hermes_ingestion(ci, dry_run: bool = False) -> dict:
    """Ingest from Hermes state.db. Returns stats or {'error': ...}."""
    import hermes_ingest
    if not hermes_ingest.hermes_db_available():
        return {'error': f"Hermes state.db not found at {hermes_ingest.hermes_db_path()}",
                'messages_inserted': 0}
    conn = ci.get_connection()
    try:
        allowed = _hermes_allowed_cwds(ci)
        if dry_run:
            sessions = hermes_ingest.collect_sessions(
                hermes_ingest.hermes_db_path(), allowed)
            return {'sessions_seen': len(sessions),
                    'messages_inserted': sum(len(s['messages']) for s in sessions.values()),
                    'dry_run': True}
        stats = hermes_ingest.ingest_hermes(
            hermes_ingest.hermes_db_path(), conn, allowed)
        conn.commit()
        return stats
    except Exception as e:  # fail-open: hermes problems must not break claude ingest
        return {'error': f"Hermes ingest failed: {e}", 'messages_inserted': 0}
    finally:
        conn.close()


def _hermes_log_part(ci, dry_run: bool) -> str:
    """The Hermes half of a --log line, after the time stamp: `ok: hermes N
    sessions, M messages`, `ERROR: ...` or `EXCEPTION:` with the traceback;
    never raises."""
    try:
        h = run_hermes_ingestion(ci, dry_run=dry_run)
        if 'error' in h:
            return f"ERROR: {h['error']}"
        return f"ok: hermes {h.get('sessions_seen', 0)} sessions, {h['messages_inserted']} messages"
    except Exception:
        return f"EXCEPTION:\n{traceback.format_exc()}"


def _append_log(ci, line: str) -> None:
    try:
        log_path = ci._REPO_ROOT / 'logs' / 'conversation_ingest.log'
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass  # a broken log file must never break the hook


def _log_hermes_only(ci, dry_run: bool) -> None:
    """`--source hermes --log`: one line in logs/conversation_ingest.log and never
    an exception or a nonzero exit, the same --log contract as the Claude path
    (SIMP-D1-051)."""
    stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    _append_log(ci, f"{stamp} {_hermes_log_part(ci, dry_run)}")


class Seam:
    """One conversation_ingest main() run's Hermes half; see the module docstring."""

    def __init__(self, ci, parser):
        self.ci = ci
        self.run_hermes = False
        parser.add_argument('--source', choices=['claude', 'hermes', 'all'], default=None,
                            help="Ingest source: Claude JSONL, Hermes state.db, or both "
                                 "(default: 'all' when Hermes state.db exists, else 'claude')")

    def _no_claude_dirs(self, args) -> bool:
        return not self.ci._discover_source_dirs(scan_all=args.scan_all, extra_dirs=args.source_dirs)

    def handled(self, args) -> bool:
        """Resolve the source; run the Hermes-only path (--source hermes) and say so.
        --stats and --rebuild-headers without --log fall through to their own
        branches, as with any other source."""
        # Explicit flag wins; otherwise include Hermes when its state.db exists on this
        # machine (SIMP-D2-060).
        import hermes_ingest
        source = args.source or ('all' if hermes_ingest.hermes_db_available() else 'claude')
        run_claude = source in ('claude', 'all')
        self.run_hermes = source in ('hermes', 'all')
        if not (self.run_hermes and not run_claude and (args.log or not (args.stats or args.rebuild_headers))):
            return False
        if args.log:
            _log_hermes_only(self.ci, args.dry_run)
            return True
        result = run_hermes_ingestion(self.ci, dry_run=args.dry_run)
        if 'error' in result:
            print(f"ERROR: {result['error']}", file=sys.stderr)
            sys.exit(1)
        if not args.quiet:
            mode = "DRY RUN" if args.dry_run else "incremental"
            print(f"Hermes ingestion ({mode}): {result.get('sessions_seen', 0)} sessions, "
                  f"{result['messages_inserted']} messages"
                  + (" (dry run - nothing written)" if args.dry_run else ""))
        return True

    def claude_log_line(self, args, line: str, stamp: str, result: dict) -> str:
        """--log: as without --log (SIMP-L3-003), no Claude transcript dirs is not an
        error while Hermes ingestion is due; the line's warnings are kept."""
        if self.run_hermes and 'error' in result and self._no_claude_dirs(args):
            line = line.replace(f"{stamp} ERROR: {result['error']}",
                                f"{stamp} claude skipped: no source directories found", 1)
        return line

    def log_line(self, args, line: str) -> str:
        """--log with source 'all' (the default once a Hermes state.db exists): the cron
        line carries Hermes too (SIMP-D1-198); a Claude-only machine resolves to
        'claude' and its line is develop's."""
        if self.run_hermes:
            line += f"; {_hermes_log_part(self.ci, args.dry_run)}"
        return line

    def finished(self, args, result: dict) -> bool:
        """Before develop's error exit and its --quiet return: SIMP-L3-003, no Claude
        transcript dirs on this machine must not kill the combined run, and --quiet
        still runs Hermes. True when the run is complete."""
        if not self.run_hermes:
            return False
        if 'error' in result:
            if not self._no_claude_dirs(args):
                return False                     # develop prints the error and exits 1
            if not args.quiet:
                print("Claude ingestion skipped: no source directories found")
        elif not args.quiet:
            return False                         # develop prints its summary; run() follows
        self.run(args)
        return True

    def run(self, args) -> None:
        """The Hermes half of a run without --log."""
        if not self.run_hermes:
            return
        h = run_hermes_ingestion(self.ci, dry_run=args.dry_run)
        if 'error' in h:
            print(f"Hermes ingestion skipped: {h['error']}")
        elif not args.quiet:
            print(f"Hermes: {h.get('sessions_seen', 0)} sessions, "
                  f"{h['messages_inserted']} messages"
                  + (" (dry run)" if args.dry_run else ""))
