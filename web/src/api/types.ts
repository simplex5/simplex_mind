// Response types of the read API (server/routes/, DASH-D1-003). Statuses and memory types are
// the brain's own (CLAUDE.md.ref, Rules of the data 6). Ticket and memory rows carry every
// column the brain stores; the fields named here are the ones the screens rely on.

/** GET /api/projects: one registered project. The brain (simplex_mind) is listed first. */
export interface Project {
  name: string;
  path: string;
  prefix: string;
  branch: string | null;
  /** Its branch is the one the simplex_mind checkout is on. */
  active: boolean;
  /** False when projects.yaml says `checklists: false`. */
  checklists_enabled: boolean;
  path_exists: boolean;
  /** UTC ISO 8601: the folder's first git commit; null when the folder is gone. */
  created_at: string | null;
  /** UTC ISO 8601: the later of the newest commit and the newest ticket update; null when the folder is gone. */
  modified_at: string | null;
  /** True when the folder has no git history and both dates are its mtime (modified_at still counts ticket updates). */
  dates_estimated: boolean;
  /** Present when the project's ticket read failed: modified_at then comes from git (or the mtime) alone. */
  dates_error?: string;
}

export type TicketStatus = "open" | "in_progress" | "blocked" | "pending_user_verification" | "done" | "wont_fix" | "merged";
export type TicketType = "bug" | "feature" | "task" | "improvement" | "documentation" | "consideration";
export type TicketPriority = "critical" | "high" | "medium" | "low";
export type FindingState = "open" | "fixed" | "accepted_limit" | "wont_fix" | "moved";

/** The stored columns of a ticket (tickets.db). */
export interface TicketColumns {
  id: string;
  ticket_type: TicketType;
  status: TicketStatus;
  priority: TicketPriority;
  title: string;
  description: string | null;
  project: string | null;
  how_discovered: string | null;
  created_at: string;
  updated_at: string | null;
  resolved_at: string | null;
  notes: string | null;
  origin: string | null;
  split_from: string | null;
  user_facing: number | null;
  checklist: string | null;
  subject: string | null;
  epic: string | null;
  merged_into: string | null;
  /** The size track of delegated work (brain SIMP-D1-200, ticket migration v6); null when not set, absent on a brain older than v6. */
  size?: "S" | "M" | "L" | null;
  /** The project whose testing tree holds `checklist`, found the way the brain accepted the path
   * (ruling R-D15); null when there is no checklist or no testing tree holds it. Added by the server. */
  checklist_project: string | null;
  /** The checklist file relative to `checklist_project`'s folder; null with it. */
  checklist_path_rel: string | null;
  [column: string]: unknown;
}

/**
 * The Board's card meta (DASH-D1-035), added to each row by GET /api/tickets?meta=1; absent without it.
 * tokens are null when the conversation history predates the token measure (the list's spend_error).
 */
export interface TicketMeta {
  /** Captures under data/captures/ linked to the ticket. */
  captures?: number;
  /** The fix rounds the user saw (routes/issues.py fix_rounds). */
  attempts?: number;
  tokens?: number | null;
  main_tokens?: number | null;
  subagent_tokens?: number | null;
  /** attempts or main tokens at the project's circle limit. */
  circling?: boolean;
}

/** A ticket row as ticket_db.list_tickets returns it. */
export interface Ticket extends TicketColumns, TicketMeta {
  findings_total: number;
  findings_open: number;
}

export interface Finding {
  seq: number;
  state: FindingState;
  text: string;
  found_by: string | null;
  moved_to: string | null;
  merged_ticket: string | null;
  merged_status: string | null;
  moved_from: string | null;
  created_at: string;
  resolved_at: string | null;
  resolution_note: string | null;
}

/** GET /api/tickets/:id: the ticket with its notes and findings (ticket_db.get_ticket). */
export interface TicketDetail extends TicketColumns {
  findings: Finding[];
  merged_finding?: { ticket_id: string; seq: number } | null;
  carries_user_reports?: string[];
  epic_of?: Partial<Record<TicketStatus, number>>;
}

export interface FindingsSummary {
  open: number;
  tickets: number;
  top: { id: string; status: TicketStatus; open: number }[];
  closed_looking: { id: string; status: TicketStatus; open: number }[];
}

/** GET /api/tickets?project=&status=&type=&q=&limit= */
export interface TicketList {
  tickets: Ticket[];
  /** Uncapped count; `tickets` stops at the limit (2000 at most). */
  total: number;
  findings_summary: FindingsSummary;
  /** With meta=1: null, or the brain's text when the conversation history cannot give tokens. */
  spend_error?: string | null;
}

