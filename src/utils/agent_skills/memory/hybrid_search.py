"""
Tool: Hybrid Memory Search
Purpose: Combined BM25 (keyword) + Vector (semantic) search for optimal retrieval

Hybrid search approach:
- BM25 for exact token matching (good for specific terms)
- Vector search for semantic similarity (good for meaning)
- Combined scoring: 0.7 * bm25 + 0.3 * cosine (configurable)

Usage:
    python src/utils/agent_skills/memory/hybrid_search.py --query "important topic"
    python src/utils/agent_skills/memory/hybrid_search.py --query "what tools" --limit 10
    python src/utils/agent_skills/memory/hybrid_search.py --query "meeting" --bm25-weight 0.5
    python src/utils/agent_skills/memory/hybrid_search.py --query "learned" --semantic-only
    python src/utils/agent_skills/memory/hybrid_search.py --query "API key" --keyword-only
    python src/utils/agent_skills/memory/hybrid_search.py --query "old rule" --include-retired

Dependencies:
    - fastembed (local, preferred) or openai (fallback) — for the semantic half
    - rank_bm25 (optional, falls back to built-in BM25)
    - sqlite3 (stdlib)

Output:
    JSON with ranked results combining both search methods.
    When the semantic backend is unavailable, results degrade to keyword-only
    and the response says so explicitly (method + semantic_error fields).
"""

import sys
import json
import argparse
import re
import math
from typing import Optional, List, Dict, Any
from collections import Counter

# Optional .env loading — never a hard dependency
try:
    from .._common import load_dotenv_if_available
except ImportError:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import load_dotenv_if_available
load_dotenv_if_available()

# Import from sibling modules
try:
    from .semantic_search import scope_weigher, semantic_search
    from .memory_db import layout, read_scopes, scope_predicate, state_fields, visible_scopes, SPLIT
except ImportError:
    from semantic_search import scope_weigher, semantic_search
    from memory_db import layout, read_scopes, scope_predicate, state_fields, visible_scopes, SPLIT

# Try to import rank_bm25, fall back to simple implementation
try:
    from rank_bm25 import BM25Okapi
    HAS_BM25 = True
except ImportError:
    HAS_BM25 = False


def tokenize(text: str) -> List[str]:
    """Simple tokenizer for BM25."""
    # Lowercase, remove punctuation, split on whitespace
    text = text.lower()
    text = re.sub(r'[^\w\s]', ' ', text)
    tokens = text.split()
    # Remove very short tokens
    return [t for t in tokens if len(t) > 1]


def simple_bm25_score(query_tokens: List[str], doc_tokens: List[str],
                      avg_doc_len: float, doc_count: int,
                      doc_freqs: Dict[str, int], k1: float = 1.5, b: float = 0.75) -> float:
    """
    Simple BM25 scoring when rank_bm25 is not available.
    """
    score = 0.0
    doc_len = len(doc_tokens)
    doc_counter = Counter(doc_tokens)

    for term in query_tokens:
        if term in doc_counter:
            tf = doc_counter[term]
            df = doc_freqs.get(term, 1)
            idf = math.log((doc_count - df + 0.5) / (df + 0.5) + 1)

            numerator = tf * (k1 + 1)
            denominator = tf + k1 * (1 - b + b * (doc_len / avg_doc_len))

            score += idf * (numerator / denominator)

    return score


def get_all_entries_for_bm25(project_scope: str = 'auto', include_retired: bool = False) -> List[Dict[str, Any]]:
    """Get the entries for BM25 indexing (active ones, unless include_retired) — scoped by the shared predicate
    (the session's scope + 'you' by default, '*' every scope), which also
    enforces expiry (SIMP-D2-037). include_retired: also replaced, retired
    and expired entries (scope_predicate's include_inactive, SIMP-D1-183)."""
    pred_sql, pred_params = scope_predicate(project_scope, include_inactive=include_retired)
    scopes = visible_scopes(project_scope)          # their stores, each once (SIMP-D1-180)
    entries = [dict(row) for row in read_scopes(None if scopes is None else list(scopes), f'''
        SELECT id, type, content, source, importance, tags, created_at, scope,
               is_active, expires_at, superseded_by, context
        FROM memory_entries
        WHERE {pred_sql}
        ORDER BY importance DESC
    ''', pred_params)]
    if layout() == SPLIT:
        entries.sort(key=lambda e: -(e['importance'] or 0))   # across stores; stable within one
    return entries


