"""
Tool: Repo Consistency (file roles, consistency rules, and file-chain couplings) — SIMP-D1-325

Reads tracked repo metadata from `docs/repo_consistency.yaml` and queries git's
tracked file list (`git ls-files`) to:
  1. Classify every tracked file into an ordered role and audience.
  2. Scan scoped files against consistency rules (with comment stripping and allowlists).
  3. Report coupled file chains when a file changes without its expected partners.

Usage:
    repo_consistency.py roles [--role NAME] [--audience AUD] [--unclassified] [--counts] [--json] [--root PATH]
    repo_consistency.py chains [--for PATH ...] [--staged] [--json] [--root PATH]
    repo_consistency.py audit [--rule ID] [--severity fail|warn] [--json] [--root PATH]
    simplex files roles | chains | audit

Exit codes:
    roles / chains: 0 ok, 1 error (missing or invalid config)
    audit:          0 clean (including warn-only hits), 1 fail-severity hits, unclassified files, or config error
"""

import argparse
import functools
import io
import json
import os
import re
import subprocess
import sys
import tokenize
from collections import Counter
from pathlib import Path

import yaml

try:
    from ._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

CONFIG_REL = "docs/repo_consistency.yaml"

VALID_SEVERITIES = ("fail", "warn")
CRITICAL_TERM_TAG_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")

BINARY_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp",
    ".woff", ".woff2", ".ttf", ".zip", ".pdf",
    ".db", ".sqlite", ".gpg",
})

_WALK_SKIP_DIRS = frozenset({".git", "venv", ".work", "__pycache__", "node_modules"})

