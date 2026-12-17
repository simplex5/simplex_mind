/**
 * simplex.mjs — the brain's statusline, docked in the Hermes TUI.
 *
 * Ports the parts of scripts/statusline.sh (Claude Code's status line) that
 * Hermes's own status bar does not show: the PROJECT of the Hermes session the
 * TUI shows and how it was found (its own record, never the shared setting;
 * SIMP-D1-260), the brain repo BRANCH, and the TICKETS lines from that project's
 * tickets.db. Model, context and cost stay in the TUI's own status bar,
 * which already shows them. (The Anthropic 5h-block / 7d-week bars of
 * statusline.sh are Claude Code subscription figures, not Hermes spend —
 * dropped, user decision 2026-11-17.)
 *
 * CREDITS: the Nous dollar balance from agent.account_usage (the Portal data
 * /usage shows) plus the days-left estimate from actual Hermes spend in
 * state.db's session_model_usage (SIMP-D1-258, user decision 2026-11-17).
 *
 * Install: scripts/hermes_setup.py --apply links this file into
 * ~/.hermes/tui-widgets/ (SIMP-D1-305). `/simplex` toggles the dock; it also
 * opens itself when the file loads (a statusline is ambient). (SIMP-D1-258)
 */
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { basename, dirname, join } from 'node:path'

const HOME = homedir()

// ── Data collection (exported so it can be exercised outside the TUI) ──────

function expandHome(p) {
  return p && p.startsWith('~') ? join(HOME, p.slice(1)) : p
}

function defaultHermesHome() {
  const suffix = process.env.HERMES_DATA_DIR_SUFFIX || ''
  if (process.platform === 'win32') {
    const base = process.env.LOCALAPPDATA?.trim() || join(HOME, 'AppData', 'Local')
    return join(base, 'hermes' + suffix)
  }
  return join(HOME, '.hermes' + suffix)
}

function getHermesHome() {
  const raw = (process.env.HERMES_HOME || '').trim()
  return raw ? expandHome(raw) : defaultHermesHome()
}

function run(cmd, args, options = {}) {
  try {
    return execFileSync(cmd, args, { encoding: 'utf8', timeout: 4000, ...options }).trim()
  } catch {
    return ''
  }
}

let _pythonBin
function pythonBin() {
  if (_pythonBin !== undefined) return _pythonBin
  const candidates = process.platform === 'win32' ? ['python3', 'py', 'python'] : ['python3', 'python']
  for (const cmd of candidates) {
    try {
      execFileSync(cmd, ['-c', 'import sys'], { stdio: 'ignore', timeout: 2000 })
      _pythonBin = cmd
      return cmd
    } catch { /* try next candidate (e.g. WindowsApps python3 stub exits non-zero) */ }
  }
  _pythonBin = null
  return null
}

function runPython(args, options = {}) {
  const py = pythonBin()
  return py ? run(py, args, options) : ''
}

/** Parse projects.yaml into { name: { path, branch } } (2-space project keys). */
function readProjects(projectsYaml) {
  const projects = {}
  let text
  try {
    text = readFileSync(projectsYaml, 'utf8')
  } catch {
    return projects
  }
  let current = null
  for (const raw of text.split('\n')) {
    const line = raw.replace(/\r$/, '')
    let m = line.match(/^ {2}([A-Za-z0-9_.-]+):$/)
    if (m) { current = m[1]; projects[current] = { path: '', branch: '' }; continue }
    if (!current) continue
    m = line.match(/^ +path: *(.+)$/)
    if (m) { projects[current].path = expandHome(m[1].trim()); continue }
    m = line.match(/^ +branch: *(.+)$/)
    if (m) { projects[current].branch = m[1].trim(); continue }
  }
  return projects
}