/** GET /api/checklists?project= : one checklist file. */
export interface ChecklistSummary {
  project: string;
  name: string;
  /** The day folder, or null when the file is not where the file route can open it. */
  date: string | null;
  /** Relative to the project's folder. */
  path_rel: string;
  /** Not yet under a completed/ folder. */
  pending: boolean;
  /** Every ticket id the file cites. */
  ticket_ids: string[];
  /** The tickets it is a round of (DASH-D1-031, server/routes/checklists.py round_ids): the ids its `# Title` line or its "closes only on your marks" sentence names, then every ticket that records the file as its checklist. */
  round_ticket_ids: string[];
  verified_against: string | null;
  /** Commits under its Covers paths since verification; null when unknown or not audited (completed). */
  commits_since: number | null;
  /** A cited ticket is done or wont_fix; null when not audited (completed). */
  cites_closed: boolean | null;
  reviewed_exists: boolean;
  /** False for a project with `checklists: false` (DASH-D1-073): its pending rows are not counted as pending (countsAsPending). */
  checklists_enabled: boolean;
  /** The machines whose tickets the checklist names as its own (`SIMP-D1-…` is D1), [] when it names none (DASH-D2-001). */
  machines?: string[];
  /** False for a checklist of another machine's tickets: hidden unless asked, never counted as pending here (isThisMachine). */
  this_machine?: boolean;
}

/** GET /api/checklists/:project/:date/:name */
export interface ChecklistFile {
  project: string;
  path_rel: string;
  /** False for a checklist under a completed/ folder: the runner opens it read only. */
  pending: boolean;
  /** Hex SHA-256 of the file's bytes; Send back returns it (409 when the file changed since). */
  sha256: string;
  /** The file exactly as stored ("\r\n" endings and a missing final newline kept). */
  text: string;
  /** The `_reviewed.md` twin, or null when there is none. */
  reviewed_text: string | null;
  /**
   * The checklist's own tickets, those a failed step's finding may go to (DASH-D1-009 F29, ruling
   * R-D51): the ids its `# Title` names, then the tickets that record it as their checklist, less done,
   * won't-fix and merged ones (R-D52: the brain refuses a finding on them).
   */
  finding_tickets?: string[];
}

/** POST /api/checklists/:project/:date/:name/finding: the finding Add finding added (DASH-D1-009 F29). */
export interface FindingAdded {
  ticket: string;
  /** The finding's number on the ticket: F<seq>. */
  seq: number;
  /** The brain's warning for a parked ticket (it cannot close until the finding is resolved), else null. */
  warning: string | null;
  /** The capture linked to the ticket, or null. */
  capture: string | null;
}

/** A step's mark as the runner saves it (data/marks/): pass, fail or unmarked, with the evidence. */
export interface StepMark {
  state: "pass" | "fail" | null;
  seen: string;
  /** Fingerprint of the step's own text the mark was made on (ruling R-D10). */
  fp?: string;
  /**
   * The ticket of this failed step: the one Add finding added its finding to (with `finding`), or the
   * issue logged from it before DASH-D1-009 F29 (without). Never written into the twin.
   */
  issue?: string;
  /** The number of the finding Add finding added to `issue` (F<n>; DASH-D1-009 F29). Never written into the twin. */
  finding?: number;
  /**
   * When this step's change was made (ms since the epoch, the writer's clock; DASH-D1-010). GET
   * gives the file's saved_at for a mark from before per-step times.
   */
  saved_at?: number;
}

/**
 * GET /api/checklists/:project/:date/:name/marks; PUT takes the same shape, with `merge: true` for
 * only the steps the writer changed (laid over the stored marks step by step, the newer of each
 * kept), and answers the marks file as stored.
 */
export interface ChecklistMarks {
  /** By step id; null when no marks file exists yet. */
  marks: Record<string, StepMark> | null;
  /** The checklist's SHA-256 when the marks were saved; null when unknown. */
  sha256: string | null;
  /** When the saved change was made (ms since the epoch, the browser's clock); null when unknown. */
  saved_at: number | null;
}

/** POST /api/checklists/:project/:date/:name/reviewed: the twin written. */
export interface ReviewedWritten {
  path_abs: string;
  path_rel: string;
  /** `reviewed: <path_abs>`, the line to paste to Claude. */
  line_for_claude: string;
}

export type MemoryType = "fact" | "preference" | "event" | "insight" | "task" | "relationship" | "decision";

