import * as React from "react";
import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, MeasuringStrategy, pointerWithin, rectIntersection, useDndContext,
  useDraggable, useDroppable, useSensor, useSensors,
  type Announcements, type CollisionDetection, type DragEndEvent, type DragStartEvent, type KeyboardCoordinateGetter,
} from "@dnd-kit/core";
import type { Ticket, TicketStatus } from "../api/types";
import { Button } from "../components/core/Button";
import { Dialog } from "../components/feedback/Dialog";

/**
 * Moving Board cards between the brain's statuses (DASH-D1-035, rulings memories #408 and #410), with
 * @dnd-kit/core: a pointer drag (it starts after 5 px, so a click still opens the card), or the keyboard
 * on a focused card (Space picks it up, Arrow Left and Right step through the drop targets, Space drops,
 * Escape cancels; Enter still opens it). The targets are the columns, and, while a card is dragged, the
 * Done column's two halves Done and Won't fix. merged is never a target and a merged ticket never drags.
 */

/** A status a card can be dropped on: every brain status but merged (ruling memory #408). */
export type DropStatus = Exclude<TicketStatus, "merged">;

/** The drop targets in the order the arrow keys step through them. */
export const DROP_ORDER: readonly DropStatus[] = ["open", "in_progress", "blocked", "pending_user_verification", "done", "wont_fix"];

export const DROP_LABEL: Record<DropStatus, string> = {
  open: "Open", in_progress: "In progress", blocked: "Blocked", pending_user_verification: "Awaiting you", done: "Done", wont_fix: "Won't fix",
};

/** The Done column's halves while a card is dragged (ruling memory #410). */
export const DONE_HALVES: readonly DropStatus[] = ["done", "wont_fix"];

export const DRAG_LINE = "drag cards between columns";
/** The Dialog's one line saying why the brain asks (CLAUDE.md, closure guard rules 1 and 2). */
export const WORDS_LINE = "The brain closes a user-reported bug or a user-facing ticket only on the user's own words; yours are kept on the ticket.";

/** The statuses a drop out of Awaiting you asks Still broken or Just move it for (ruling memory #412). */
export const STILL_BROKEN_TO: readonly DropStatus[] = ["open", "in_progress", "blocked"];
/** The Dialog's line: what each choice writes. */
export const LEAVING_LINE = "Still broken counts this as another fix round, as Verify's Still broken does, and keeps what you saw on the issue. Just move it changes the status only.";
export const LEAVING_NOTE = "What you see now";

const DROP_PREFIX = "drop:";
export const dropId = (status: DropStatus): string => DROP_PREFIX + status;
const statusOfDrop = (id: unknown): DropStatus | null => {
  const s = String(id ?? "");
  return s.startsWith(DROP_PREFIX) ? (s.slice(DROP_PREFIX.length) as DropStatus) : null;
};

/**
 * Whether a move needs the user's own words first: to done or wont_fix, of a ticket the brain's closure
 * guard holds to them (ticket_db._is_user_reported: origin user_report, or a bug with no origin; or user-facing).
 */
export function needsWords(t: Pick<Ticket, "ticket_type" | "origin" | "user_facing">, status: TicketStatus): boolean {
  if (status !== "done" && status !== "wont_fix") return false;
  return t.origin === "user_report" || (t.origin == null && t.ticket_type === "bug") || Boolean(t.user_facing);
}

/**
 * Whether a drop asks Still broken or Just move it first: an issue (routes/issues.py is_issue: a bug the
 * user reported by the brain's rule, origin user_report or none recorded; the tickets Verify takes)
 * leaving Awaiting you for open, in progress or blocked.
 */
export function asksStillBroken(t: Pick<Ticket, "ticket_type" | "origin" | "status">, status: TicketStatus): boolean {
  return t.status === "pending_user_verification" && t.ticket_type === "bug" && (t.origin === "user_report" || t.origin == null)
    && (STILL_BROKEN_TO as readonly TicketStatus[]).includes(status);
}

/**
 * The keyboard sensor's step: Arrow Right or Left puts the card on the next or previous drop target in
 * DROP_ORDER that is on the page, centred across it and kept within its height.
 */