// The Hermes session's own project (SIMP-D1-260), read only, never the shared
// active_project setting or the branch: the TUI writes the session it shows to
// HERMES_TUI_ACTIVE_SESSION_FILE when a session is created, activated or
// resumed, but not when Hermes gives that session a new id mid-conversation
// (a compaction, a reset), so state.db is walked to the newest non-subagent
// child of a session that ended in compression or session_reset. Then
// database/hooks.db: the session's hermes_project row (a `follow` row read
// through its parent, at most 5 links), else its SessionStart stamp, else none,
// as hook_state.read_hermes_answer answers.
const SESSION_PY = [
  'import json, re, sqlite3, sys',
  'from pathlib import Path',
  'hooks, state, sid = sys.argv[1], sys.argv[2], sys.argv[3]',
  'out = {"session": sid, "project": "", "how": "no-session" if not sid else "none"}',
  'def ro(p):',
  '    return sqlite3.connect(Path(p).resolve().as_uri() + "?mode=ro", uri=True, timeout=2)',
  'try:',
  '    if sid and Path(state).is_file():',
  '        con = ro(state)',
  '        for _ in range(8):',
  '            row = con.execute("SELECT end_reason FROM sessions WHERE id = ?", (sid,)).fetchone()',
  '            if not row or row[0] not in ("compression", "session_reset"):',
  '                break',
  '            kid = con.execute("SELECT id FROM sessions WHERE parent_session_id = ? AND COALESCE(source, \'\') != \'subagent\' ORDER BY started_at DESC LIMIT 1", (sid,)).fetchone()',
  '            if not kid:',
  '                break',
  '            sid = kid[0]',
  '        con.close()',
  '        out["session"] = sid',
  '    if sid and Path(hooks).is_file():',
  '        con = ro(hooks)',
  '        def text(key, hook):',
  '            r = con.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?", (key, hook)).fetchone()',
  '            return r[0] if r else None',
  '        key, seen, hops = re.sub(r"[^A-Za-z0-9_-]", "_", sid)[:64], set(), 0',
  '        out["how"] = "unreadable"',
  '        while hops <= 5 and key not in seen:',
  '            seen.add(key)',
  '            t = text(key, "hermes_project")',
  '            if t is None:',
  '                s = text(key, "session")',
  '                try:',
  '                    d = json.loads(s) if s is not None else None',
  '                except ValueError:',
  '                    d = None',
  '                if isinstance(d, dict):',
  '                    p = d.get("project")',
  '                    out.update(project=p if isinstance(p, str) else "", how="stamp")',
  '                else:',
  '                    out["how"] = "none"',
  '                break',
  '            try:',
  '                d = json.loads(t)',
  '            except ValueError:',
  '                break',
  '            if not isinstance(d, dict) or ("project" in d) == ("follow" in d):',
  '                break',
  '            if "project" in d:',
  '                if isinstance(d["project"], str):',
  '                    out.update(project=d["project"], how="follow" if hops else "record")',
  '                break',
  '            if not isinstance(d["follow"], str) or not d["follow"]:',
  '                break',
  '            key, hops = re.sub(r"[^A-Za-z0-9_-]", "_", d["follow"])[:64], hops + 1',
  '        con.close()',
  'except Exception:',
  '    out["how"] = "unreadable"',
  'print(json.dumps(out))',
].join('\n')

/** The session id the TUI shows ('' when HERMES_TUI_ACTIVE_SESSION_FILE is unset or unreadable). */
function activeTuiSession() {
  const file = process.env.HERMES_TUI_ACTIVE_SESSION_FILE
  if (!file) return ''
  try {
    const data = JSON.parse(readFileSync(file, 'utf8'))
    return data && typeof data.session_id === 'string' ? data.session_id : ''
  } catch {
    return ''
  }
}

/** The TUI session's project: { name, how, session, path, gitBranch, known }.
 *  how: record | follow | stamp | none | unreadable | no-session | unregistered. */
function resolveProject(brainDir) {
  const projects = readProjects(join(brainDir, 'projects.yaml'))
  const gitBranch = run('git', ['-C', brainDir, 'rev-parse', '--abbrev-ref', 'HEAD'])
  const hermesHome = getHermesHome()
  let answer = { session: '', project: '', how: 'unreadable' }
  const out = runPython(['-c', SESSION_PY, join(brainDir, 'database', 'hooks.db'),
    join(hermesHome, 'state.db'), activeTuiSession()])
  try {
    const parsed = JSON.parse(out)
    if (parsed && typeof parsed === 'object') answer = parsed
  } catch { /* python3 missing or it printed nothing: unreadable */ }
  let name = answer.project || ''
  let how = answer.how || 'unreadable'
  if (name && !projects[name]) { how = 'unregistered' }
  const projectPath = name && projects[name] ? projects[name].path : ''
  if (!projectPath && how !== 'unregistered') name = ''
  return { name, how, session: answer.session || '', path: projectPath, gitBranch,
    known: Object.keys(projects).length > 0 }
}

const HOW_TEXT = {
  record: 'this session', follow: "its parent's, delegated", stamp: 'session start',
  unregistered: 'not registered: no project'
}

/** The PROJECT row's text: the session's project and how it was found. */
function projectText(brain) {
  if (!brain.known) return 'no projects.yaml'
  if (brain.how === 'no-session') return 'no TUI session known (HERMES_TUI_ACTIVE_SESSION_FILE unset)'
  if (brain.how === 'unreadable') return 'unreadable - run simplex doctor'
  if (!brain.name) return 'none (brain)'
  return `${brain.name} (${HOW_TEXT[brain.how] || brain.how})`
}