def bm25_search(
    query: str,
    entries: Optional[List[Dict]] = None,
    limit: int = 20
) -> List[Dict[str, Any]]:
    """
    Perform BM25 keyword search.

    Args:
        query: Search query
        entries: Optional pre-loaded entries
        limit: Maximum results

    Returns:
        List of entries with BM25 scores
    """
    if entries is None:
        entries = get_all_entries_for_bm25()

    if not entries:
        return []

    query_tokens = tokenize(query)
    if not query_tokens:
        return []

    # Tokenize all documents
    doc_tokens_list = [tokenize(e['content']) for e in entries]

    if HAS_BM25:
        # Use rank_bm25 library
        bm25 = BM25Okapi(doc_tokens_list)
        scores = bm25.get_scores(query_tokens)
    else:
        # Fall back to simple BM25
        avg_doc_len = sum(len(d) for d in doc_tokens_list) / len(doc_tokens_list) if doc_tokens_list else 1

        # Calculate document frequencies
        doc_freqs = Counter()
        for doc_tokens in doc_tokens_list:
            unique_tokens = set(doc_tokens)
            for token in unique_tokens:
                doc_freqs[token] += 1

        scores = []
        for doc_tokens in doc_tokens_list:
            score = simple_bm25_score(
                query_tokens, doc_tokens, avg_doc_len,
                len(entries), doc_freqs
            )
            scores.append(score)

    # Combine with entries and sort
    scored_entries = []
    max_score = max(scores) if scores and max(scores) > 0 else 1

    for entry, score in zip(entries, scores):
        if score > 0:
            # Normalize score to 0-1
            normalized_score = score / max_score
            scored_entries.append({
                **entry,
                "bm25_score": round(normalized_score, 4),
                "bm25_raw": round(score, 4)
            })

    scored_entries.sort(key=lambda x: x['bm25_score'], reverse=True)
    return scored_entries[:limit]


def hybrid_search(
    query: str,
    entry_type: Optional[str] = None,
    limit: int = 10,
    bm25_weight: float = 0.7,
    semantic_weight: float = 0.3,
    min_score: float = 0.1,
    semantic_only: bool = False,
    keyword_only: bool = False,
    project_scope: str = 'auto',
    include_retired: bool = False
) -> Dict[str, Any]:
    """
    Perform hybrid BM25 + semantic search.

    Args:
        query: Search query
        entry_type: Optional type filter
        limit: Maximum results
        bm25_weight: Weight for BM25 scores (default 0.7)
        semantic_weight: Weight for semantic scores (default 0.3)
        min_score: Minimum combined score
        semantic_only: Only use semantic search
        keyword_only: Only use keyword search
        project_scope: every scope is searched (SIMP-D1-180): 'auto' (the
                       session's scope) or a scope name multiplies each
                       result's score by memory_db.scope_weight against it
                       (a scope the query names at 1.0) before ranking; '*' = --all-projects, unweighted.
                       min_score reads the unweighted score.
        include_retired: also search replaced, retired and expired memories
                       (SIMP-D1-183), ranked like any other; each result then
                       carries memory_db.state_fields ('state', and
                       'superseded_by' or 'retired_note'). Off, the output has
                       no 'state' key.

    Returns:
        dict with combined results, each with its scope
    """
    results = {
        "success": True,
        "query": query,
        "method": "hybrid",
        "weights": {"bm25": bm25_weight, "semantic": semantic_weight},
        "results": []
    }

    # Get entries for BM25: every scope, weighed by scope (SIMP-D1-180)
    read_scope, weigh = scope_weigher(project_scope, query)
    all_entries = get_all_entries_for_bm25(project_scope=read_scope, include_retired=include_retired)

    def state(entry) -> Dict[str, Any]:
        return state_fields(entry) if include_retired else {}

    # Filter by type if specified
    if entry_type:
        all_entries = [e for e in all_entries if e.get('type') == entry_type]

    if not all_entries:
        results["message"] = "No entries found"
        return results

    # Keyword-only search
    if keyword_only:
        results["method"] = "keyword_only"
        results["results"] = sorted(({
            "id": r["id"],
            "type": r["type"],
            "content": r["content"],
            "score": round(r["bm25_score"] * weigh(r["scope"]), 4),
            "bm25_score": r["bm25_score"],
            "semantic_score": None,
            "scope": r["scope"],
            **state(r)
        } for r in bm25_search(query, all_entries, limit=len(all_entries))),
            key=lambda r: r["score"], reverse=True)[:limit]
        return results

    # Semantic-only search
    if semantic_only:
        results["method"] = "semantic_only"
        sem_results = semantic_search(query, entry_type=entry_type, limit=limit, threshold=0.3,
                                      project_scope=project_scope, include_retired=include_retired)
        if sem_results.get("success"):
            results["results"] = [{
                "id": r["id"],
                "type": r["type"],
                "content": r["content"],
                "score": r["score"],
                "bm25_score": None,
                "semantic_score": r["similarity"],
                "scope": r["scope"],
                **{k: r[k] for k in ("state", "superseded_by", "retired_note") if k in r}
            } for r in sem_results.get("results", [])]
        return results

    # Full hybrid search
    # Step 1: BM25 search: every match, so the scope weighting below ranks
    # them all (a cut by the unweighted score first could drop the current
    # project's hit behind other projects', SIMP-D1-180)
    bm25_results = bm25_search(query, all_entries, limit=len(all_entries))
    bm25_scores = {r["id"]: r["bm25_score"] for r in bm25_results}

    # Step 2: Semantic search on candidates. If the backend is unavailable,
    # degrade to keyword-only — but say so instead of pretending it's hybrid.
    sem_results = semantic_search(query, entry_type=entry_type, limit=len(all_entries), threshold=0.2,
                                  project_scope='*',   # unweighted: the combined score is weighed below
                                  include_retired=include_retired)
    semantic_scores = {}
    if sem_results.get("success"):
        semantic_scores = {r["id"]: r["similarity"] for r in sem_results.get("results", [])}
    else:
        results["method"] = "keyword_only (semantic backend unavailable)"
        results["semantic_error"] = sem_results.get("error", "unknown")

    # Step 3: Combine scores
    all_ids = set(bm25_scores.keys()) | set(semantic_scores.keys())
    entries_by_id = {e["id"]: e for e in all_entries}
    combined = []

    for entry_id in all_ids:
        bm25 = bm25_scores.get(entry_id, 0)
        semantic = semantic_scores.get(entry_id, 0)

        # Combined score
        combined_score = (bm25_weight * bm25) + (semantic_weight * semantic)

        if combined_score >= min_score:
            entry_data = entries_by_id.get(entry_id)
            if entry_data:
                combined.append({
                    "id": entry_id,
                    "type": entry_data["type"],
                    "content": entry_data["content"],
                    "score": round(combined_score * weigh(entry_data["scope"]), 4),
                    "bm25_score": round(bm25, 4) if bm25 > 0 else None,
                    "semantic_score": round(semantic, 4) if semantic > 0 else None,
                    "importance": entry_data.get("importance"),
                    "scope": entry_data["scope"],
                    **state(entry_data)
                })

    # Sort by the scope-weighted combined score
    combined.sort(key=lambda x: x["score"], reverse=True)

    results["results"] = combined[:limit]
    results["total_candidates"] = len(all_ids)
    results["above_threshold"] = len(combined)

    return results


