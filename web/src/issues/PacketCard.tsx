import * as React from "react";
import { Copy, Send } from "lucide-react";
import { ApiError, apiGet } from "../api";
import type { CaptureContext, Issue, IssueProject, PromptTemplate } from "../api/types";
import { Badge } from "../components/core/Badge";
import { Button } from "../components/core/Button";
import { Card } from "../components/core/Card";
import { Select } from "../components/forms/Select";
import { Icon } from "../components/Icon";
import { useCopy } from "../shell/copy";
import { keepOwnCase } from "../shell/productName";
import { issuePacket, SEND_LATER, withTemplate } from "./packet";

/** From this window width the packet is a 360px sticky column beside the editor; below it, under the editor (README §1). */
export const PACKET_BESIDE_MIN_WIDTH = 1480;
export const PACKET_COPIED = "Packet copied";

export interface Templates {
  /** null while loading, or when they could not be read. */
  list: PromptTemplate[] | null;
  error: string | null;
}

/** GET /api/templates once (data/templates.json, edited by hand, or the four defaults). */
export function useTemplates(): Templates {
  const [got, setGot] = React.useState<Templates>({ list: null, error: null });
  React.useEffect(() => {
    let cancelled = false;
    apiGet<PromptTemplate[]>("/api/templates").then(
      (list) => { if (!cancelled) setGot(Array.isArray(list) ? { list, error: null } : { list: null, error: "the templates answer is not a list" }); },
      (err: unknown) => { if (!cancelled) setGot({ list: null, error: err instanceof ApiError ? err.message : String(err) }); },
    );
    return () => { cancelled = true; };
  }, []);
  return got;
}

/** The template with `id`, or the first one; null while there are none. */
export function chosenTemplate(templates: Templates, id: string): PromptTemplate | null {
  const list = templates.list ?? [];
  return list.find((t) => t.id === id) ?? list[0] ?? null;
}

/** `body` in `template`, or the bare body while no template can be had. */
export function wrapped(template: PromptTemplate | null, body: string): string {
  return template ? withTemplate(template, body) : body;
}

/** The Template select of the packet card and the batch dialog. */
export function TemplateSelect({ templates, value, onChange }: { templates: Templates; value: string; onChange: (id: string) => void }) {
  const list = templates.list ?? [];
  const chosen = chosenTemplate(templates, value);
  const hint = templates.error !== null ? keepOwnCase("Templates could not be read: " + templates.error) : undefined;
  return (
    <Select label="Template" aria-label="Template" value={chosen?.id ?? ""} disabled={list.length === 0} hint={hint}
      options={list.length ? list.map((t) => ({ value: t.id, label: t.name })) : [{ value: "", label: templates.error === null ? "Loading" : "No templates" }]}
      onChange={(e) => onChange(e.target.value)} />
  );
}

/** The packet's text box: the hand-off's #101114 pre. */
export function PacketText({ text, testId }: { text: string; testId: string }) {
  return (
    <pre data-testid={testId} style={{ margin: 0, padding: 14, background: "var(--inverse-surface)", color: "var(--inverse-text)", fontFamily: "var(--font-mono)", fontSize: 12, lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-word", maxHeight: 520, overflow: "auto" }}>{text}</pre>
  );
}

/**
 * PACKET FOR CLAUDE CODE (README §1, §1b): the Template select, the packet of `issue` wrapped in it,
 * Send to Claude Code shown disabled until the Claude runner exists (ruling R-D19) and Copy. The
 * badge reads Draft: nothing is sent from the dashboard yet. `context` is the screenshot's captured
 * context while the editor's Include in packet switch is on (its Console and Failed requests sections).
 */
export function PacketCard({ issue, project, context = null, templates, templateId, onTemplate }: {
  issue: Issue; project: IssueProject | undefined; context?: CaptureContext | null; templates: Templates; templateId: string; onTemplate: (id: string) => void;
}) {
  const copy = useCopy();
  const text = wrapped(chosenTemplate(templates, templateId), issuePacket(issue, project, context));
  return (
    <Card label="Packet for Claude Code" labelRight={<Badge>Draft</Badge>} padded={false} data-testid="packet-card">
      <div style={{ padding: 12, borderBottom: "1px solid var(--border-soft)" }}>
        <TemplateSelect templates={templates} value={templateId} onChange={onTemplate} />
      </div>
      <PacketText text={text} testId="packet" />
      <div style={{ display: "flex", gap: 10, padding: 12, borderTop: "1px solid var(--border-soft)", flexWrap: "wrap" }}>
        <Button size="sm" icon={<Icon icon={Send} size={14} />} disabled title={SEND_LATER}>Send to Claude Code</Button>
        <Button size="sm" variant="ghost" icon={<Icon icon={Copy} size={14} />} onClick={() => { void copy(text, PACKET_COPIED); }}>Copy</Button>
      </div>
    </Card>
  );
}