const TICKET_SQL = "SELECT 'active', priority, COUNT(*) FROM tickets WHERE status NOT IN ('done','wont_fix','merged') AND ticket_type != 'consideration' GROUP BY priority UNION ALL SELECT 'consider', 'open', COUNT(*) FROM tickets WHERE ticket_type = 'consideration' AND status NOT IN ('done','wont_fix','merged') UNION ALL SELECT 'done', ticket_type, COUNT(*) FROM tickets WHERE status='done' GROUP BY ticket_type UNION ALL SELECT 'awaiting', ticket_type, COUNT(*) FROM tickets WHERE status='pending_user_verification' GROUP BY ticket_type;"

/** The ticket counts, the same query scripts/statusline.sh runs. */
function readTickets(dbPath) {
  if (!dbPath || !existsSync(dbPath)) return null
  let out = run('sqlite3', [dbPath, TICKET_SQL])
  if (!out) {
    out = runPython(['-c',
      'import sqlite3,sys\n' +
      'from pathlib import Path\n' +
      'try:\n' +
      ' c=sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+"?mode=ro",uri=True,timeout=2)\n' +
      ' [print(f"{r[0]}|{r[1]}|{r[2]}") for r in c.execute(sys.argv[2])]\n' +
      'except: pass', dbPath, TICKET_SQL])
  }
  const counts = {
    active: { critical: 0, high: 0, medium: 0, low: 0 },
    considerations: 0,
    done: 0, awaiting: 0,
    doneByType: {}, awaitingByType: {}
  }
  for (const line of out.split('\n')) {
    const [tag, col2, col3] = line.replace(/\r/g, '').split('|')
    const n = parseInt(col3, 10)
    if (!tag || Number.isNaN(n)) continue
    if (tag === 'active') { if (col2 in counts.active) counts.active[col2] = n }
    else if (tag === 'consider') counts.considerations = n
    else if (tag === 'done') { counts.done += n; counts.doneByType[col2] = n }
    else if (tag === 'awaiting') { counts.awaiting += n; counts.awaitingByType[col2] = n }
  }
  return counts
}

function dirtyCount(brainDir) {
  if (!run('git', ['-C', brainDir, 'rev-parse', '--abbrev-ref', 'HEAD'])) return 0
  const out = run('git', ['-C', brainDir, 'status', '--porcelain'])
  return out ? out.split('\n').filter(Boolean).length : 0
}

/** Find the brain checkout. The TUI process is NOT launched from the brain
 *  repo (user report 2026-11-17: project and tickets read empty), so cwd is
 *  not enough. Order: cwd (or an ancestor) that holds projects.yaml, else the
 *  brain dir named in the hermes_bridge hook commands in ~/.hermes/config.yaml
 *  (written by scripts/hermes_setup.py --apply). */
function findBrainDir() {
  let dir = process.cwd()
  for (;;) {
    if (existsSync(join(dir, 'projects.yaml'))) return dir
    const parent = join(dir, '..')
    if (parent === dir) break
    dir = parent
  }
  try {
    const text = readFileSync(join(getHermesHome(), 'config.yaml'), 'utf8')
    const re = /["']([^"'\r\n]+?)[/\\]src[/\\]utils[/\\]agent_skills[/\\]hermes_bridge[/\\]|([^\s"']+)[/\\]src[/\\]utils[/\\]agent_skills[/\\]hermes_bridge[/\\]/g
    for (const m of text.matchAll(re)) {
      const candidate = expandHome(m[1] || m[2])
      if (candidate && existsSync(join(candidate, 'projects.yaml'))) return candidate
    }
  } catch { /* no config or no bridge hooks */ }
  return process.cwd()
}

/** Runs a few fast file reads plus sqlite3/git. */
export function collectBrain(brainDir = findBrainDir()) {
  const project = resolveProject(brainDir)
  const ticketDir = project.path || brainDir   // the session's project, else the brain
  const tickets = readTickets(join(ticketDir, 'database', 'tickets.db'))
  const dirty = dirtyCount(brainDir)
  return { ...project, tickets, dirty, ticketScope: project.path ? project.name : '(brain)' }
}

// ── Nous credits: balance + burn-rate estimate (SIMP-D1-258) ────────────────

