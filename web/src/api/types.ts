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
  [column: string]: unknown;
}

/** A ticket row as ticket_db.list_tickets returns it. */
export interface Ticket extends TicketColumns {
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
  ticket_ids: string[];
  verified_against: string | null;
  /** Commits under its Covers paths since verification; null when unknown or not audited (completed). */
  commits_since: number | null;
  /** A cited ticket is done or wont_fix; null when not audited (completed). */
  cites_closed: boolean | null;
  reviewed_exists: boolean;
}

/** GET /api/checklists/:project/:date/:name */
export interface ChecklistFile {
  project: string;
  path_rel: string;
  text: string;
  /** The `_reviewed.md` twin, or null when there is none. */
  reviewed_text: string | null;
}

export type MemoryType = "fact" | "preference" | "event" | "insight" | "task" | "relationship" | "decision";

/** GET /api/memory: one entry of the list. */
export interface MemoryEntry {
  id: number;
  type: MemoryType;
  importance: number;
  /** "global" or a project name. */
  scope: string;
  content: string;
  tags: unknown[];
  created_at: string;
  superseded_by: number | null;
  ticket_ids: string[];
}

/** An entry of /api/memory/:id: every stored column but the embedding. */
export interface MemoryEntryFull extends MemoryEntry {
  source: string | null;
  confidence: number | null;
  updated_at: string | null;
  is_active: number;
  expires_at: string | null;
  has_embedding?: boolean;
  [column: string]: unknown;
}

/** GET /api/memory?q=&scope=&type=&limit=&offset= */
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