_JS_COMMENT_SUFFIXES = frozenset({".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".css"})
_HASH_COMMENT_SUFFIXES = frozenset({".sh", ".yml", ".yaml"})
_HTML_COMMENT_SUFFIXES = frozenset({".html", ".xml", ".md"})

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def _norm_path(path: str) -> str:
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def _segment_to_regex(segment: str) -> str:
    out: list[str] = []
    i = 0
    n = len(segment)
    while i < n:
        ch = segment[i]
        if ch == "*":
            if i + 1 < n and segment[i + 1] == "*":
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
        i += 1
    return "".join(out)


@functools.lru_cache(maxsize=1024)
def _compile_glob(pattern: str) -> "re.Pattern[str]":
    norm = _norm_path(pattern)
    raw_parts = norm.split("/")
    parts: list[str] = []
    for part in raw_parts:
        if part == "**" and parts and parts[-1] == "**":
            continue
        parts.append(part)

    if parts == ["**"]:
        return re.compile(r"^.*$")

    chunks: list[str] = ["^"]
    n = len(parts)
    for i, part in enumerate(parts):
        if part == "**":
            if i == 0:
                chunks.append("(?:.+/)?")
            elif i == n - 1:
                chunks.append("/.*")
            else:
                chunks.append("(?:/(?:.+/)?)")
        else:
            if i > 0 and parts[i - 1] != "**":
                chunks.append("/")
            chunks.append(_segment_to_regex(part))
    chunks.append("$")
    return re.compile("".join(chunks))


def glob_match(path: str, pattern: str) -> bool:
    """Match a repo-relative path against a POSIX glob (*, ?, **)."""
    return bool(_compile_glob(pattern).match(_norm_path(path)))


def _require_str(value, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value


def _require_str_list(value, label: str, allow_empty: bool = True) -> list[str]:
    if value is None:
        if allow_empty:
            return []
        raise ValueError(f"{label} must be a non-empty list of strings")
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError(f"{label} must be a list of non-empty strings")
    if not allow_empty and not value:
        raise ValueError(f"{label} must not be empty")
    return list(value)


def load_config(root: Path) -> dict:
    """Read and validate `root / CONFIG_REL`. Raises ValueError on invalid config."""
    cfg_path = Path(root) / CONFIG_REL
    if not cfg_path.is_file():
        raise FileNotFoundError(f"consistency config not found: {cfg_path}")
    try:
        raw = cfg_path.read_text(encoding="utf-8")
        loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
        data = yaml.load(raw, Loader=loader)
    except yaml.YAMLError as e:
        raise ValueError(f"malformed YAML in {CONFIG_REL}: {e}") from e
    except OSError as e:
        raise ValueError(f"cannot read {CONFIG_REL}: {e}") from e

    if not isinstance(data, dict):
        raise ValueError(f"{CONFIG_REL}: top-level document must be a mapping")
    version = data.get("version")
    if type(version) is not int or version != 1:
        raise ValueError(f"{CONFIG_REL}: 'version' must be integer 1 (got {version!r})")

    raw_roles = data.get("roles")
    if not isinstance(raw_roles, list) or not raw_roles:
        raise ValueError(f"{CONFIG_REL}: 'roles' must be a non-empty list")

    roles: list[dict] = []
    role_names: set[str] = set()
    for idx, entry in enumerate(raw_roles):
        if not isinstance(entry, dict):
            raise ValueError(f"{CONFIG_REL}: roles[{idx}] must be a mapping")
        name = _require_str(entry.get("name"), f"roles[{idx}].name")
        if name in role_names:
            raise ValueError(f"{CONFIG_REL}: duplicate role name '{name}'")
        role_names.add(name)
        audience = _require_str(entry.get("audience"), f"roles[{idx}].audience")
        patterns = _require_str_list(entry.get("patterns"), f"roles[{idx}].patterns", allow_empty=False)
        description = entry.get("description", "")
        if not isinstance(description, str):
            raise ValueError(f"{CONFIG_REL}: roles[{idx}].description must be a string")
        roles.append({
            "name": name,
            "audience": audience,
            "patterns": patterns,
            "description": description,
        })

    raw_overrides = data.get("overrides")
    if raw_overrides is None:
        raw_overrides = {}
    if not isinstance(raw_overrides, dict):
        raise ValueError(f"{CONFIG_REL}: 'overrides' must be a mapping")
    overrides: dict[str, str] = {}
    for k, v in raw_overrides.items():
        path_key = _norm_path(_require_str(k, "overrides key"))
        role_val = _require_str(v, f"overrides[{k!r}]")
        if role_val not in role_names:
            raise ValueError(f"{CONFIG_REL}: overrides[{k!r}] references unknown role '{role_val}'")
        overrides[path_key] = role_val

    raw_rules = data.get("rules")
    if raw_rules is None:
        raw_rules = []
    if not isinstance(raw_rules, list):
        raise ValueError(f"{CONFIG_REL}: 'rules' must be a list")

    rules: list[dict] = []
    rule_ids: set[str] = set()
    for idx, entry in enumerate(raw_rules):
        if not isinstance(entry, dict):
            raise ValueError(f"{CONFIG_REL}: rules[{idx}] must be a mapping")
        rid = _require_str(entry.get("id"), f"rules[{idx}].id")
        if rid in rule_ids:
            raise ValueError(f"{CONFIG_REL}: duplicate rule id '{rid}'")
        rule_ids.add(rid)
        description = entry.get("description", "")
        if not isinstance(description, str):
            raise ValueError(f"{CONFIG_REL}: rules[{idx}].description must be a string")
        severity = entry.get("severity")
        if severity not in VALID_SEVERITIES:
            raise ValueError(
                f"{CONFIG_REL}: rule '{rid}' severity must be one of {VALID_SEVERITIES} (got {severity!r})"
            )
        pattern = _require_str(entry.get("pattern"), f"rule '{rid}'.pattern")
        ignore_case = entry.get("ignore_case", False)
        if not isinstance(ignore_case, bool):
            raise ValueError(f"{CONFIG_REL}: rule '{rid}'.ignore_case must be a boolean")
        skip_comments = entry.get("skip_comments", False)
        if not isinstance(skip_comments, bool):
            raise ValueError(f"{CONFIG_REL}: rule '{rid}'.skip_comments must be a boolean")
        flags = re.IGNORECASE if ignore_case else 0
        try:
            re.compile(pattern, flags)
        except re.error as e:
            raise ValueError(f"{CONFIG_REL}: rule '{rid}' has invalid regex {pattern!r}: {e}") from e

        r_roles = _require_str_list(entry.get("roles"), f"rule '{rid}'.roles", allow_empty=True)
        for rname in r_roles:
            if rname not in role_names:
                raise ValueError(f"{CONFIG_REL}: rule '{rid}' references unknown role '{rname}'")
        r_paths = _require_str_list(entry.get("paths"), f"rule '{rid}'.paths", allow_empty=True)
        r_exclude = _require_str_list(entry.get("exclude_paths"), f"rule '{rid}'.exclude_paths", allow_empty=True)
        r_allow_pats = _require_str_list(
            entry.get("allow_patterns"), f"rule '{rid}'.allow_patterns", allow_empty=True
        )
        for ap in r_allow_pats:
            try:
                re.compile(ap)
            except re.error as e:
                raise ValueError(
                    f"{CONFIG_REL}: rule '{rid}' has invalid allow_pattern {ap!r}: {e}"
                ) from e

        raw_allow_paths = entry.get("allow_paths")
        allow_paths: list[dict] = []
        if raw_allow_paths is not None:
            if not isinstance(raw_allow_paths, list):
                raise ValueError(f"{CONFIG_REL}: rule '{rid}'.allow_paths must be a list")
            for a_idx, ap_entry in enumerate(raw_allow_paths):
                if isinstance(ap_entry, dict):
                    ap_path = _require_str(ap_entry.get("path"), f"rule '{rid}'.allow_paths[{a_idx}].path")
                    ap_reason = ap_entry.get("reason", "")
                    if not isinstance(ap_reason, str):
                        raise ValueError(f"{CONFIG_REL}: rule '{rid}'.allow_paths[{a_idx}].reason must be a string")
                    allow_paths.append({"path": ap_path, "reason": ap_reason})
                else:
                    raise ValueError(f"{CONFIG_REL}: rule '{rid}'.allow_paths[{a_idx}] must be a mapping")

        rules.append({
            "id": rid,
            "description": description,
            "severity": severity,
            "pattern": pattern,
            "ignore_case": ignore_case,
            "skip_comments": skip_comments,
            "roles": r_roles,
            "paths": r_paths,
            "exclude_paths": r_exclude,
            "allow_patterns": r_allow_pats,
            "allow_paths": allow_paths,
        })

    raw_chains = data.get("chains")
    if raw_chains is None:
        raw_chains = []
    if not isinstance(raw_chains, list):
        raise ValueError(f"{CONFIG_REL}: 'chains' must be a list")

    chains: list[dict] = []
    chain_ids: set[str] = set()
    for idx, entry in enumerate(raw_chains):
        if not isinstance(entry, dict):
            raise ValueError(f"{CONFIG_REL}: chains[{idx}] must be a mapping")
        cid = _require_str(entry.get("id"), f"chains[{idx}].id")
        if cid in chain_ids:
            raise ValueError(f"{CONFIG_REL}: duplicate chain id '{cid}'")
        chain_ids.add(cid)
        description = entry.get("description", "")
        if not isinstance(description, str):
            raise ValueError(f"{CONFIG_REL}: chain '{cid}'.description must be a string")
        when_changed = _require_str_list(entry.get("when_changed"), f"chain '{cid}'.when_changed", allow_empty=False)
        check_also = _require_str_list(entry.get("check_also"), f"chain '{cid}'.check_also", allow_empty=False)
        symmetric = entry.get("symmetric", False)
        if not isinstance(symmetric, bool):
            raise ValueError(f"{CONFIG_REL}: chain '{cid}'.symmetric must be a boolean")
        chains.append({
            "id": cid,
            "description": description,
            "when_changed": when_changed,
            "check_also": check_also,
            "symmetric": symmetric,
        })

    raw_terms = data.get("critical_terms")
    if raw_terms is None:
        raw_terms = []
    if not isinstance(raw_terms, list):
        raise ValueError(f"{CONFIG_REL}: 'critical_terms' must be a list")

    critical_terms: list[dict] = []
    term_tags: set[str] = set()
    for idx, entry in enumerate(raw_terms):
        if not isinstance(entry, dict):
            raise ValueError(f"{CONFIG_REL}: critical_terms[{idx}] must be a mapping")
        tag = _require_str(entry.get("tag"), f"critical_terms[{idx}].tag")
        if not CRITICAL_TERM_TAG_RE.match(tag):
            raise ValueError(
                f"{CONFIG_REL}: critical_terms[{idx}].tag '{tag}' must be a lowercase slug ([a-z0-9][a-z0-9_.-]*)"
            )
        if tag in term_tags:
            raise ValueError(f"{CONFIG_REL}: duplicate critical_term tag '{tag}'")
        term_tags.add(tag)
        pattern = _require_str(entry.get("pattern"), f"critical_term '{tag}'.pattern")
        ignore_case = entry.get("ignore_case", True)
        if not isinstance(ignore_case, bool):
            raise ValueError(f"{CONFIG_REL}: critical_term '{tag}'.ignore_case must be a boolean")
        match_path = entry.get("match_path", True)
        if not isinstance(match_path, bool):
            raise ValueError(f"{CONFIG_REL}: critical_term '{tag}'.match_path must be a boolean")
        description = entry.get("description", "")
        if not isinstance(description, str):
            raise ValueError(f"{CONFIG_REL}: critical_term '{tag}'.description must be a string")
        flags = re.IGNORECASE if ignore_case else 0
        try:
            re.compile(pattern, flags)
        except re.error as e:
            raise ValueError(
                f"{CONFIG_REL}: critical_term '{tag}' has invalid regex {pattern!r}: {e}"
            ) from e
        critical_terms.append({
            "tag": tag,
            "pattern": pattern,
            "ignore_case": ignore_case,
            "match_path": match_path,
            "description": description,
        })

    return {
        "version": 1,
        "roles": roles,
        "overrides": overrides,
        "rules": rules,
        "chains": chains,
        "critical_terms": critical_terms,
    }


def _walk_files(root: Path) -> list[str]:
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _WALK_SKIP_DIRS)
        rel_dir = Path(dirpath).relative_to(root)
        for fn in filenames:
            rel = (rel_dir / fn).as_posix()
            if rel.startswith("./"):
                rel = rel[2:]
            found.append(rel)
    found.sort()
    return found


def tracked_files(root: Path) -> list[str]:
    """Return sorted POSIX paths of tracked files existing on disk (walks root if not a git repo)."""
    root = Path(root)
    if (root / ".git").exists():
        res = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode == 0:
            files = []
            for entry in res.stdout.split("\0"):
                if not entry:
                    continue
                rel = _norm_path(entry)
                if (root / rel).is_file():
                    files.append(rel)
            files.sort()
            return files
    return _walk_files(root)


def _all_non_ignored_files(root: Path, tracked: list[str]) -> list[str]:
    """Tracked plus untracked non-ignored files on disk, for checking chain targets pre-commit."""
    root = Path(root)
    if (root / ".git").exists():
        res = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode == 0:
            found = set(tracked)
            for entry in res.stdout.split("\0"):
                if not entry:
                    continue
                rel = _norm_path(entry)
                if (root / rel).is_file():
                    found.add(rel)
            return sorted(found)
    return tracked


def classify_files(files: list[str], config: dict) -> tuple[dict[str, str], list[str]]:
    """Map each path to its role name (overrides first, then ordered roles) and list unclassified paths."""
    overrides = config.get("overrides") or {}
    roles = config.get("roles") or []
    mapping: dict[str, str] = {}
    unclassified: list[str] = []

    for raw in files:
        path = _norm_path(raw)
        if path in overrides:
            mapping[path] = overrides[path]
            continue
        matched_role = None
        for role in roles:
            for pat in role["patterns"]:
                if glob_match(path, pat):
                    matched_role = role["name"]
                    break
            if matched_role is not None:
                break
        if matched_role is not None:
            mapping[path] = matched_role
        else:
            unclassified.append(path)

    return mapping, unclassified


_JS_REGEX_PREV_CHARS = frozenset("([,{;:?=!&|^~+*%->")
_JS_REGEX_PREV_KEYWORDS = frozenset({
    "return", "throw", "case", "typeof", "void", "delete",
    "in", "instanceof", "new", "else", "do", "of", "yield", "await",
})


def _prev_js_token_allows_regex(text: str, pos: int) -> bool:
    """True when a `/` at `pos` can begin a JS regex literal rather than division or JSX."""
    j = pos - 1
    while j >= 0 and text[j] in " \t\r\n":
        j -= 1
    if j < 0:
        return True
    ch = text[j]
    if ch == "<":
        # JSX closing tag `</div>`, never a regex literal.
        return False
    if ch in _JS_REGEX_PREV_CHARS:
        return True
    if ch.isalpha() or ch == "_" or ch == "$":
        start = j
        while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "_$"):
            start -= 1
        return text[start : j + 1] in _JS_REGEX_PREV_KEYWORDS
    return False


def _scan_js_regex_end(text: str, pos: int) -> int | None:
    """Return index right after closing `/` of a JS regex literal starting at `pos`, or None."""
    i = pos + 1
    n = len(text)
    in_class = False
    while i < n:
        ch = text[i]
        if ch == "\n":
            return None
        if ch == "\\" and i + 1 < n and text[i + 1] != "\n":
            i += 2
            continue
        if ch == "[":
            in_class = True
        elif ch == "]" and in_class:
            in_class = False
        elif ch == "/" and not in_class:
            return i + 1
        i += 1
    return None


_JS_SPECIAL_RE = re.compile(r"""//|/\*|"|'|`|/""")
_JS_DQUOTE_END_RE = re.compile(r'(?:\\[\s\S]|[^"\\\n])*(?:"|\n|$)')
_JS_SQUOTE_END_RE = re.compile(r"(?:\\[\s\S]|[^'\\\n])*(?:'|\n|$)")
_JS_BQUOTE_END_RE = re.compile(r"(?:\\[\s\S]|[^`\\])*(?:`|$)")


def _strip_js_comments(text: str) -> str:
    """Strip /* ... */ and // ... comments outside ', \", ` strings and regex literals."""
    out: list[str] = []
    i = 0
    n = len(text)

    while i < n:
        m = _JS_SPECIAL_RE.search(text, i)
        if m is None:
            out.append(text[i:])
            break
        start = m.start()
        if start > i:
            out.append(text[i:start])
        tok = m.group(0)

        if tok == "//":
            nl = text.find("\n", start + 2)
            if nl == -1:
                break
            out.append("\n")
            i = nl + 1
        elif tok == "/*":
            end = text.find("*/", start + 2)
            if end == -1:
                out.append("\n" * text.count("\n", start + 2))
                break
            nl_count = text.count("\n", start + 2, end)
            out.append("\n" * nl_count if nl_count else " ")
            i = end + 2
        elif tok == "/":
            if _prev_js_token_allows_regex(text, start):
                end = _scan_js_regex_end(text, start)
                if end is not None:
                    out.append(text[start:end])
                    i = end
                    continue
            out.append("/")
            i = start + 1
        elif tok == '"':
            end_m = _JS_DQUOTE_END_RE.match(text, start + 1)
            end = end_m.end() if end_m else start + 1
            out.append(text[start:end])
            i = end
        elif tok == "'":
            nxt = text[start + 1] if start + 1 < n else ""
            if start > 0 and text[start - 1].isalnum() and nxt.isalpha():
                out.append("'")
                i = start + 1
                continue
            end_m = _JS_SQUOTE_END_RE.match(text, start + 1)
            end = end_m.end() if end_m else start + 1
            out.append(text[start:end])
            i = end
        else:  # backtick template literal
            end_m = _JS_BQUOTE_END_RE.match(text, start + 1)
            end = end_m.end() if end_m else start + 1
            out.append(text[start:end])
            i = end

    return "".join(out)


def _strip_hash_comment_line(line: str) -> str:
    """Strip # comment outside single/double quotes on one line."""
    in_str: str | None = None
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_str is not None:
            if ch == "\\" and in_str == '"' and i + 1 < n:
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch in ("'", '"'):
            in_str = ch
            i += 1
            continue
        if ch == "#":
            return line[:i]
        i += 1
    return line


def _split_lines_exact(text: str, had_trailing_nl: bool) -> list[str]:
    """Split normalized text on `\\n`, trimming only the single trailing empty item
    when the original input ended with `\\n`. Preserves trailing empty lines created
    by stripping comments at EOF without a final newline."""
    lines = text.split("\n")
    if had_trailing_nl and lines and lines[-1] == "":
        lines.pop()
    return lines


def _strip_python_comments(text: str, had_trailing_nl: bool) -> list[tuple[int, str]]:
    lines = _split_lines_exact(text, had_trailing_nl)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                row, col = tok.start
                if 1 <= row <= len(lines):
                    lines[row - 1] = lines[row - 1][:col]
        return [(idx, line) for idx, line in enumerate(lines, 1)]
    except (tokenize.TokenError, IndentationError):
        return [(idx, _strip_hash_comment_line(line)) for idx, line in enumerate(lines, 1)]


def strip_comments(text: str, path: str) -> list[tuple[int, str]]:
    """Strip comments according to `path` extension while preserving 1-based line numbers."""
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if not norm:
        return []
    had_trailing_nl = norm.endswith("\n")
    suffix = Path(path).suffix.lower()

    if suffix in _JS_COMMENT_SUFFIXES:
        stripped = _strip_js_comments(norm)
        return [(idx, line) for idx, line in enumerate(_split_lines_exact(stripped, had_trailing_nl), 1)]

    if suffix == ".py":
        return _strip_python_comments(norm, had_trailing_nl)

    if suffix in _HASH_COMMENT_SUFFIXES:
        return [
            (idx, _strip_hash_comment_line(line))
            for idx, line in enumerate(_split_lines_exact(norm, had_trailing_nl), 1)
        ]

    if suffix in _HTML_COMMENT_SUFFIXES:
        stripped = _HTML_COMMENT_RE.sub(
            lambda m: ("\n" * m.group(0).count("\n")) if "\n" in m.group(0) else " ",
            norm,
        )
        return [(idx, line) for idx, line in enumerate(_split_lines_exact(stripped, had_trailing_nl), 1)]

    return [(idx, line) for idx, line in enumerate(_split_lines_exact(norm, had_trailing_nl), 1)]


def _read_text_if_nonbinary(full_path: Path) -> str | None:
    if full_path.suffix.lower() in BINARY_SUFFIXES:
        return None
    try:
        raw = full_path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:4096]:
        return None
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def _rule_matches_path(rule: dict, path: str, role: str | None) -> bool:
    r_roles = rule.get("roles") or []
    r_paths = rule.get("paths") or []
    if r_roles or r_paths:
        in_roles = role is not None and role in r_roles
        in_paths = any(glob_match(path, pat) for pat in r_paths)
        if not (in_roles or in_paths):
            return False
    for pat in rule.get("exclude_paths") or []:
        if glob_match(path, pat):
            return False
    for ap in rule.get("allow_paths") or []:
        if glob_match(path, ap["path"]):
            return False
    return True