const CREDITS_PY = [
  'import json, os, sqlite3, time',
  'out = {}',
  'try:',
  '    from hermes_cli.nous_account import get_nous_portal_account_info',
  '    # The cached JWT claims carry no credit figures; only a fresh Portal',
  '    # fetch does, so ask for fresh and fall back to the cache offline.',
  '    info = get_nous_portal_account_info(force_fresh=True)',
  '    psa = getattr(info, "paid_service_access_info", None)',
  '    if psa is None or getattr(psa, "total_usable_credits", None) is None:',
  '        info = get_nous_portal_account_info(force_fresh=False)',
  '        psa = getattr(info, "paid_service_access_info", None)',
  '    sub = getattr(info, "subscription", None)',
  '    if psa is not None:',
  '        out["total"] = getattr(psa, "total_usable_credits", None)',
  '        out["sub_credits"] = getattr(sub, "credits_remaining", None) if sub else None',
  '        out["renews"] = getattr(sub, "current_period_end", None) if sub else None',
  'except Exception:',
  '    pass',
  'try:',
  '    home = os.environ.get("HERMES_HOME") or (os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/AppData/Local"), "hermes" + os.environ.get("HERMES_DATA_DIR_SUFFIX", "")) if os.name == "nt" else os.path.expanduser("~/.hermes" + os.environ.get("HERMES_DATA_DIR_SUFFIX", "")))',
  '    db = sqlite3.connect(os.path.join(home, "state.db"))',
  '    row = db.execute("select sum(estimated_cost_usd), count(distinct date(last_seen, \'unixepoch\')) from session_model_usage where last_seen > ? and estimated_cost_usd > 0", (time.time() - 7*86400,)).fetchone()',
  '    if row and row[0] and row[1]:',
  '        out["per_day"] = row[0] / row[1]',
  '        out["days"] = row[1]',
  'except Exception:',
  '    pass',
  'print(json.dumps(out))',
].join('\n')

/** The Hermes install's venv python (agent.account_usage lives in the Hermes
 *  source tree, not the brain's), run from the source dir so the imports
 *  resolve. Missing on non-git installs — the row then stays hidden. */
function hermesPython() {
  const hermesHome = getHermesHome()
  const bases = [hermesHome]
  // Named profiles live under <hermes-base>/profiles/<name>, while hermes-agent sits at <hermes-base>/hermes-agent
  if (basename(dirname(hermesHome)) === 'profiles') {
    const base = dirname(dirname(hermesHome))
    if (base !== hermesHome) bases.push(base)
  }
  const relPy = process.platform === 'win32' ? join('venv', 'Scripts', 'python.exe') : join('venv', 'bin', 'python')
  for (const base of bases) {
    const agentDir = join(base, 'hermes-agent')
    const py = join(agentDir, relPy)
    if (existsSync(py)) return { py, cwd: agentDir }
  }
  return null
}

/** { total, sub_credits, renews, per_day, days } or null when Hermes's
 *  account layer is not reachable. Slow on a cold fetch (Portal API) — the
 *  widget refreshes it on its own long interval, not the brain's 10 s one. */
export function collectCredits() {
  const hp = hermesPython()
  if (!hp) return null
  const out = run(hp.py, ['-c', CREDITS_PY], { cwd: hp.cwd, timeout: 20000 })
  if (!out) return null
  try {
    const data = JSON.parse(out)
    return data && typeof data === 'object' ? data : null
  } catch {
    return null
  }
}

// ── Formatting ─────────────────────────────────────────────────────────────

const TYPE_LABELS = ['feature', 'bug', 'improvement', 'task', 'documentation', 'consideration', 'other']
const TYPE_SHORT = { feature: 'feat', bug: 'bug', improvement: 'impr', task: 'task', documentation: 'docs', consideration: 'cons', other: 'other' }

function typeBreakdown(byType) {
  const shown = []
  for (const type of TYPE_LABELS) {
    const n = byType[type] || 0
    if ((type === 'consideration' || type === 'other') && !n) continue
    shown.push(`${TYPE_SHORT[type]} ${n}`)
  }
  return shown.join(' · ')
}

function clamp(text, width) {
  return text.length > width ? text.slice(0, Math.max(0, width - 1)) + '…' : text
}

// ── The widget ─────────────────────────────────────────────────────────────

