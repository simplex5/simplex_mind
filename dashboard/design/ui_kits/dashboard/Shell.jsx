const DS = window.SimplexMindDesignSystem_857029;
const Picto = (p) => (DS.Pictogram ? React.createElement(DS.Pictogram, p) : null);

function Icon({ name, size = 16 }) {
  const lib = window.lucide && window.lucide.icons;
  const node = lib && lib[name];
  if (!node) return <span style={{ width: size, height: size, display: "inline-block" }}></span>;
  const kids = typeof node[0] === "string" ? node[2] : node;
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="square" strokeLinejoin="miter" style={{ flex: "none" }}>
      {kids.map(([tag, attrs], i) => React.createElement(tag, { key: i, ...attrs }))}
    </svg>
  );
}

const statusTone = { ok: "ok", warn: "warn", danger: "danger", running: "accent", error: "danger", done: "neutral" };
const statusLabel = { ok: "Nominal", warn: "Attention", danger: "Fault", running: "Running", error: "Error", done: "Done" };

const kitMono = { fontFamily: "var(--font-mono)", fontSize: 10.5, fontWeight: 500, letterSpacing: "var(--tracking-label)", textTransform: "uppercase", color: "var(--text-label)" };

function TopBar({ crumbs, actions }) {
  return (
    <header style={{ height: 52, flex: "none", display: "flex", alignItems: "center", gap: 16, padding: "0 20px", borderBottom: "2px solid var(--border-default)", background: "var(--surface-page)" }}>
      <div style={{ fontFamily: "var(--font-display)", fontSize: 24, lineHeight: 1, color: "var(--phosphor)", textTransform: "uppercase", display: "flex", alignItems: "center", gap: 0, flex: "1 1 auto", minWidth: 0, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
        <span>READY. LOAD "</span>{crumbs.slice(1).map((c, i) => <React.Fragment key={i}>{i > 0 && <span style={{ color: "var(--lavender)" }}>/</span>}<span>{c}</span></React.Fragment>)}<span>",8,1</span>
        <span style={{ display: "inline-block", width: 10, height: 18, background: "var(--phosphor)", marginLeft: 8, animation: "spx-blink var(--dur-blink) steps(1,end) infinite" }}></span>
      </div>
      <div style={{ marginLeft: "auto", flex: "none", display: "flex", gap: 10, alignItems: "center", whiteSpace: "nowrap" }}>{actions}</div>
    </header>
  );
}

function Shell({ view, setView, children }) {
  const { SideNav, Badge } = DS;
  const d = window.SMData;
  return (
    <div style={{ height: "100vh", boxSizing: "border-box", padding: 12, background: "var(--surface-bezel)" }}>
    <div style={{ display: "flex", height: "100%", background: "var(--surface-page)", overflow: "hidden" }}>
      <SideNav value={view} onChange={setView}
        sections={[
          { items: [{ value: "overview", label: "Overview", icon: <Icon name="LayoutGrid" /> }] },
          { title: "Review · R-018", items: [
            { value: "review", label: "Issues", icon: <Icon name="MessageSquareWarning" /> },
            { value: "checklist", label: "Checklist", icon: <Icon name="ListChecks" /> },
            { value: "verify", label: "Verify", icon: <Icon name="CopyCheck" /> },
            { value: "captures", label: "Captures", icon: <Icon name="Images" /> },
            { value: "docs", label: "Docs & notes", icon: <Icon name="FileText" /> },
          ] },
          { title: "Workspace", items: [
            { value: "board", label: "Board", icon: <Icon name="SquareKanban" /> },
            { value: "rounds", label: "Rounds", icon: <Icon name="History" /> },
            { value: "notes", label: "Notes", icon: <Icon name="NotebookPen" /> },
            { value: "session", label: "Sessions", icon: <Icon name="SquareTerminal" />, count: d.sessions.length },
            { value: "memory", label: "Memory", icon: <Icon name="Brain" />, count: 128 },
          ] },
          { title: "Projects", items: d.projects.map((p) => ({ value: "p-" + p.id, label: p.name, icon: <Icon name="Folder" /> })) },
        ]}
        footer={<div style={{ display: "flex", flexDirection: "column", gap: 8 }}><div style={{ display: "flex", gap: 10, alignItems: "flex-end" }}><Picto kind="laptop" highlight /><Picto kind="rack" future /></div><div><Badge tone="ok" dot>Claude Code linked</Badge></div><span style={{ fontFamily: "var(--font-display)", fontSize: 18, color: "var(--lavender)" }}>64K RAM SYSTEM · 38911 BYTES FREE</span><span style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)" }}>v0.4 · localhost:4317</span></div>} />
      <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>{children}</div>
    </div>
    </div>
  );
}

Object.assign(window, { DS, Picto, Icon, TopBar, Shell, statusTone, statusLabel, kitMono });