def _compile_rule(rule: dict) -> tuple["re.Pattern[str]", list["re.Pattern[str]"]]:
    flags = re.IGNORECASE if rule.get("ignore_case") else 0
    rx = re.compile(rule["pattern"], flags)
    allow_rxs = [re.compile(ap) for ap in (rule.get("allow_patterns") or [])]
    return rx, allow_rxs


_SIMPLE_WORD_PATTERN_RE = re.compile(r"^\\b([A-Za-z0-9_-]+)\\b$")


def _make_prefilter(rule: dict, rx: "re.Pattern[str]"):
    """Return a fast whole-file prefilter callable(raw_text) -> bool, or None."""
    pat = rule["pattern"]
    if "^" in pat or "$" in pat:
        if not rule.get("skip_comments"):
            flags = (re.IGNORECASE if rule.get("ignore_case") else 0) | re.MULTILINE
            ml_rx = re.compile(pat, flags)
            return lambda text, _r=ml_rx: _r.search(text) is not None
        return None
    m = _SIMPLE_WORD_PATTERN_RE.match(pat)
    if m:
        word = m.group(1)
        if rule.get("ignore_case"):
            needle = word.lower()
            return lambda text, _n=needle: _n in text.lower()
        return lambda text, _w=word: _w in text
    return lambda text, _r=rx: _r.search(text) is not None