/** GET /api/memory: one entry of the list. */
export interface MemoryEntry {
  /** The brain's text id, `<PREFIX>-M-<MACHINE>-NNN` (`ALPH-M-D1-012`), shown as it is, without `#` (SIMP-D1-180). */
  id: string;
  type: MemoryType;
  importance: number;
  /** "you" (the user's own rules, seen from every scope) or a project name, simplex_mind among them. */
  scope: string;
  /** Who wrote it: user, inferred, session, external, system (the brain's sources); "user" is the user's own. */
  source?: string | null;
  content: string;
  tags: unknown[];
  created_at: string;
  /** The last write to the row (a retire or restore included); null when the brain stored none. */
  updated_at: string | null;
  superseded_by: string | null;
  ticket_ids: string[];
  /**
   * An archived entry (inactive, no successor) only: the date and reason of the last
   * `retired <date>: <reason>` note, null without one (DASH-D1-012).
   */
  retired_at?: string | null;
  retired_reason?: string | null;
  /**
   * Whether Needs review lists it (DASH-D1-034): active, not written by the user, not yet marked
   * Correct; null when the dashboard's reviewed list cannot be read.
   */
  needs_review?: boolean | null;
}

/** An entry of /api/memory/:id: every stored column but the embedding. */
export interface MemoryEntryFull extends MemoryEntry {
  source: string | null;
  confidence: number | null;
  updated_at: string | null;
  is_active: number;
  expires_at: string | null;
  has_embedding?: boolean;
  /** /api/memory/:id: the session the brain recorded for it (a distiller entry's), else null. */
  session_id?: string | null;
  /** /api/memory/:id and every write's entry: what recall does with it (an archived entry: once restored). */
  recall?: RecallState | null;
  recall_limits?: RecallLimits | null;
  [column: string]: unknown;
}

/**
 * What memory_recall does with an entry by itself, judged on the server with recall's own constants
 * (ruling memory #409): below its importance floor never, an event older than its age limit never,
 * otherwise only when a prompt matches it.
 */
export type RecallState = "eligible" | "below_importance" | "old_event";

/** memory_recall.MIN_IMPORTANCE and EVENT_MAX_AGE_DAYS, as the server read them from the brain. */
export interface RecallLimits {
  min_importance: number;
  event_max_age_days: number;
}

/** GET /api/memory?[archived=1&]q=&scope=&type=&sort=&dir=&limit=&offset= (sorted whole on the server, then paged) */
export interface MemoryList {
  entries: MemoryEntry[];
  total: number;
}

/** GET /api/memory/:id */
export interface MemoryDetail {
  entry: MemoryEntryFull;
  /** Entries it superseded, oldest first. */
  predecessors: MemoryEntryFull[];
  /** Entries that superseded it, nearest first. */
  successors: MemoryEntryFull[];
  /** The active memory-tree nodes it hangs under. */
  tree_paths: string[];
}

/** POST /api/memory/:id/retire and /restore, body {reason?}; POST /api/memory (New memory), 201 */
export interface MemoryWritten {
  entry: MemoryEntryFull;
}

/** POST /api/memory/:id/correct (Fix it): the new entry, which supersedes the old one. */
export interface MemoryCorrected {
  entry: MemoryEntryFull;
  superseded: string;
}

/** GET /api/memory/review: one item of Needs review (DASH-D1-034), a memory or a distiller candidate. */
export interface ReviewItem {
  kind: "memory" | "candidate";
  /** A memory's text id, or the candidate's own id (8 hex characters). */
  id: string;
  type: MemoryType;
  importance: number;
  scope: string;
  content: string;
  /** A memory's created_at or a candidate's queued_at, `YYYY-MM-DDTHH:MM:SSZ`; null when unreadable. */
  written_at: string | null;
  /** The session it was written in, when the brain records it. */
  session_id: string | null;
  /** A memory's source; "distiller" for a candidate. */
  source: string | null;
  tags: unknown[];
  ticket_ids: string[];
  /** A candidate's: the branch its session ran on, and the near-duplicate the distiller found. */
  branch?: string | null;
  dup_hint?: string | null;
  /** What recall does with it (a candidate: with the entry its approval would write). */
  recall?: RecallState | null;
  recall_limits?: RecallLimits | null;
}

/** GET /api/memory/review */
export interface MemoryReview {
  items: ReviewItem[];
  memories: number;
  candidates: number;
  /** Why the distiller's queue could not be read; the memories are listed either way. */
  candidates_error: string | null;
  /** memory_recall's floor and event age, as the server read them (the New memory dialog's hint reads it). */
  recall_limits?: RecallLimits | null;
}

