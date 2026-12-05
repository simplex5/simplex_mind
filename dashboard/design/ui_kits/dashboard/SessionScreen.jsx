function SessionScreen({ toast }) {
  const { Card, Badge, Button, IconButton, Tabs, Input, SpecTable, Meter, LogStream, Tooltip } = DS;
  const d = window.SMData;
  const [tab, setTab] = React.useState("transcript");
  const [lines, setLines] = React.useState(d.transcript);
  const [msg, setMsg] = React.useState("");
  const [active, setActive] = React.useState("S-0142");
  const [w, setW] = React.useState(window.innerWidth);
  React.useEffect(() => { const f = () => setW(window.innerWidth); window.addEventListener("resize", f); return () => window.removeEventListener("resize", f); }, []);
  const wide = w >= 1280, mid = w >= 1000;
  const send = () => {
    if (!msg.trim()) return;
    const t = new Date().toTimeString().slice(0, 8);
    setLines((l) => [...l, { time: t, kind: "user", text: msg }, { time: t, kind: "agent", text: "Queued. Working on it." }]);
    setMsg("");
  };
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Sessions", active]} actions={<>
        <Tooltip label="Pause agent"><IconButton label="Pause" size="sm"><Icon name="Pause" /></IconButton></Tooltip>
        <Button size="sm" variant="secondary" icon={<Icon name="Brain" />} onClick={() => toast("Memory M-128 saved from S-0142")}>Save to memory</Button>
        <Button size="sm" variant="danger" onClick={() => toast("Session stopped", "warn")}>Stop</Button>
      </>} />
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: wide ? "240px minmax(0,1fr) 260px" : mid ? "220px minmax(0,1fr)" : "minmax(0,1fr)", overflow: wide ? "hidden" : "auto" }}>
        <aside style={{ borderRight: "1px solid var(--border-soft)", overflow: "auto", display: mid ? "block" : "none" }}>
          <div style={{ ...kitMono, padding: "14px 16px 8px" }}>Sessions</div>
          {d.sessions.map((s) => (
            <div key={s.id} onClick={() => setActive(s.id)} style={{ padding: "10px 16px", cursor: "pointer", borderLeft: "3px solid " + (active === s.id ? "var(--accent)" : "transparent"), background: active === s.id ? "var(--surface-hover)" : "transparent", borderBottom: "1px solid var(--border-hair)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}><span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{s.id} · {s.started}</span><Badge tone={statusTone[s.status]} dot>{statusLabel[s.status]}</Badge></div>
              <div style={{ fontSize: 13.5, fontWeight: 500, marginTop: 4 }}>{s.title}</div>
              <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>{s.project}</div>
            </div>
          ))}
        </aside>
        <section style={{ display: "flex", flexDirection: "column", minHeight: wide ? 0 : 460, minWidth: 0, padding: "0 20px 20px", gap: 14 }}>
          <div style={{ overflowX: "auto", overflowY: "hidden", paddingBottom: 2, flex: "none", scrollbarWidth: "none" }}><Tabs style={{ minWidth: "max-content" }} value={tab} onChange={setTab} tabs={[{ value: "transcript", label: "Transcript", count: lines.length }, { value: "tools", label: "Tool calls", count: 17 }, { value: "diff", label: "Diff", count: 1 }, { value: "raw", label: "Raw output" }]} /></div>
          {tab === "diff" ? (
            <LogStream inverse style={{ flex: 1 }} lines={[{ time: "L41", kind: "tool", text: "  export function isExpired(t: Token) {" }, { time: "L42", kind: "error", text: "-   return t.exp < Date.now();" }, { time: "L42", kind: "ok", text: "+   const expMs = t.exp * 1000;" }, { time: "L43", kind: "ok", text: "+   return expMs < Date.now();" }, { time: "L44", kind: "tool", text: "  }" }]} />
          ) : tab === "raw" ? (
            <LogStream inverse style={{ flex: 1 }} lines={[{ time: "14:02:28", kind: "tool", text: "$ pnpm test src/auth" }, { time: "14:02:33", kind: "warn", text: "deprecated: jest.useFakeTimers('legacy')" }, { time: "14:02:35", kind: "ok", text: "Tests: 12 passed, 12 total" }]} />
          ) : (
            <LogStream style={{ flex: 1 }} lines={tab === "tools" ? lines.filter((l) => l.kind === "tool") : lines} />
          )}
          <div style={{ display: "flex", gap: 10, alignItems: "flex-end" }}>
            <div style={{ flex: 1 }}><Input placeholder="Message Claude Code…" value={msg} onChange={(e) => setMsg(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()} /></div>
            <Button icon={<Icon name="CornerDownLeft" />} onClick={send}>Send</Button>
          </div>
        </section>
        <aside style={{ borderLeft: wide ? "1px solid var(--border-soft)" : 0, borderTop: wide ? 0 : "1px solid var(--border-soft)", gridColumn: wide ? "auto" : "1 / -1", padding: 16, display: wide ? "flex" : "grid", gridTemplateColumns: wide ? undefined : "repeat(auto-fit,minmax(240px,1fr))", flexDirection: "column", gap: 16, overflow: wide ? "auto" : "visible", alignItems: "start" }}>
          <Card label="Session" labelRight={<Badge tone="accent" dot>Running</Badge>} titleBlock={{ left: "S-0142", right: "orbit-api" }}>
            <SpecTable rows={[{ label: "Agent", value: "Claude Code" }, { label: "Model", value: "claude-sonnet" }, { label: "Branch", value: "feat/token-refresh" }, { label: "Tool calls", value: "17" }, { label: "Files changed", value: "1", tone: "accent" }, { label: "Tests", value: "12/12", tone: "ok" }]} />
          </Card>
          <Meter label="Context window" value={48.2} max={200} unit="k" limit={160} />
          <Card quiet label="Memory in context">
            <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13 }}>
              {d.memory.slice(0, 3).map((m) => <div key={m.id} style={{ display: "flex", gap: 8 }}><span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", flex: "none" }}>{m.id}</span><span>{m.title}</span></div>)}
            </div>
          </Card>
        </aside>
      </div>
    </>
  );
}
window.SessionScreen = SessionScreen;