def scan_rules(
    root: Path,
    files: list[str],
    file_roles: dict[str, str],
    config: dict,
    rule_id: str | None = None,
) -> list[dict]:
    """Scan files matching each rule's scope and return a list of hit dicts."""
    root = Path(root)
    rules = config.get("rules") or []
    if rule_id is not None:
        rules = [r for r in rules if r["id"] == rule_id]
        if not rules:
            raise ValueError(f"unknown rule id: {rule_id}")

    compiled = []
    for rule in rules:
        rx, allow_rxs = _compile_rule(rule)
        compiled.append((rule, rx, allow_rxs, _make_prefilter(rule, rx)))

    raw_cache: dict[str, str | None] = {}
    lines_cache: dict[tuple[str, bool], list[tuple[int, str]]] = {}
    hits: list[dict] = []

    def _get_raw(rel_path: str) -> str | None:
        if rel_path not in raw_cache:
            full = root / rel_path
            raw_cache[rel_path] = _read_text_if_nonbinary(full) if full.is_file() else None
        return raw_cache[rel_path]

    def _get_lines(rel_path: str, skip_comments: bool) -> list[tuple[int, str]] | None:
        key = (rel_path, skip_comments)
        if key in lines_cache:
            return lines_cache[key]
        text = _get_raw(rel_path)
        if text is None:
            return None
        if skip_comments:
            result = strip_comments(text, rel_path)
        elif not text:
            result = []
        else:
            result = [
                (idx, line)
                for idx, line in enumerate(_split_lines_exact(text, text.endswith("\n")), 1)
            ]
        lines_cache[key] = result
        return result

    for raw_path in files:
        path = _norm_path(raw_path)
        role = file_roles.get(path)
        for rule, rx, allow_rxs, prefilter in compiled:
            if not _rule_matches_path(rule, path, role):
                continue
            raw_text = _get_raw(path)
            if raw_text is None:
                continue
            if prefilter is not None and not prefilter(raw_text):
                continue
            numbered = _get_lines(path, bool(rule.get("skip_comments")))
            if numbered is None:
                continue
            for lineno, line_text in numbered:
                if not rx.search(line_text):
                    continue
                if any(arx.search(line_text) for arx in allow_rxs):
                    continue
                hits.append({
                    "rule_id": rule["id"],
                    "severity": rule["severity"],
                    "path": path,
                    "line": lineno,
                    "text": line_text.strip(),
                    "description": rule["description"],
                })

    return hits