/** POST /api/memory/candidates/:id/approve */
export interface CandidateApproved {
  id: string;
  /** The text id of the entry the approval wrote. */
  memory_id: string | null;
}

export interface ProjectCounts {
  name: string;
  open: number;
  awaiting_you: number;
  pending_checklists: number;
}

/** GET /api/overview */
export interface Overview {
  open: number;
  awaiting_you: number;
  pending_checklists: number;
  memories_active: number;
  per_project: ProjectCounts[];
  /** The digest's `RESUME:` line, or null. */
  resume_line: string | null;
  /** Pending distiller memory candidates; null when the queue cannot be read. */
  distill_pending: number | null;
  /** Pending retire-sweep candidates; null when the queue cannot be read. */
  sweep_pending: number | null;
}

/** Every failure: `{"error": "..."}` (400 bad filter, 403 path refused, 404 unknown id or project). */
export interface ApiErrorBody {
  error: string;
}

/** GET /api/captures: one screenshot in this machine's inbox (server/captures.py, DASH-D1-008). */
export interface Capture {
  id: string;
  /** The original file name (a watched file's, or the pasted or dropped file's). */
  name: string;
  /** The stored copy's absolute path, under the dashboard's data/captures/. */
  path: string;
  w: number;
  h: number;
  /** UTC, ISO 8601 (`...Z`): a watched file's modification time, or when an upload arrived. */
  time: string;
  /** The issue it is attached to, or null while it is in the inbox. */
  issue: string | null;
  /**
   * Set when it was attached through the checklist runner's Add finding: the number of the finding on
   * `issue` it is the screenshot of (DASH-D1-009 F29, ruling R-D52). Absent on every other capture.
   */
  finding?: number;
  /** The original's absolute path for a watched import; null for a paste, a drop and a duplicate. */
  source: string | null;
  /**
   * How it came in (DASH-D1-022). A capture stored before this was recorded reads as `watched` when
   * it has a source path or was stored before sources were, else `pasted` (the server decides).
   * Optional only for a fixture or answer without it: the page then reads it from `source`.
   */
  via?: CaptureVia;
  /** Whether the browser extension posted a console and network context for it (list rows only, DASH-D1-011). */
  has_context?: boolean;
}

/** A console line of a capture's context; its kind as the page logged it. */
export type ConsoleKind = "error" | "warn" | "log" | "info";

export interface ConsoleLine {
  /** When it was logged: an ISO 8601 time from the extension (shown as it is when it does not parse). */
  time: string;
  kind: ConsoleKind;
  /** At most 2,000 characters (ruling R-D37). */
  text: string;
}

export interface NetworkRequest {
  method: string;
  /** Without query string or fragment (ruling R-D37). */
  url: string;
  /** The HTTP status; 0 for a request that failed without one. */
  status: number;
  ms: number;
}

/**
 * GET, POST /api/captures/:id/context (server/captures.py clean_context, DASH-D1-011): the console and
 * network the browser extension captured with the screenshot. At most the newest 200 console lines.
 */
export interface CaptureContext {
  capture: string;
  /** UTC, ISO 8601: when the server stored it. */
  received: string;
  page: { origin: string; url: string } | null;
  window_s: number | null;
  console: ConsoleLine[];
  network: NetworkRequest[];
}

/** A capture's way in: the watched folder, a paste, a drop, or Duplicate. */
export type CaptureVia = "watched" | "pasted" | "dropped" | "duplicate";

/** DELETE /api/captures/:id (and its ?dry_run=1): what goes to the system trash and what is unlinked. */
export interface CaptureDeletion {
  /** Moved (dry run: to be moved) to the system trash: the original when it belongs, else the stored copy. */
  trash: string[];
  /** Unlinked: the stored copy, when its original went to the trash with the same bytes. */
  remove: string[];
  original: string | null;
  /** Why an original was found and kept, or null. */
  original_kept: string | null;
  issue: string | null;
  /** The capture's captured-context file, unlinked with it (never to the trash), or null when it has none (DASH-D1-011). */
  context: string | null;
}

/** A project's circle limit (server/settings.py): an issue is circling at `attempts` fix rounds or `tokens_k` thousand main-session tokens. */
export interface CircleLimit {
  attempts: number;
  tokens_k: number;
}

