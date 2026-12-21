"""
Tool: Semantic Memory Search
Purpose: Search memory entries by semantic similarity using vector embeddings

Semantic memory search:
- Generate embedding for query
- Find most similar memories using cosine similarity
- Return ranked results with similarity scores

Usage:
    python src/utils/agent_skills/memory/semantic_search.py --query "important topic"
    python src/utils/agent_skills/memory/semantic_search.py --query "what tools do I use" --limit 10
    python src/utils/agent_skills/memory/semantic_search.py --query "meeting notes" --type event
    python src/utils/agent_skills/memory/semantic_search.py --query "learned behavior" --threshold 0.7

Dependencies:
    - fastembed (local, preferred) or openai (fallback) — via embed_memory
    - sqlite3 (stdlib)
    - cosine similarity is pure Python (no numpy required)

Env Vars:
    - OPENAI_API_KEY (only for the OpenAI fallback)

Output:
    JSON with ranked results and similarity scores
"""

import sys
import json
import argparse
import math
from typing import Optional, List, Dict, Any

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
    from .embed_memory import generate_embedding, bytes_to_embedding
    from .memory_db import (layout, read_scopes, resolve_id, scope_predicate, scope_weight, state_fields,
                          visible_scopes, SPLIT)
except ImportError:
    from embed_memory import generate_embedding, bytes_to_embedding
    from memory_db import (layout, read_scopes, resolve_id, scope_predicate, scope_weight, state_fields,
                        visible_scopes, SPLIT)


def scope_weigher(project_scope: str = 'auto', query: str = ""):
    """(the predicate scope to read, {scope: factor} function) of a search
    (SIMP-D1-180): every scope is read; 'auto' or a scope name weighs each
    memory by memory_db.scope_weight against that scope (the session's for
    'auto'), a scope the query names (memory_tree.named_scopes) at 1.0;
    '*' (--all-projects) weighs every memory 1.0."""
    cache: Dict[Any, float] = {}
    named = _named_scopes(query) if project_scope != '*' else ()

    def weigh(scope) -> float:
        if scope not in cache:
            cache[scope] = scope_weight(scope, project_scope, named=named)
        return cache[scope]
    return '*', weigh


def _named_scopes(query: str) -> tuple:
    try:
        from . import memory_tree
    except ImportError:
        import memory_tree
    return memory_tree.named_scopes([query])


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """
    Calculate cosine similarity between two vectors.

    Args:
        vec1: First vector
        vec2: Second vector

    Returns:
        Similarity score between -1 and 1
    """
    if len(vec1) != len(vec2):
        raise ValueError("Vectors must have same length")

    dot_product = sum(a * b for a, b in zip(vec1, vec2))
    magnitude1 = math.sqrt(sum(a * a for a in vec1))
    magnitude2 = math.sqrt(sum(b * b for b in vec2))

    if magnitude1 == 0 or magnitude2 == 0:
        return 0.0

    return dot_product / (magnitude1 * magnitude2)


def get_all_embeddings(
    entry_type: Optional[str] = None,
    active_only: bool = True,
    project_scope: str = 'auto',
    include_retired: bool = False
) -> List[Dict[str, Any]]:
    """
    Get all memory entries with embeddings.

    Args:
        entry_type: Optional type filter
        active_only: Only get active entries (applies the shared scope +
                     expiry predicate — SIMP-D2-037)
        project_scope: see memory_db.scope_predicate()
        include_retired: also replaced, retired and expired entries
                     (scope_predicate's include_inactive, SIMP-D1-183)

    Returns:
        List of entries with their embeddings
    """
    conditions = ['embedding IS NOT NULL']
    params = []

    if active_only:
        pred_sql, pred_params = scope_predicate(project_scope, include_inactive=include_retired)
        conditions.append(pred_sql)
        params.extend(pred_params)

    if entry_type:
        conditions.append('type = ?')
        params.append(entry_type)

    where_clause = ' AND '.join(conditions)

    # The stores of the scopes the predicate sees, each once (SIMP-D1-180);
    # active_only=False reads every store, as it reads every row.
    rows = list(read_scopes(_scopes_read(project_scope) if active_only else None, f'''
        SELECT id, type, content, source, importance, embedding, created_at, tags, scope,
               is_active, expires_at, superseded_by, context
        FROM memory_entries
        WHERE {where_clause}
        ORDER BY importance DESC
    ''', params))
    if layout() == SPLIT:
        rows.sort(key=lambda r: -(r['importance'] or 0))   # across stores; stable within one

    entries = []
    for row in rows:
        entry = dict(row)
        # Convert embedding bytes to list
        if entry['embedding']:
            entry['embedding'] = bytes_to_embedding(entry['embedding'])
        entries.append(entry)
    return entries


def _scopes_read(project_scope: str):
    """The scope names whose stores a read under scope_predicate(project_scope)
    opens: visible_scopes ('*': every store, None)."""
    scopes = visible_scopes(project_scope)
    return None if scopes is None else list(scopes)