def main():
    parser = argparse.ArgumentParser(description='Hybrid Memory Search (BM25 + Semantic)')
    parser.add_argument('--query', required=True, help='Search query')
    parser.add_argument('--type', help='Filter by memory type')
    parser.add_argument('--limit', type=int, default=10, help='Maximum results')
    parser.add_argument('--bm25-weight', type=float, default=0.7,
                       help='Weight for BM25 keyword scores (0-1)')
    parser.add_argument('--semantic-weight', type=float, default=0.3,
                       help='Weight for semantic scores (0-1)')
    parser.add_argument('--min-score', type=float, default=0.1,
                       help='Minimum combined score threshold')
    parser.add_argument('--semantic-only', action='store_true',
                       help='Only use semantic/vector search')
    parser.add_argument('--keyword-only', action='store_true',
                       help='Only use keyword/BM25 search')
    parser.add_argument('--all-projects', action='store_true',
                       help='Rank every scope unweighted (default: every scope, the active '
                            "project's first, then 'you', then the others)")
    parser.add_argument('--include-retired', action='store_true',
                       help='also search replaced, retired and expired memories; each result says which')

    args = parser.parse_args()

    # Normalize weights
    total_weight = args.bm25_weight + args.semantic_weight
    if total_weight <= 0:
        parser.error("--bm25-weight and --semantic-weight must sum to > 0")
    bm25_w = args.bm25_weight / total_weight
    sem_w = args.semantic_weight / total_weight

    result = hybrid_search(
        query=args.query,
        entry_type=args.type,
        limit=args.limit,
        bm25_weight=bm25_w,
        semantic_weight=sem_w,
        min_score=args.min_score,
        semantic_only=args.semantic_only,
        keyword_only=args.keyword_only,
        project_scope='*' if args.all_projects else 'auto',
        include_retired=args.include_retired
    )

    if result.get('success'):
        count = len(result.get('results', []))
        stale = sum(1 for r in result.get('results', []) if r.get('state', 'active') != 'active')
        note = f" ({stale} not current)" if args.include_retired and stale else ""
        print(f"OK Found {count} results using {result.get('method', 'hybrid')} search{note}")
    else:
        print(f"ERROR {result.get('error')}")
        sys.exit(1)

    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