/** GET, PUT /api/settings: the folder the screenshot watcher polls, and each project's circle limit. */
export interface Settings {
  watch_folder: string;
  /** The same with the home folder written `~`. */
  watch_folder_display: string;
  watch_folder_exists: boolean;
  /** Every registered project's limit, the default {attempts: 3, tokens_k: 80} when the user set none. */
  circle_limit: Record<string, CircleLimit>;
  /** Why data/settings.json cannot be read (then every value here is the default and a save is refused), or null. */
  settings_error: string | null;
}

/** An issue's severity (the hand-off's); the server maps it to the ticket's priority both ways. */
export type IssueSeverity = "blocker" | "major" | "minor" | "polish";

/** A numbered pin on an issue's screenshot: x and y are percentages of the image, one decimal at most. */
export interface IssuePin {
  x: number;
  y: number;
  note: string;
}

/**
 * GET /api/issues, /api/issues/:id (server/routes/issues.py, DASH-D1-009): a view of a bug ticket
 * the user reported (memory #382) by the brain's rule: origin user_report, or none recorded (memory #426).
 * The write-up fields live in the ticket's description (R-D18).
 */
export interface Issue {
  id: string;
  /** The project whose tickets.db holds the ticket. */
  project: string;
  title: string;
  /** Null when the ticket's priority is not one the server maps. */
  severity: IssueSeverity | null;
  priority: TicketPriority;
  status: TicketStatus;
  /** The ticket's own origin: "user_report", or null for a bug filed before the brain recorded origins. */
  origin: "user_report" | null;
  area: string;
  expected: string;
  actual: string;
  repro: string[];
  /** The capture id, or null. */
  capture: string | null;
  /** The stored capture's path; null when there is no capture or it is gone (deleted from Captures). */
  capture_path: string | null;
  pins: IssuePin[];
  /** What the pins are, as the server fingerprints them: sent back with a pinned image drawn from this issue (X-Pinned-For). */
  pins_fingerprint: string;
  /** Paths relative to the project's folder. */
  docs: string[];
  /** The screenshot with its pins burned in; null unless it was drawn for this capture and these pins (a CLI edit makes it null). */
  pinned_image_path: string | null;
  /** tickets.db timestamps, `YYYY-MM-DD HH:MM:SS` UTC. */
  created_at: string;
  updated_at: string | null;
  notes: string | null;
  /** The spend fields, present when the list was asked with `spend=1` (IssueSpendFields). */
  tokens?: number;
  main_tokens?: number;
  subagent_tokens?: number;
  attempts?: number;
  sessions?: number;
  circling?: boolean;
}

/**
 * What an issue cost (server/spend.py, rulings R-D30 as amended and R-D32): fresh tokens, never cache
 * reads. tokens = main_tokens + subagent_tokens. main_tokens is the issue's even share of each session
 * whose prompts or agent text mention it; subagent_tokens counts in full for each ticket a brief names.
 */
export interface IssueSpendFields {
  tokens: number;
  main_tokens: number;
  subagent_tokens: number;
  /** The fix rounds the user saw: 0 before the first hand-over, then 1 + its Still broken outcomes. */
  attempts: number;
  /** The sessions that mention the issue. */
  sessions: number;
  /** attempts or main_tokens at the project's circle limit. */
  circling: boolean;
}

export type SpendResult = "worked on" | "verified" | "still broken";

/** One entry of an issue's session history: a session that mentions it, or a dashboard Verify note (session null). */
export interface SpendEntry {
  session: string | null;
  /** ISO 8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`); null when unknown. */
  when: string | null;
  /** The issue's share of the session's fresh main tokens; 0 for a Verify note. */
  tokens: number;
  result: SpendResult;
  /** The session's first prompt (at most 200 characters), or the note's text. */
  summary: string;
  /** The session's edited files, base names. */
  files: string[];
}

/** GET /api/issues/:id/spend: the figures, the project's circle limit, and the history newest first. */
export interface IssueSpend extends IssueSpendFields {
  limit: CircleLimit;
  history: SpendEntry[];
}

/** A project of GET /api/issues: its git branch and short commit (null when git cannot say). */
export interface IssueProject {
  name: string;
  branch: string | null;
  commit: string | null;
  /** Present when the project's issues could not be read (they are left out). */
  error?: string;
}

/** GET /api/issues[?project=] */
export interface IssueList {
  issues: Issue[];
  projects: IssueProject[];
}