def chains_for(paths: list[str], config: dict) -> list[dict]:
    """Return every chain triggered by `paths`, with matched paths and expected/missing partners."""
    norm_paths = [_norm_path(p) for p in paths]
    results: list[dict] = []

    for chain in config.get("chains") or []:
        when_pats = chain["when_changed"]
        also_pats = chain["check_also"]
        symmetric = bool(chain.get("symmetric"))

        matched_when = [p for p in norm_paths if any(glob_match(p, pat) for pat in when_pats)]
        matched_also = (
            [p for p in norm_paths if any(glob_match(p, pat) for pat in also_pats)]
            if symmetric
            else []
        )

        if not matched_when and not matched_also:
            continue

        if symmetric and matched_when and matched_also:
            matched = list(dict.fromkeys(matched_when + matched_also))
            expected = list(dict.fromkeys(also_pats + when_pats))
        elif matched_when:
            matched = list(dict.fromkeys(matched_when))
            expected = list(also_pats)
        else:
            matched = list(dict.fromkeys(matched_also))
            expected = list(when_pats)

        missing = [pat for pat in expected if not any(glob_match(p, pat) for p in norm_paths)]
        results.append({
            "id": chain["id"],
            "description": chain["description"],
            "matched": matched,
            "expected": expected,
            "missing": missing,
        })

    return results