export default function register(sdk) {
  const { Box, Dialog, React, Text, defineWidgetApp, h } = sdk

  function Row({ label, labelColor, children, t }) {
    const C = t?.color || {}
    // createElement gives a bare element (not an array) for a single child;
    // null placeholders from conditional children are dropped here too.
    const kids = (Array.isArray(children) ? children : [children]).filter(k => k != null)
    return h(Box, { flexDirection: 'row', columnGap: 1 },
      h(Text, { bold: true, color: labelColor || C.label || C.primary }, label),
      ...kids)
  }

  function Panel({ t }) {
    const C = t?.color || {}
    const [brain, setBrain] = React.useState(() => collectBrain())
    const [credits, setCredits] = React.useState(() => collectCredits())

    React.useEffect(() => {
      const brainTimer = setInterval(() => {
        try { setBrain(collectBrain()) } catch { /* keep the last frame */ }
      }, 10000)
      // The balance fetch touches the Portal: separate slow interval.
      const creditsTimer = setInterval(() => {
        try { setCredits(collectCredits()) } catch { /* keep the last frame */ }
      }, 300000)
      return () => { clearInterval(brainTimer); clearInterval(creditsTimer) }
    }, [])

    const width = (process.stdout.columns || 100) - 8
    const rows = []

    // Row 1: PROJECT + BRANCH
    const branchText = brain.gitBranch
      ? `${brain.gitBranch}${brain.dirty ? ` (?${brain.dirty})` : ''}`
      : 'no git'
    rows.push(h(Row, { key: 'proj', label: 'PROJECT', t },
      h(Text, { color: brain.path ? C.ok : C.muted }, projectText(brain)),
      h(Text, { color: C.muted }, '  BRANCH'),
      h(Text, { color: brain.dirty ? C.primary : C.text }, branchText)))

    // Row 1b: CREDITS — the Nous dollar balance and the days-left estimate
    // from actual spend. Hidden when the account layer or the spend log is
    // not reachable.
    if (credits && credits.total != null) {
      const renews = credits.renews ? credits.renews.slice(5, 10) : null
      const kids = [
        h(Text, { color: C.text }, `$${Number(credits.total).toFixed(2)}`),
      ]
      if (credits.per_day) {
        const daysLeft = credits.total / credits.per_day
        kids.push(h(Text, { color: C.muted }, ` · $${Number(credits.per_day).toFixed(2)}/d (${credits.days}d sample)`),
          h(Text, { color: C.text }, ` → ~${Math.max(1, Math.round(daysLeft))} d left`))
      }
      if (renews) kids.push(h(Text, { color: C.muted }, ` · renews ${renews}`))
      rows.push(h(Row, { key: 'credits', label: 'CREDITS', labelColor: C.ok, t }, ...kids))
    }

    // Rows 2-4: TICKETS / DONE / AWAITING
    const tk = brain.tickets
    if (tk) {
      const a = tk.active
      const total = a.critical + a.high + a.medium + a.low
      rows.push(h(Row, { key: 'tk', label: 'TICKETS', t },
        h(Text, { color: C.muted }, `${brain.ticketScope}`),
        h(Text, { color: C.text }, `${total} active`),
        h(Text, { color: C.error }, `C:${a.critical}`),
        h(Text, { color: C.primary }, `H:${a.high}`),
        h(Text, { color: C.muted }, `M:${a.medium} L:${a.low}`),
        tk.considerations ? h(Text, { color: C.label }, `· ${tk.considerations} consideration${tk.considerations === 1 ? '' : 's'}`) : null))
      if (tk.done > 0) {
        rows.push(h(Row, { key: 'done', label: '✓ DONE', labelColor: C.ok, t },
          h(Text, { color: C.text }, String(tk.done).padStart(3)),
          h(Text, { color: C.muted }, clamp(typeBreakdown(tk.doneByType), width - 12))))
      }
      if (tk.awaiting > 0) {
        rows.push(h(Row, { key: 'await', label: '⏳ AWAITING YOU', labelColor: C.primary, t },
          h(Text, { color: C.text }, String(tk.awaiting).padStart(3)),
          h(Text, { color: C.muted }, clamp(typeBreakdown(tk.awaitingByType), width - 18))))
      }
    } else {
      rows.push(h(Row, { key: 'tk', label: 'TICKETS', t },
        h(Text, { color: C.muted }, `${brain.ticketScope}: no tickets.db`)))
    }

    return h(Box, { flexDirection: 'column' }, ...rows)
  }

  const app = defineWidgetApp({
    id: 'simplex',
    help: 'simplex brain statusline: project, branch, tickets, credits',
    mode: 'ambient',
    zone: 'dock-bottom',

    init() {
      return {}
    },

    reduce(state, { key, ch }) {
      return key.escape || ch === 'q' ? null : state
    },

    render({ t }) {
      const width = Math.max(40, Math.min(110, (process.stdout.columns || 100) - 4))
      return h(Dialog, { width }, h(Panel, { t }))
    }
  })

  // A statusline is always on: dock it the moment the file loads.
  sdk.openWidget(app, app.init(''))
}
