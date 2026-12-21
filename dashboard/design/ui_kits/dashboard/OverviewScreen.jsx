function OverviewScreen({ go }) {
  const { Card, Badge, Button, StatReadout, Meter } = DS;
  const d = window.SMData;
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Overview"]} actions={<Button size="sm" icon={<Icon name="Plus" />} onClick={() => go("session")}>New session</Button>} />
      <main style={{ flex: 1, overflow: "auto", padding: 24, backgroundImage: "var(--bg-grid-fine)", display: "flex", flexDirection: "column", gap: 24 }}>
        <Card label="Today" labelRight={<span>2026-10-16</span>}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4,minmax(0,1fr))", gap: 16 }}>
            <StatReadout label="Active sessions" value="1" delta="▲ 1 since 13:00" deltaTone="accent" />
            <StatReadout label="Memory entries" value="128" delta="▲ 6 today" />
            <StatReadout label="Tokens used" value="200.2" unit="k" delta="40% of daily budget" deltaTone="warn" />
            <StatReadout label="Open errors" value="1" delta="telemetry-pipe" deltaTone="danger" />
          </div>
        </Card>
        <div>
          <div style={{ ...kitMono, marginBottom: 10 }}>Projects · {d.projects.length}</div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(260px,1fr))", gap: 20 }}>
            {d.projects.map((p) => (
              <Card key={p.id} label={p.name} labelRight={<Badge tone={statusTone[p.status]} dot>{statusLabel[p.status]}</Badge>} titleBlock={{ left: p.path, right: p.updated }} style={{ cursor: "pointer" }} onClick={() => go("memory")}>
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ display: "flex", gap: 10, alignItems: "center" }}><Picto kind={p.sessions ? "laptop" : "desktop"} highlight={p.status === "warn"} /><span style={{ fontFamily: "var(--font-mono)", fontSize: 12.5, display: "flex", gap: 6, alignItems: "center", color: "var(--text-bright)" }}><Icon name="GitBranch" size={14} />{p.branch}</span></div>
                  <div style={{ display: "flex", gap: 20 }}>
                    <StatReadout label="Sessions" value={p.sessions} />
                    <StatReadout label="Memory" value={p.memory} />
                  </div>
                </div>
              </Card>
            ))}
          </div>
        </div>
        <Card label="Recent sessions" labelRight={<a href="#" onClick={(e) => { e.preventDefault(); go("session"); }} style={{ color: "inherit" }}>View all →</a>} padded={false}>
          {d.sessions.map((s, i) => (
            <div key={s.id} onClick={() => go("session")} style={{ display: "grid", gridTemplateColumns: "80px minmax(0,1fr) 140px 80px 90px", gap: 16, alignItems: "center", padding: "10px 14px", borderTop: i ? "1px solid var(--border-hair)" : 0, cursor: "pointer" }}>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-faint)" }}>{s.id}</span>
              <span style={{ fontWeight: 500 }}>{s.title}</span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-muted)" }}>{s.project}</span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-muted)" }}>{s.tokens}</span>
              <Badge tone={statusTone[s.status]} dot>{statusLabel[s.status]}</Badge>
            </div>
          ))}
        </Card>
        <Card quiet label="Context budget">
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2,minmax(0,1fr))", gap: 24 }}>
            <Meter label="Daily tokens" value={200} max={500} unit="k" limit={400} />
            <Meter label="Memory index" value={128} max={160} limit={150} unit="entries" />
          </div>
        </Card>
      </main>
    </>
  );
}
window.OverviewScreen = OverviewScreen;
