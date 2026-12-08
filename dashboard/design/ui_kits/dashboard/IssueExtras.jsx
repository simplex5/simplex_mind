const extrasHead = { display: "flex", alignItems: "center", gap: 10, justifyContent: "space-between", flexWrap: "wrap" };
const extrasRow = { fontFamily: "var(--font-mono)", fontSize: 12.5 };

function isCircling(issue) {
  const L = window.SMFeatures.circleLimit;
  const attempts = (issue.history || []).filter((h) => h.result !== "introduced").length;
  return attempts >= L.attempts || (issue.tokens || 0) >= L.tokensK;
}

function SpendLine({ issue }) {
  const { Meter, Badge } = DS;
  const L = window.SMFeatures.circleLimit;
  const attempts = (issue.history || []).filter((h) => h.result !== "introduced").length;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <Meter label={"Spend on this issue · " + attempts + " attempt" + (attempts === 1 ? "" : "s")} value={issue.tokens || 0} max={120} limit={L.tokensK} unit="k tokens" />
      {isCircling(issue) && <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", border: "2px dashed var(--warn)", padding: "8px 12px" }}>
        <Badge tone="warn" dot>Going in circles?</Badge>
        <span style={{ fontSize: 13, color: "var(--text-body)" }}>{attempts} attempts and {issue.tokens}k tokens. Try "Investigate only" before another fix.</span>
      </div>}
    </div>
  );
}