export const boardCoordinates: KeyboardCoordinateGetter = (event, { context, currentCoordinates }) => {
  const step = event.code === "ArrowRight" ? 1 : event.code === "ArrowLeft" ? -1 : 0;
  const card = context.collisionRect;
  if (step === 0 || !card) return undefined;
  event.preventDefault();
  const here = statusOfDrop(context.over?.id) ?? (context.active?.data.current?.status as DropStatus | undefined);
  let i = here === undefined ? -1 : DROP_ORDER.indexOf(here);
  for (i += step; i >= 0 && i < DROP_ORDER.length; i += step) {
    const target = context.droppableRects.get(dropId(DROP_ORDER[i] as DropStatus));
    if (!target) continue;
    const bottom = Math.max(target.top, target.top + target.height - card.height);
    return { x: target.left + (target.width - card.width) / 2, y: Math.min(Math.max(currentCoordinates.y, target.top), bottom) };
  }
  return undefined;
};

/** The pointer's target when it is over one; else the rectangles' (the keyboard has no pointer). */
const collide: CollisionDetection = (args) => {
  const hits = pointerWithin(args);
  return hits.length ? hits : rectIntersection(args);
};

const KEYS = { start: ["Space"], cancel: ["Escape"], end: ["Space"] };

const where = (id: unknown): string => {
  const s = statusOfDrop(id);
  return s ? DROP_LABEL[s] : "no column";
};

const announcements: Announcements = {
  onDragStart: ({ active }) => `Picked up ${active.id}.`,
  onDragOver: ({ active, over }) => `${active.id} is over ${where(over?.id)}.`,
  onDragEnd: ({ active, over }) => (over ? `${active.id} was dropped on ${where(over.id)}.` : `${active.id} was put back.`),
  onDragCancel: ({ active }) => `Moving ${active.id} was cancelled; it is back where it was.`,
};
const INSTRUCTIONS = "To move a card, press Space, then Arrow Left or Right to choose a column, and Space to drop it there. Escape puts it back. Enter opens the ticket.";

/**
 * The drag context around the board: `onDrop(ticket, status)` for a drop on another status's target;
 * `overlay` draws the card that follows the pointer. The click a pointer drag ends with does not reach
 * the card: the pointer sensor swallows it.
 */
export function BoardDnd({ tickets, onDrop, overlay, children }: {
  tickets: readonly Ticket[]; onDrop: (ticket: Ticket, status: DropStatus) => void; overlay: (ticket: Ticket) => React.ReactNode; children: React.ReactNode;
}) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { keyboardCodes: KEYS, coordinateGetter: boardCoordinates }),
  );
  const [active, setActive] = React.useState<Ticket | null>(null);
  const start = (e: DragStartEvent) => setActive(tickets.find((t) => t.id === e.active.id) ?? null);
  const end = (e: DragEndEvent) => {
    const ticket = active ?? tickets.find((t) => t.id === e.active.id) ?? null;
    setActive(null);
    const status = statusOfDrop(e.over?.id);
    if (ticket && status && status !== ticket.status && ticket.status !== "merged") onDrop(ticket, status);
  };
  const cancel = () => setActive(null);
  return (
    <>
      {/* the Done halves appear once a drag starts: measured while dragging, not only before */}
      <DndContext sensors={sensors} collisionDetection={collide} measuring={{ droppable: { strategy: MeasuringStrategy.Always } }}
        accessibility={{ announcements, screenReaderInstructions: { draggable: INSTRUCTIONS } }}
        onDragStart={start} onDragEnd={end} onDragCancel={cancel}>
        {children}
        <DragOverlay>{active ? <div data-testid="drag-overlay">{overlay(active)}</div> : null}</DragOverlay>
      </DndContext>
    </>
  );
}

/** A card's drag: its node, handlers and attributes, and whether it is the one being dragged. A merged ticket does not drag. */
export function useCardDrag(ticket: Ticket) {
  return useDraggable({ id: ticket.id, data: { status: ticket.status }, disabled: ticket.status === "merged" });
}

const dropBorder = (over: boolean, idle: string) => "2px " + (over ? "dashed var(--phosphor)" : idle);

/** A column that is one drop target: the hand-off's 2px dashed phosphor border while a card is over it. */
export function DropColumn({ status, testId, children }: { status: DropStatus; testId: string; children: React.ReactNode }) {
  const { setNodeRef, isOver } = useDroppable({ id: dropId(status) });
  return (
    <div ref={setNodeRef} data-testid={testId} data-drop={status} data-over={isOver ? "true" : undefined}
      style={{ border: dropBorder(isOver, "solid var(--border-hair)"), minHeight: 320, display: "flex", flexDirection: "column", minWidth: 0 }}>
      {children}
    </div>
  );
}