/** The write-up fields and the ticket fields an issue's PATCH takes; POST takes them less status and reason, plus project. */
export interface IssuePatch {
  title?: string;
  severity?: IssueSeverity;
  area?: string;
  expected?: string;
  actual?: string;
  repro?: string[];
  capture?: string | null;
  pins?: IssuePin[];
  docs?: string[];
  status?: TicketStatus;
  /** Only with status wont_fix: the user's reason (R-D20). */
  reason?: string;
}

/** GET /api/templates: a prompt template the packet is wrapped in (data/templates.json, or the four defaults). */
export interface PromptTemplate {
  id: string;
  name: string;
  intro: string;
  /** Empty when the template has no closing line. */
  outro: string;
}

/** PUT /api/issues/:id/pinned-image: where the screenshot with its pins burned in was written. */
export interface PinnedImage {
  path: string;
}

/** GET /api/issues/:id/after: the auto-picked after screenshot (ruling R-D31 as amended). */
export interface IssueAfter {
  capture: Capture | null;
  /** The before screenshot's time, or the ticket's creation; null when neither is known. */
  since: string | null;
}

/** POST /api/issues/:id/verify body (ruling R-D29); the answer is the Issue, with `warning` when its note could not be written. */
export interface IssueVerify {
  result: "verified" | "still broken";
  note?: string | null;
}

export type VerifiedIssue = Issue & { warning?: string };

/** GET /api/verify/failed-steps: a checklist step marked fail, to run again (newest checklist first, then step order). */
export interface FailedStep {
  project: string;
  /** The checklist's day folder. */
  date: string;
  /** The checklist's file name. */
  name: string;
  /** Relative to the project's folder, as the checklist list gives it. */
  path_rel: string;
  step_id: string;
  /** As the runner shows it (bold markup kept). */
  title: string;
  /** The evidence the user typed. */
  seen: string;
  /** The issue logged from the step, or null. */
  issue: string | null;
}

/** A step's result in a round: pass, fail, or null when the step was not marked. */
export type RoundResult = "pass" | "fail" | null;

/** GET /api/rounds: one manual-test checklist of a ticket (or a slug), oldest first (DASH-D1-031). */
export interface Round {
  /** The round's place among the ticket's rounds, oldest first, from "01" (not the file's own NN- prefix). */
  n: string;
  /** The day folder, else the file name's date; null when neither gives one. */
  date: string | null;
  /** number: the file name's own `NN-` (the day's sequence number, as the Checklists list labels it), or null. */
  file: { project: string; path_rel: string; name: string; number: string | null };
  /** From the file name: `NN-YYYY-MM-DD_<slug>-manual-tests.md`. */
  slug: string;
  /** The checklist's `# Title`. */
  note: string;
  /** Not yet under a completed/ folder. */
  pending: boolean;
  /** The newest pending round: its results are the runner's current marks. */
  live: boolean;
  /** Every step of the checklist, by the runner's step id. */
  results: Record<string, RoundResult>;
  /** The checklist's steps in file order, with the runner's titles. */
  steps: { id: string; title: string }[];
}

/** A ticket that has rounds, for the Rounds page's picker. */
export interface RoundsTicket {
  id: string;
  /** The project its prefix names, else the project holding its newest round. */
  project: string;
  rounds: number;
  newest: string | null;
}

export interface RoundsAnswer {
  rounds: Round[];
  tickets: RoundsTicket[];
}

/** A session's state: running while its last stored message is under 2 minutes old (DASH-D1-030). */
export type SessionStatus = "running" | "done";

/** GET /api/sessions: one session of the brain's conversation history (server/routes/sessions.py, DASH-D1-030). */
export interface Session {
  id: string;
  /** The project it worked on (its launch folder, else in the brain its branch); null when neither says. */
  project: string | null;
  /** The first prompt, cut; `(no user prompt)` when it has none. */
  title: string;
  /** False for a session ingested before the brain stored headers: no title, tickets or files until `simplex history ingest --rebuild-headers` runs. */
  header_built: boolean;
  /** It has no user prompt: an automated run. Hidden from the list unless `automated=show`. */
  automated: boolean;
  /** UTC ISO 8601: the first and the last stored message. */
  started: string | null;
  ended: string | null;
  status: SessionStatus;
  messages: number;
  tool_calls: number;
  /** Fresh tokens: input + cache write + output of every API response counted once, subagents included (the Issues screen's measure). */
  tokens: number;
  subagent_tokens: number;
  /** The same with cache reads (`simplex cost`'s total). */
  total_tokens: number;
  subagent_total_tokens: number;
  /** How many subagents it ran. */
  subagents: number;
  /** Ticket ids its messages mention (the stored header's, at most 12). */
  tickets: string[];
  /** Base names of the files its edit calls name (the stored header's, at most 15). */
  files: string[];
  /** The largest main-session response's input + cache tokens. */
  context: number;
  /** The context window it is measured against: 200k, or 1M once a response was larger. */
  window: number;
}