def check_staged(
    root: Path,
    staged_paths: list[str],
    added_lines: list[tuple[str, int, str]],
) -> dict:
    """Evaluate missed chains on `staged_paths` and consistency rules on `added_lines`."""
    root = Path(root)
    config = load_config(root)

    missed_chains = [c for c in chains_for(staged_paths, config) if c["missing"]]

    by_path: dict[str, list[tuple[int, str]]] = {}
    for raw_path, lineno, line_text in added_lines:
        by_path.setdefault(_norm_path(raw_path), []).append((lineno, line_text))

    all_paths = sorted(set(_norm_path(p) for p in staged_paths) | set(by_path.keys()))
    file_roles, _ = classify_files(all_paths, config)

    compiled = [(rule, *_compile_rule(rule)) for rule in (config.get("rules") or [])]
    stripped_file_cache: dict[str, dict[int, str] | None] = {}
    rule_hits: list[dict] = []

    def _stripped_map(rel_path: str) -> dict[int, str] | None:
        if rel_path in stripped_file_cache:
            return stripped_file_cache[rel_path]
        full = root / rel_path
        if not full.is_file():
            stripped_file_cache[rel_path] = None
            return None
        text = _read_text_if_nonbinary(full)
        if text is None:
            stripped_file_cache[rel_path] = {}
            return {}
        smap = dict(strip_comments(text, rel_path))
        stripped_file_cache[rel_path] = smap
        return smap

    for path, entries in by_path.items():
        full = root / path
        if full.suffix.lower() in BINARY_SUFFIXES:
            continue
        if full.is_file() and _read_text_if_nonbinary(full) is None:
            continue
        role = file_roles.get(path)
        for rule, rx, allow_rxs in compiled:
            if not _rule_matches_path(rule, path, role):
                continue
            skip_comments = bool(rule.get("skip_comments"))
            smap = _stripped_map(path) if skip_comments else None
            for lineno, raw_text in entries:
                if skip_comments:
                    if smap is not None and lineno in smap:
                        candidate = smap[lineno]
                    else:
                        single = strip_comments(raw_text, path)
                        candidate = single[0][1] if single else ""
                else:
                    candidate = raw_text
                if not rx.search(candidate):
                    continue
                if any(arx.search(candidate) for arx in allow_rxs):
                    continue
                rule_hits.append({
                    "rule_id": rule["id"],
                    "severity": rule["severity"],
                    "path": path,
                    "line": lineno,
                    "text": candidate.strip(),
                    "description": rule["description"],
                })

    return {"chains": missed_chains, "rule_hits": rule_hits}