function DoneHalf({ status }: { status: DropStatus }) {
  const { setNodeRef, isOver } = useDroppable({ id: dropId(status) });
  return (
    <div ref={setNodeRef} data-testid={"drop-" + status} data-drop={status} data-over={isOver ? "true" : undefined}
      style={{ flex: 1, minHeight: 0, border: dropBorder(isOver, "dashed var(--border-default)"), background: "var(--surface-card)", display: "flex", alignItems: "center", justifyContent: "center",
        fontFamily: "var(--font-display)", fontSize: 21, lineHeight: 1, textTransform: "uppercase", color: isOver ? "var(--phosphor)" : "var(--lavender)" }}>
      {DROP_LABEL[status]}
    </div>
  );
}

/** The Done column: not a target itself; while a card is dragged its halves Done and Won't fix cover it, each its own target. */
export function DoneColumn({ testId, children }: { testId: string; children: React.ReactNode }) {
  const { active } = useDndContext();
  return (
    <div data-testid={testId} style={{ position: "relative", border: "2px solid var(--border-hair)", minHeight: 320, display: "flex", flexDirection: "column", minWidth: 0 }}>
      {children}
      {active && (
        <div data-testid="done-halves" style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", gap: 8, padding: 8, background: "var(--surface-page)", zIndex: 2 }}>
          {DONE_HALVES.map((s) => <DoneHalf key={s} status={s} />)}
        </div>
      )}
    </div>
  );
}

/**
 * The confirmation before a guarded close (needsWords): the user's own words, required. Cancel sends
 * nothing and the card stays where it was.
 */
export function ConfirmMoveDialog({ ticket, status, onCancel, onConfirm }: {
  ticket: Ticket; status: DropStatus; onCancel: () => void; onConfirm: (words: string) => void;
}) {
  const [words, setWords] = React.useState("");
  const label = DROP_LABEL[status];
  return (
    <Dialog open title={label + " · " + ticket.id} onClose={onCancel} footer={<>
      <Button size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
      <Button size="sm" variant={status === "wont_fix" ? "danger" : "primary"} disabled={!words.trim()} onClick={() => onConfirm(words.trim())}>{"Move to " + label}</Button>
    </>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <span>{WORDS_LINE}</span>
        <textarea aria-label="Your confirmation" required autoFocus value={words} placeholder="In your own words, required" onChange={(e) => setWords(e.target.value)}
          style={{ width: "100%", boxSizing: "border-box", minHeight: 72, resize: "vertical", padding: "8px 12px", background: "var(--surface-card)", border: "1px solid var(--border-soft)", fontFamily: "var(--font-body)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none" }} />
      </div>
    </Dialog>
  );
}

/**
 * A drop of an issue out of Awaiting you (asksStillBroken): Still broken sends what the user saw (it may
 * be blank) with the status, Verify's own round; Just move it sends the status alone. Cancel sends nothing
 * and the card stays where it was.
 */
export function LeaveAwaitingDialog({ ticket, status, onCancel, onMove }: {
  ticket: Ticket; status: DropStatus; onCancel: () => void; onMove: (stillBroken: string | null) => void;
}) {
  const [seen, setSeen] = React.useState("");
  return (
    <Dialog open title={DROP_LABEL[status] + " · " + ticket.id} onClose={onCancel} footer={<>
      <Button size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
      <Button size="sm" variant="secondary" onClick={() => onMove(null)}>Just move it</Button>
      <Button size="sm" variant="danger" onClick={() => onMove(seen.trim())}>Still broken</Button>
    </>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <span>{LEAVING_LINE}</span>
        <textarea aria-label={LEAVING_NOTE} autoFocus value={seen} placeholder={LEAVING_NOTE + ", for Still broken"} onChange={(e) => setSeen(e.target.value)}
          style={{ width: "100%", boxSizing: "border-box", minHeight: 72, resize: "vertical", padding: "8px 12px", background: "var(--surface-card)", border: "1px solid var(--border-soft)", fontFamily: "var(--font-body)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none" }} />
      </div>
    </Dialog>
  );
}