function CapturedContext({ issue, include, setInclude }) {
  const { LogStream, Switch, Badge } = DS;
  const c = issue.console || [], n = issue.network || [];
  if (!c.length && !n.length) return (
    <div style={{ ...kitMono, color: "var(--text-faint)", border: "1px dashed var(--border-soft)", padding: "10px 12px" }}>No console or network capture with this screenshot</div>
  );
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={extrasHead}>
        <span style={kitMono}>Captured with screenshot · browser extension</span>
        <Switch label="Include in packet" checked={include} onChange={(e) => setInclude(e.target.checked)} />
      </div>
      {c.length > 0 && <LogStream inverse lines={c} />}
      {n.length > 0 && (
        <div style={{ border: "1px solid var(--border-soft)" }}>
          {n.map((r, i) => (
            <div key={i} style={{ ...extrasRow, display: "grid", gridTemplateColumns: "48px minmax(0,1fr) 52px 56px", gap: 12, padding: "5px 12px", borderTop: i ? "1px solid var(--border-hair)" : 0, alignItems: "center" }}>
              <span style={{ color: "var(--lavender)" }}>{r.method}</span>
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.url}</span>
              <span>{r.status >= 400 ? <Badge tone="danger">{r.status}</Badge> : <span style={{ color: "var(--ok)" }}>{r.status}</span>}</span>
              <span style={{ color: "var(--text-faint)", textAlign: "right" }}>{r.ms}ms</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function ReproSteps({ steps, onChange, toast }) {
  const { Input, Button } = DS;
  const [draft, setDraft] = React.useState("");
  const [rec, setRec] = React.useState(false);
  const recRef = React.useRef(null);
  const add = (t) => { const v = (t || draft).trim(); if (!v) return; onChange([...steps, v]); setDraft(""); };
  const toggleRec = () => {
    if (rec) { recRef.current && recRef.current.stop(); setRec(false); return; }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { toast("Dictation isn't available in this browser", "warn"); return; }
    const r = new SR(); r.continuous = true; r.interimResults = false;
    r.onresult = (e) => { const t = e.results[e.results.length - 1][0].transcript; t.split(/\b(?:then|next)\b/i).map((s) => s.trim()).filter(Boolean).forEach((s) => onChange((prev) => [...prev, s.replace(/^./, (c) => c.toUpperCase())])); };
    r.onend = () => setRec(false);
    recRef.current = r; r.start(); setRec(true);
  };
  const move = (i, d) => { const n = [...steps]; const j = i + d; if (j < 0 || j >= n.length) return; [n[i], n[j]] = [n[j], n[i]]; onChange(n); };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={extrasHead}>
        <span style={kitMono}>Repro steps</span>
        <Button size="sm" variant={rec ? "danger" : "ghost"} icon={<Icon name={rec ? "Square" : "Mic"} />} onClick={toggleRec}>{rec ? "Stop dictation" : "Dictate"}</Button>
      </div>
      {steps.length > 0 && <ol style={{ margin: 0, padding: 0, listStyle: "none", border: "1px solid var(--border-soft)" }}>
        {steps.map((s, i) => (
          <li key={i} style={{ display: "grid", gridTemplateColumns: "28px minmax(0,1fr) auto", gap: 10, alignItems: "center", padding: "6px 10px", borderTop: i ? "1px solid var(--border-hair)" : 0 }}>
            <span style={{ fontFamily: "var(--font-display)", fontSize: 20, color: "var(--phosphor)", lineHeight: 1 }}>{i + 1}.</span>
            <span style={{ fontSize: 13.5 }}>{s}</span>
            <span style={{ display: "flex", gap: 2, color: "var(--text-faint)" }}>
              <button aria-label="Move up" onClick={() => move(i, -1)} style={{ all: "unset", cursor: "pointer", display: "grid" }}><Icon name="ChevronUp" size={14} /></button>
              <button aria-label="Move down" onClick={() => move(i, 1)} style={{ all: "unset", cursor: "pointer", display: "grid" }}><Icon name="ChevronDown" size={14} /></button>
              <button aria-label="Remove step" onClick={() => onChange(steps.filter((_, j) => j !== i))} style={{ all: "unset", cursor: "pointer", display: "grid" }}><Icon name="X" size={14} /></button>
            </span>
          </li>
        ))}
      </ol>}
      <div style={{ display: "flex", gap: 10, alignItems: "flex-end" }}>
        <div style={{ flex: 1 }}><Input placeholder={rec ? "Listening… say “then” between steps" : "Add a step and press Enter"} value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} /></div>
        <Button size="sm" variant="secondary" onClick={() => add()}>Add</Button>
      </div>
    </div>
  );
}

function IssueHistory({ issue, go }) {
  const { Badge } = DS;
  const h = issue.history || [];
  const tone = { introduced: "neutral", "still broken": "danger", fixed: "ok", verified: "ok" };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <span style={kitMono}>Session history · {h.length}</span>
      {!h.length && <div style={{ ...kitMono, color: "var(--text-faint)", border: "1px dashed var(--border-soft)", padding: "10px 12px" }}>No sessions have touched this issue yet</div>}
      <div style={{ display: "flex", flexDirection: "column" }}>
        {h.map((s, i) => (
          <div key={i} style={{ display: "grid", gridTemplateColumns: "18px minmax(0,1fr)", gap: 12 }}>
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
              <span style={{ width: 10, height: 10, marginTop: 5, background: s.result === "fixed" ? "var(--phosphor)" : s.result === "still broken" ? "var(--danger)" : "var(--lavender)" }}></span>
              {i < h.length - 1 && <span style={{ flex: 1, width: 0, borderLeft: "2px dashed var(--border-default)" }}></span>}
            </div>
            <div style={{ paddingBottom: 14, display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
              <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                <button onClick={() => go && go("session")} style={{ all: "unset", cursor: "pointer", fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--phosphor)", textDecoration: "underline", textUnderlineOffset: 3 }}>{s.session}</button>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{s.when} · {s.tokens}k</span>
                <Badge tone={tone[s.result]}>{s.result}</Badge>
              </div>
              <div style={{ fontSize: 13, textWrap: "pretty" }}>{s.summary}</div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>{s.files.map((f) => <span key={f} style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", border: "1px solid var(--border-soft)", padding: "1px 6px" }}>{f}</span>)}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function renderTemplate(tplId, body) {
  const t = window.SMFeatures.templates.find((x) => x.id === tplId) || window.SMFeatures.templates[0];
  return [t.intro, "", body, t.outro ? "" : null, t.outro || null].filter((x) => x !== null).join("\n");
}

function BatchSendDialog({ open, onClose, issues, onSend }) {
  const { Dialog, Button, Checkbox, Select, Badge } = DS;
  const [order, setOrder] = React.useState([]);
  const [picked, setPicked] = React.useState({});
  const [tpl, setTpl] = React.useState("fix");
  React.useEffect(() => {
    if (!open) return;
    const rank = { blocker: 0, major: 1, minor: 2, polish: 3 };
    const o = issues.filter((i) => i.status === "open").sort((a, b) => rank[a.severity] - rank[b.severity]).map((i) => i.id);
    setOrder(o); setPicked(Object.fromEntries(o.map((id) => [id, true])));
  }, [open]);
  const move = (k, d) => { const n = [...order]; const j = k + d; if (j < 0 || j >= n.length) return; [n[k], n[j]] = [n[j], n[k]]; setOrder(n); };
  const chosen = order.filter((id) => picked[id]);
  return (
    <Dialog open={open} title="Send open issues to Claude Code" onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button icon={<Icon name="Send" />} disabled={!chosen.length} onClick={() => onSend(chosen, tpl)}>Send {chosen.length} in this order</Button></>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14, width: "min(520px, 80vw)" }}>
        <Select label="Template" value={tpl} onChange={(e) => setTpl(e.target.value)} options={window.SMFeatures.templates.map((t) => ({ value: t.id, label: t.name }))} />
        <div style={kitMono}>Order · sorted by severity, then yours</div>
        {!order.length && <div style={{ ...kitMono, color: "var(--text-faint)" }}>No open issues</div>}
        <div style={{ border: "1px solid var(--border-soft)" }}>
          {order.map((id, k) => {
            const i = issues.find((x) => x.id === id);
            return (
              <div key={id} style={{ display: "grid", gridTemplateColumns: "auto 26px minmax(0,1fr) auto auto", gap: 10, alignItems: "center", padding: "8px 10px", borderTop: k ? "1px solid var(--border-hair)" : 0, opacity: picked[id] ? 1 : 0.5 }}>
                <Checkbox checked={!!picked[id]} onChange={(e) => setPicked({ ...picked, [id]: e.target.checked })} />
                <span style={{ fontFamily: "var(--font-display)", fontSize: 20, color: "var(--phosphor)", lineHeight: 1 }}>{picked[id] ? chosen.indexOf(id) + 1 + "." : "–"}</span>
                <span style={{ fontSize: 13.5, minWidth: 0 }}><span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", marginRight: 8 }}>{i.id}</span>{i.title || "Untitled issue"}</span>
                <Badge tone={sevTone[i.severity]}>{i.severity}</Badge>
                <span style={{ display: "flex", color: "var(--text-faint)" }}>
                  <button aria-label="Move up" onClick={() => move(k, -1)} style={{ all: "unset", cursor: "pointer", display: "grid" }}><Icon name="ChevronUp" /></button>
                  <button aria-label="Move down" onClick={() => move(k, 1)} style={{ all: "unset", cursor: "pointer", display: "grid" }}><Icon name="ChevronDown" /></button>
                </span>
              </div>
            );
          })}
        </div>
        <div style={{ fontSize: 13, color: "var(--text-muted)" }}>Sent as one prompt: “Fix these in order. Finish and test each one before starting the next.”</div>
      </div>
    </Dialog>
  );
}

Object.assign(window, { isCircling, SpendLine, CapturedContext, ReproSteps, IssueHistory, renderTemplate, BatchSendDialog });