export interface SessionList {
  sessions: Session[];
  /** Sessions matching the filters (before paging). */
  total: number;
  /** Automated sessions the filters would have shown, left out (0 when `automated=show`). */
  hidden: number;
  /** Of those, how many fall among the rows up to the end of this page in the list's order. */
  hidden_here: number;
  /** How many of the sessions the filters keep have no stored header. */
  without_header: number;
  /** Every session counted by project (null: no project), whatever the filters, most first. */
  projects: { name: string | null; sessions: number }[];
  /** Every session by status, whatever the filters. */
  statuses: Record<SessionStatus, number>;
  /** Every session that mentions a ticket id, whatever the filters. */
  with_tickets: number;
  /** Every session that ran a subagent, whatever the filters. */
  with_subagents: number;
  /** Every session by Started band (in the `tz` asked for), whatever the filters. */
  started: Record<"today" | "7d" | "30d" | "older", number>;
  /** Every automated session. (The other counts leave them out unless they are shown.) */
  automated: number;
  /** Set when there is no conversation history to read. */
  notice: string | null;
}

export type SessionEventKind = "user" | "agent" | "tool" | "ok" | "warn" | "error";

/** GET /api/sessions/:id/events: one stored transcript row. */
export interface SessionEvent {
  /** Its place in the whole session, from 0. */
  n: number;
  /** UTC ISO 8601. */
  at: string;
  kind: SessionEventKind;
  text: string;
  /** The stored row's uuid. */
  id: string;
  /** The tool call's block id, for a tool use and its result; null otherwise. */
  call: string | null;
  /** The tool's name, on a tool use or result row; null otherwise. */
  tool: string | null;
  /** On a tool use row: its call's result (`none` when no result row is stored); null otherwise. */
  result: "ok" | "error" | "none" | null;
  /** The stored row's columns; only in an answer for one call (`?call=`). */
  raw?: Record<string, unknown>;
}

export interface SessionEvents {
  events: SessionEvent[];
  total: number;
  /** Rows per kind over the whole session. */
  counts: Record<SessionEventKind, number>;
  /** Tool calls by tool name over the whole session, most first. */
  tools: Record<string, number>;
  /** Tool calls by result over the whole session. */
  results: Record<"ok" | "error" | "none", number>;
  offset: number;
}

export interface SessionMemory {
  /** The stored text id; an id recall recorded before the text ids that names no entry, as recorded. */
  id: string;
  /** null when no memory store holds the entry (so are importance and first_line). */
  type: MemoryType | null;
  importance: number | null;
  first_line: string | null;
}

/** GET /api/sessions/:id */
export interface SessionDetail {
  session: Session;
  details: {
    /** The first prompt as the stored header keeps it (200 characters). */
    prompt: string;
    slug: string | null;
    branch: string | null;
    keywords: string[];
    /** The distiller's summary, when the session has been distilled. */
    summary: string | null;
    summary_source: string | null;
    models: { model: string; responses: number }[];
    /** tokens fresh, total_tokens with cache reads. */
    subagents: { type: string; agents: number; tokens: number; total_tokens: number }[];
    files_changed: { path: string; edits: number }[];
    context: number;
    window: number;
    /** Where the window number comes from. */
    window_source: string;
    memory_in_context: SessionMemory[];
    /** The oldest recall_log row (UTC `YYYY-MM-DD HH:MM:SS`); null when there is none. */
    recall_logged_since: string | null;
    /** Nothing records what recall injected into this session: it ended before recall_log begins. */
    predates_recall_log: boolean;
    /** What the history does not hold, and why. */
    not_recorded: { field: string; why: string }[];
  };
}

/** The docs index's groups (server/docs.py GROUPS), in the list's order. */
export type DocGroup = "Specs" | "Notes" | "Records" | "Session logs";

/** GET /api/docs?project=&q=: one doc of a project's docs index (DASH-D1-032). */
export interface Doc {
  /** `<project>:<path_rel>`. */
  id: string;
  project: string;
  group: DocGroup;
  /** The first `# ` heading, else the file name. */
  title: string;
  /** Relative to the project's folder, `/`-separated: the path an issue's Context names. */
  path_rel: string;
  /** The file's mtime, UTC ISO 8601 to the second. */
  updated: string;
  /** With `q`: where every word was found, the server's rank (title hits first). */
  match?: "title" | "path" | "text";
}