def audit(root: Path, rule_id: str | None = None, config: dict | None = None) -> dict:
    """Run full classification, rule scan, and chain-target check against `root`."""
    root = Path(root)
    if config is None:
        config = load_config(root)
    files = tracked_files(root)
    file_roles, unclassified = classify_files(files, config)

    counts = Counter(file_roles.values())
    role_counts = {
        role["name"]: counts[role["name"]]
        for role in config["roles"]
        if counts[role["name"]]
    }

    hits = scan_rules(root, files, file_roles, config, rule_id=rule_id)
    fail_count = sum(1 for h in hits if h["severity"] == "fail")
    warn_count = sum(1 for h in hits if h["severity"] == "warn")

    broken_chains: list[dict] = []
    expanded_files: list[str] | None = None
    for chain in config.get("chains") or []:
        for field in ("when_changed", "check_also"):
            for pat in chain[field]:
                if any(glob_match(f, pat) for f in files):
                    continue
                if expanded_files is None:
                    expanded_files = _all_non_ignored_files(root, files)
                if not any(glob_match(f, pat) for f in expanded_files):
                    broken_chains.append({
                        "chain_id": chain["id"],
                        "field": field,
                        "pattern": pat,
                    })

    return {
        "total_files": len(files),
        "role_counts": role_counts,
        "unclassified": unclassified,
        "hits": hits,
        "fail_count": fail_count,
        "warn_count": warn_count,
        "broken_chains": broken_chains,
    }