def semantic_search(
    query: str,
    entry_type: Optional[str] = None,
    limit: int = 10,
    threshold: float = 0.5,
    client=None,
    project_scope: str = 'auto',
    include_retired: bool = False
) -> Dict[str, Any]:
    """
    Search memories by semantic similarity.

    Args:
        query: Search query
        entry_type: Optional type filter
        limit: Maximum results to return
        threshold: Minimum similarity threshold (0-1)
        client: Optional OpenAI client
        project_scope: every scope is searched (SIMP-D1-180); 'auto' (the
               session's scope) or a scope name ranks by similarity x
               memory_db.scope_weight against it (a scope the query names
               at 1.0), '*' (--all-projects) by similarity alone. threshold reads the unweighted similarity.
        include_retired: also search replaced, retired and expired entries,
               ranked like any other; each result then carries
               memory_db.state_fields (SIMP-D1-183)

    Returns:
        dict with ranked results, each with its scope and its ranking score
    """
    # Generate query embedding
    embed_result = generate_embedding(query, client)
    if not embed_result.get('success'):
        return embed_result

    query_embedding = embed_result['embedding']

    # Get all entries with embeddings
    read_scope, weigh = scope_weigher(project_scope, query)
    entries = get_all_embeddings(entry_type=entry_type, project_scope=read_scope,
                                 include_retired=include_retired)

    if not entries:
        return {
            "success": True,
            "query": query,
            "results": [],
            "message": "No entries with embeddings found"
        }

    # Calculate similarities — skip entries embedded by a different-dimension
    # backend (e.g. old OpenAI 1536-dim vs local 384-dim); comparing them
    # would raise. Re-run embed_memory --reindex after switching backends.
    scored_entries = []
    for entry in entries:
        if entry.get('embedding'):
            if len(entry['embedding']) != len(query_embedding):
                continue
            similarity = cosine_similarity(query_embedding, entry['embedding'])
            if similarity >= threshold:
                scored_entries.append({
                    "id": entry['id'],
                    "type": entry['type'],
                    "content": entry['content'],
                    "source": entry['source'],
                    "importance": entry['importance'],
                    "similarity": round(similarity, 4),
                    "score": round(similarity * weigh(entry['scope']), 4),
                    "scope": entry['scope'],
                    "created_at": entry['created_at'],
                    "tags": json.loads(entry['tags']) if entry['tags'] else None,
                    **(state_fields(entry) if include_retired else {})
                })

    # Sort by the scope-weighted similarity (descending)
    scored_entries.sort(key=lambda x: x['score'], reverse=True)

    # Limit results
    results = scored_entries[:limit]

    return {
        "success": True,
        "query": query,
        "results": results,
        "total_searched": len(entries),
        "above_threshold": len(scored_entries),
        "returned": len(results),
        "threshold": threshold,
        "tokens_used": embed_result['usage']['total_tokens']
    }


def find_similar(
    entry_id,
    limit: int = 5,
    threshold: float = 0.6
) -> Dict[str, Any]:
    """
    Find entries similar to a specific entry.

    Args:
        entry_id: Source entry ID: a text id, or an id from before v7
            (memory_db.resolve_id); source_id in the result is the stored id
        limit: Maximum results
        threshold: Minimum similarity

    Returns:
        dict with similar entries
    """
    # Get source entry embedding, from the store that holds it
    given, entry_id = entry_id, resolve_id(entry_id)
    found = [] if entry_id is None else list(read_scopes(
        None, 'SELECT content, embedding FROM memory_entries WHERE id = ?', (entry_id,)))
    row = found[0] if found else None

    if not row:
        entry_id = given
        return {"success": False, "error": f"Entry {entry_id} not found"}

    if not row['embedding']:
        return {"success": False, "error": f"Entry {entry_id} has no embedding"}

    source_embedding = bytes_to_embedding(row['embedding'])
    source_content = row['content']

    # Get all other entries
    entries = get_all_embeddings()

    # Calculate similarities (excluding source)
    scored = []
    for entry in entries:
        if entry['id'] != entry_id and entry.get('embedding'):
            if len(entry['embedding']) != len(source_embedding):
                continue
            similarity = cosine_similarity(source_embedding, entry['embedding'])
            if similarity >= threshold:
                scored.append({
                    "id": entry['id'],
                    "type": entry['type'],
                    "content": entry['content'],
                    "similarity": round(similarity, 4)
                })

    scored.sort(key=lambda x: x['similarity'], reverse=True)

    return {
        "success": True,
        "source_id": entry_id,
        "source_content": source_content,
        "similar_entries": scored[:limit],
        "total_compared": len(entries) - 1
    }


def main():
    parser = argparse.ArgumentParser(description='Semantic Memory Search')
    parser.add_argument('--query', help='Search query')
    parser.add_argument('--type', help='Filter by memory type')
    parser.add_argument('--limit', type=int, default=10, help='Maximum results')
    parser.add_argument('--threshold', type=float, default=0.5,
                       help='Minimum similarity threshold (0-1)')
    parser.add_argument('--similar-to', help='Find entries similar to this ID (SIMP-M-D1-012, or an id from before v7)')
    parser.add_argument('--all-projects', action='store_true',
                       help='Rank every scope by similarity alone (default: every scope, the active '
                            "project's first, then 'you', then the others)")

    args = parser.parse_args()

    result = None

    if args.similar_to:
        result = find_similar(
            entry_id=args.similar_to,
            limit=args.limit,
            threshold=args.threshold
        )

    elif args.query:
        result = semantic_search(
            query=args.query,
            entry_type=args.type,
            limit=args.limit,
            threshold=args.threshold,
            project_scope='*' if args.all_projects else 'auto'
        )

    else:
        parser.print_help()
        sys.exit(0)

    if result:
        if result.get('success'):
            count = len(result.get('results', result.get('similar_entries', [])))
            print(f"OK Found {count} results")
        else:
            print(f"ERROR {result.get('error')}")
            sys.exit(1)

        print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