/** GET /api/docs/:project/:path: the doc with its text as stored and the hex SHA-256 of its bytes. */
export interface DocDetail extends Doc {
  sha256: string;
  text: string;
}

/** A Board filter profile (DASH-D1-065, server/routes/board_profiles.py): a saved, named Board view. */
export interface BoardProfile {
  id: string;
  /** Unique case-blind among the profiles, 1 to 60 characters. */
  name: string;
  /** The Board's filter and sort keys as a query string (`priority=high&open.sort=updated`); never `ticket` or `project`. */
  query: string;
  /** The Project selection saved with it, or null: choosing it then keeps the project as it is. */
  project: string | null;
}

/** GET /api/board-profiles: every profile, sorted by name case-blind; `error` says why data/board-profiles.json cannot be read (then none, and a save is refused). */
export interface BoardProfileList {
  profiles: BoardProfile[];
  error?: string;
}

/** A goal.md phase's status, by the contract's rule (.work/DASH-D1-076/api-contract.md, server/goals.py phase_status). */
export type GoalPhaseStatus = "done" | "dropped" | "waiting" | "blocked" | "in_progress" | "not_started" | "no_ticket" | "epic_missing";

/** A phase's epic ticket; a merged epic is still returned (status merged) while its phase reads epic_missing. */
export interface GoalEpicTicket {
  id: string;
  title: string;
  status: TicketStatus;
  priority: TicketPriority;
}

/** A ticket whose epic is the phase's epic (merged ones left out). */
export interface GoalWork {
  id: string;
  title: string;
  status: TicketStatus;
  priority: TicketPriority;
  ticket_type: TicketType;
  created_at: string;
  updated_at: string | null;
  findings_open: number;
}

/** One `**Phase N, ...**` bullet of a goal.md's Phases section. */
export interface GoalPhase {
  /** The phase's position in the list, counted from 0 (not the number in its title): a key, never a label. */
  index: number;
  title: string;
  description: string;
  /** The text after `Exit:`, or null. */
  finish_line: string | null;
  /** The first id with the project's prefix in the bullet, or null. */
  epic: string | null;
  /** Null when there is no epic id or it is not in the project's tickets.db. */
  epic_ticket: GoalEpicTicket | null;
  status: GoalPhaseStatus;
  done_count: number;
  /** The work rows less wont_fix. */
  total_count: number;
  /** Priority (critical first), then id. */
  work: GoalWork[];
}

/** One goal.md: a project's own folder's, or one of its git worktrees'. */
export interface GoalFile {
  project: string;
  prefix: string | null;
  file: string;
  worktree: string;
  /** Null when detached or unknown. */
  branch: string | null;
  /** The first `# ` heading, or null. */
  title: string | null;
  /** False: no `##` heading containing `Phases`. */
  phases_found: boolean;
  phases: GoalPhase[];
}

/** A project, or one goal file of it, whose read failed; the others still answer. */
export interface GoalError {
  project: string;
  error: string;
}

/** GET /api/goals?project= (DASH-D1-076). */
export interface GoalsAnswer {
  goals: GoalFile[];
  errors: GoalError[];
}

/** A ticket as the Devlog and Known issues screens show it (DASH-D2-003, server/devlog.py FIELDS). */
export interface DevlogTicket {
  id: string;
  title: string;
  ticket_type: TicketType;
  status: TicketStatus;
  priority: TicketPriority;
  subject: string | null;
  origin: string | null;
  created_at: string | null;
  updated_at: string | null;
  resolved_at: string | null;
  /** The newest `PLAYER:` note: the line in the player's words (SIMP-D2-219); null when none is written. */
  player_line: string | null;
}

/** A change since the project's last build: done (confirmed) or waiting on the user. */
export interface DevlogChange extends DevlogTicket {
  changed_at: string | null;
  state: "confirmed" | "waiting";
}

/** One project's devlog: GET /api/devlog, PUT /api/devlog/build. */
export interface ProjectDevlog {
  project: string;
  prefix: string | null;
  /** The last build, UTC `YYYY-MM-DD HH:MM:SS`; null when none is marked. */
  build_mark: string | null;
  changes: DevlogChange[];
  known: DevlogTicket[];
}

export interface DevlogAnswer {
  projects: ProjectDevlog[];
  errors: { project: string; error: string }[];
}