def _staged_files_from_git(root: Path) -> list[str]:
    res = subprocess.run(
        ["git", "-C", str(root), "-c", "core.quotePath=false", "diff", "--cached", "--name-only", "-z"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return []
    return [_norm_path(p) for p in res.stdout.split("\0") if p]


def _cmd_roles(args: argparse.Namespace) -> int:
    root = args.root
    config = load_config(root)
    files = tracked_files(root)
    file_roles, unclassified = classify_files(files, config)
    role_meta = {r["name"]: r for r in config["roles"]}

    if args.role and args.role not in role_meta:
        print(f"ERROR unknown role '{args.role}'", file=sys.stderr)
        return 1

    if args.unclassified:
        if args.json:
            print(json.dumps({"unclassified": unclassified, "count": len(unclassified)}, indent=2))
        else:
            if not unclassified:
                print("0 unclassified tracked files")
            else:
                for p in unclassified:
                    print(p)
        return 0

    filtered = []
    for path, rname in sorted(file_roles.items()):
        meta = role_meta[rname]
        if args.role and rname != args.role:
            continue
        if args.audience and meta["audience"] != args.audience:
            continue
        filtered.append({"path": path, "role": rname, "audience": meta["audience"]})

    if args.counts:
        counts = Counter(item["role"] for item in filtered)
        summary = [
            {
                "role": r["name"],
                "audience": r["audience"],
                "count": counts[r["name"]],
                "description": r["description"],
            }
            for r in config["roles"]
            if (not args.role or r["name"] == args.role)
            and (not args.audience or r["audience"] == args.audience)
            and counts[r["name"]] > 0
        ]
        if args.json:
            print(json.dumps({
                "total_files": len(files),
                "matched_files": len(filtered),
                "unclassified_count": len(unclassified),
                "roles": summary,
            }, indent=2))
        else:
            for row in summary:
                print(f"{row['count']:4d}  {row['role']:24s}  [{row['audience']:11s}]  {row['description']}")
            print(f"Total: {len(filtered)} file(s) across {len(summary)} role(s); "
                  f"{len(unclassified)} unclassified")
        return 0

    if args.json:
        print(json.dumps({
            "files": filtered,
            "count": len(filtered),
            "unclassified": unclassified if (not args.role and not args.audience) else [],
        }, indent=2))
    else:
        for item in filtered:
            print(f"{item['role']:24s}  [{item['audience']:11s}]  {item['path']}")
    return 0


def _cmd_chains(args: argparse.Namespace) -> int:
    root = args.root
    config = load_config(root)

    paths: list[str] = []
    if args.for_paths:
        paths.extend(args.for_paths)
    if args.staged:
        paths.extend(_staged_files_from_git(root))

    if args.for_paths or args.staged:
        triggered = chains_for(paths, config)
        if args.json:
            print(json.dumps({"paths": [_norm_path(p) for p in paths], "chains": triggered}, indent=2))
        else:
            if not triggered:
                print("No file chains triggered")
            else:
                for ch in triggered:
                    status = "MISSING" if ch["missing"] else "OK"
                    print(f"[{status}] {ch['id']}: {ch['description']}")
                    print(f"  matched:  {', '.join(ch['matched'])}")
                    print(f"  expected: {', '.join(ch['expected'])}")
                    if ch["missing"]:
                        print(f"  missing:  {', '.join(ch['missing'])}")
        return 0

    chains = config.get("chains") or []
    if args.json:
        print(json.dumps({"chains": chains}, indent=2))
    else:
        for ch in chains:
            arrow = "<->" if ch["symmetric"] else "->"
            print(f"{ch['id']}: {', '.join(ch['when_changed'])} {arrow} {', '.join(ch['check_also'])}")
            if ch["description"]:
                print(f"  {ch['description']}")
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    root = args.root
    result = audit(root, rule_id=args.rule)

    hits: list[dict] = list(result["hits"])
    unclassified: list[str] = list(result["unclassified"])
    broken_chains: list[dict] = list(result["broken_chains"])
    if args.severity:
        hits = [h for h in hits if h["severity"] == args.severity]
    fail_count = sum(1 for h in hits if h["severity"] == "fail")
    warn_count = sum(1 for h in hits if h["severity"] == "warn")
    payload = {
        "total_files": result["total_files"],
        "role_counts": result["role_counts"],
        "unclassified": unclassified,
        "hits": hits,
        "fail_count": fail_count,
        "warn_count": warn_count,
        "broken_chains": broken_chains,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(
            f"Repo consistency audit: {payload['total_files']} tracked files, "
            f"{len(unclassified)} unclassified, "
            f"{fail_count} fail, {warn_count} warn, "
            f"{len(broken_chains)} broken chain(s)"
        )
        for path in unclassified:
            print(f"[UNCLASSIFIED] {path}")
        for h in hits:
            tag = "FAIL" if h["severity"] == "fail" else "WARN"
            print(f"[{tag}] {h['rule_id']}  {h['path']}:{h['line']}  {h['text']}")
        for bc in broken_chains:
            print(f"[BROKEN CHAIN] {bc['chain_id']} ({bc['field']}): {bc['pattern']} matches 0 files")

    return 1 if (fail_count > 0 or bool(unclassified)) else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="simplex files",
        description="Query tracked file roles, consistency rules, and file-chain couplings.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    roles_p = sub.add_parser("roles", help="List tracked files and their configured roles/audiences")
    roles_p.add_argument("--role", default=None, help="Filter to one role name")
    roles_p.add_argument("--audience", default=None, help="Filter to one audience")
    roles_p.add_argument("--unclassified", action="store_true", help="List tracked files matching no role")
    roles_p.add_argument("--counts", action="store_true", help="Show per-role file counts")
    roles_p.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    roles_p.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)

    chains_p = sub.add_parser("chains", help="Show file-chain couplings or check changed paths")
    chains_p.add_argument("--for", dest="for_paths", nargs="+", default=None,
                          help="Repo-relative path(s) to check against configured chains")
    chains_p.add_argument("--staged", action="store_true", help="Check currently staged git paths")
    chains_p.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    chains_p.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)

    audit_p = sub.add_parser("audit", help="Run full file-role, rule, and chain audit")
    audit_p.add_argument("--rule", default=None, help="Run only one rule by id")
    audit_p.add_argument("--severity", choices=VALID_SEVERITIES, default=None,
                         help="Filter reported rule hits by severity")
    audit_p.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    audit_p.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)

    args = parser.parse_args(argv)
    try:
        if args.command == "roles":
            return _cmd_roles(args)
        if args.command == "chains":
            return _cmd_chains(args)
        if args.command == "audit":
            return _cmd_audit(args)
    except (FileNotFoundError, ValueError) as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
