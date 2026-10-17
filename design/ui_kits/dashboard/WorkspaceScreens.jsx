const boardCols = [
  { v: "open", label: "Open", tone: "accent" },
  { v: "sent", label: "Sent to Claude", tone: "purple" },
  { v: "fixed", label: "Fixed · re-test", tone: "info" },
  { v: "verified", label: "Verified", tone: "ok" },
];

function BoardScreen({ go, toast }) {
  const { Badge, Select, Button } = DS;
  const F = window.SMFeatures;
  const [cards, setCards] = React.useState(() => { try { return JSON.parse(localStorage.getItem("sm-board")) || F.tickets; } catch (e) { return F.tickets; } });
  const [proj, setProj] = React.useState("All projects");
  const [drag, setDrag] = React.useState(null);
  const [over, setOver] = React.useState(null);
  const save = (n) => { setCards(n); localStorage.setItem("sm-board", JSON.stringify(n)); };
  const move = (id, status) => { const c = cards.find((x) => x.id === id); if (!c || c.status === status) return; save(cards.map((x) => (x.id === id ? { ...x, status } : x))); toast(c.ticket + " → " + boardCols.find((b) => b.v === status).label, "info"); };
  const projects = ["All projects", ...Array.from(new Set(cards.map((c) => c.project)))];
  const shown = cards.filter((c) => proj === "All projects" || c.project === proj);
  const spend = shown.reduce((s, c) => s + c.tokens, 0);
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Board"]} actions={<Button size="sm" variant="ghost" icon={<Icon name="RotateCcw" />} onClick={() => { localStorage.removeItem("sm-board"); setCards(F.tickets); }}>Reset demo</Button>} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 20, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <div style={{ width: 200 }}><Select label="Project" value={proj} onChange={(e) => setProj(e.target.value)} options={projects} /></div>
        <div style={{ ...kitMono, paddingBottom: 8 }}>{shown.length} tickets · {spend.toFixed(1)}k tokens · drag cards between columns</div>
      </div>
      <main style={{ flex: 1, minHeight: 0, overflow: "auto", padding: 20 }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4,minmax(230px,1fr))", gap: 16, minWidth: 960, alignItems: "start" }}>
          {boardCols.map((col) => {
            const list = shown.filter((c) => c.status === col.v);
            return (
              <div key={col.v} onDragOver={(e) => { e.preventDefault(); setOver(col.v); }} onDragLeave={() => setOver(null)} onDrop={(e) => { e.preventDefault(); move(drag, col.v); setDrag(null); setOver(null); }}
                style={{ border: "2px " + (over === col.v ? "dashed var(--phosphor)" : "solid var(--border-hair)"), minHeight: 320, display: "flex", flexDirection: "column" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 12px", borderBottom: "2px solid var(--border-default)" }}>
                  <span style={{ fontFamily: "var(--font-display)", fontSize: 21, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>{col.label}</span>
                  <span style={{ marginLeft: "auto" }}><Badge tone={col.tone}>{list.length}</Badge></span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: 10 }}>
                  {list.map((c) => {
                    const circling = c.attempts >= F.circleLimit.attempts || c.tokens >= F.circleLimit.tokensK;
                    return (
                      <div key={c.id} draggable onDragStart={() => setDrag(c.id)} onDragEnd={() => { setDrag(null); setOver(null); }}
                        onClick={() => c.review === "R-018" ? go(c.status === "fixed" ? "verify" : "review") : c.review.startsWith("Round") ? go("rounds") : go("session")}
                        style={{ border: "2px solid " + (drag === c.id ? "var(--phosphor)" : "var(--border-default)"), background: "var(--surface-card)", padding: "10px 12px", cursor: "grab", display: "flex", flexDirection: "column", gap: 8, opacity: drag === c.id ? 0.6 : 1 }}>
                        <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)" }}>{c.ticket}</span>
                          <span style={{ marginLeft: "auto" }}><Badge tone={sevTone[c.severity]}>{c.severity}</Badge></span>
                        </div>
                        <div style={{ fontSize: 13.5, fontWeight: 500, textWrap: "pretty" }}>{c.title}</div>
                        <div style={{ display: "flex", gap: 12, alignItems: "center", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", flexWrap: "wrap" }}>
                          <span>{c.project}</span>
                          <span style={{ display: "inline-flex", gap: 4, alignItems: "center" }}><Icon name="Image" size={12} />{c.captures}</span>
                          <span style={{ display: "inline-flex", gap: 4, alignItems: "center" }}><Icon name="RefreshCw" size={12} />{c.attempts}</span>
                          <span style={{ color: circling ? "var(--warn)" : undefined }}>{c.tokens}k</span>
                          <span style={{ marginLeft: "auto" }}>{c.review}</span>
                        </div>
                        {circling && c.status !== "verified" && <Badge tone="warn" dot>Going in circles?</Badge>}
                      </div>
                    );
                  })}
                  {!list.length && <div style={{ ...kitMono, color: "var(--text-faint)", padding: "8px 2px" }}>Empty</div>}
                </div>
              </div>
            );
          })}
        </div>
      </main>
    </>
  );
}

function RoundsScreen({ go, toast }) {
  const { Card, Badge, Button, StatReadout } = DS;
  const R = window.SMFeatures.rounds;
  const file = R.list[R.list.length - 1].file;
  let live = {};
  try { live = JSON.parse(localStorage.getItem("sm-cl-" + file) || "{}"); } catch (e) {}
  const rounds = R.list.map((r) => (r.live ? { ...r, results: Object.fromEntries(R.steps.map((s) => [s.id, live[s.id] && live[s.id].state])) } : r));
  const [sel, setSel] = React.useState(rounds.length - 1);
  const cur = rounds[sel], prev = rounds[sel - 1];
  const count = (r, st) => R.steps.filter((s) => r.results[s.id] === st).length;
  const carried = prev ? R.steps.filter((s) => prev.results[s.id] === "fail") : [];
  const dot = (st) => ({ width: 14, height: 14, display: "inline-block", background: st === "pass" ? "var(--phosphor)" : st === "fail" ? "var(--danger)" : "transparent", border: st ? "none" : "2px dashed var(--border-default)", boxSizing: "border-box" });
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Rounds", R.ticket]} actions={<Button size="sm" icon={<Icon name="ListChecks" />} onClick={() => go("checklist")}>Open current round</Button>} />
      <main style={{ flex: 1, minHeight: 0, overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 20 }}>
        <div>
          <div style={kitMono}>{R.ticket} · {rounds.length} rounds</div>
          <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, textTransform: "uppercase", color: "var(--phosphor)" }}>{R.title}</h1>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(200px,1fr))", gap: 14 }}>
          {rounds.map((r, i) => {
            const p = count(r, "pass"), f = count(r, "fail"), n = R.steps.length;
            return (
              <button key={r.n} onClick={() => setSel(i)} style={{ all: "unset", cursor: "pointer", border: "2px solid " + (i === sel ? "var(--phosphor)" : "var(--border-default)"), padding: "12px 14px", display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ fontFamily: "var(--font-display)", fontSize: 26, lineHeight: 1, color: "var(--phosphor)" }}>ROUND {r.n}</span>
                  {r.live && <span style={{ marginLeft: "auto" }}><Badge tone="accent" dot>Live</Badge></span>}
                </div>
                <div style={{ display: "flex", height: 10, border: "1px solid var(--border-soft)" }}>
                  <span style={{ width: (p / n) * 100 + "%", background: "var(--phosphor)" }}></span>
                  <span style={{ width: (f / n) * 100 + "%", background: "var(--danger)" }}></span>
                </div>
                <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-muted)" }}>{r.date} · {p} pass · {f} fail · {n - p - f} unmarked</div>
              </button>
            );
          })}
        </div>
        <Card label="Step history" labelRight={<span style={{ display: "flex", gap: 10, alignItems: "center" }}><span style={{ width: 10, height: 10, background: "var(--phosphor)" }}></span>pass<span style={{ width: 10, height: 10, background: "var(--danger)" }}></span>fail<span style={{ width: 10, height: 10, border: "2px dashed var(--border-default)", boxSizing: "border-box" }}></span>not marked</span>} padded={false}>
          <div style={{ overflowX: "auto" }}>
            <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
              <thead><tr>
                <th style={{ textAlign: "left", padding: "8px 14px", ...kitMono, fontWeight: 500, borderBottom: "2px solid var(--border-default)" }}>Step</th>
                {rounds.map((r, i) => <th key={r.n} style={{ padding: "8px 10px", ...kitMono, fontWeight: 500, color: i === sel ? "var(--phosphor)" : "var(--text-label)", borderBottom: "2px solid var(--border-default)", width: 70 }}>{r.n}</th>)}
              </tr></thead>
              <tbody>
                {R.steps.map((s) => (
                  <tr key={s.id}>
                    <td style={{ padding: "8px 14px", borderBottom: "1px solid var(--border-hair)" }}><span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", marginRight: 10 }}>{s.id}</span>{s.title}</td>
                    {rounds.map((r, i) => <td key={r.n} style={{ textAlign: "center", borderBottom: "1px solid var(--border-hair)", background: i === sel ? "var(--surface-hover)" : "transparent" }}><span style={dot(r.results[s.id])}></span></td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))", gap: 16 }}>
          <Card label={"Round " + cur.n} titleBlock={{ left: cur.file, right: cur.date }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ fontSize: 13.5, textWrap: "pretty" }}>{cur.note}</div>
              <div style={{ display: "flex", gap: 24 }}>
                <StatReadout label="Pass" value={count(cur, "pass")} />
                <StatReadout label="Fail" value={count(cur, "fail")} deltaTone="danger" />
              </div>
            </div>
          </Card>
          <Card label={prev ? "Carried over from round " + prev.n : "Carried over"}>
            {!carried.length ? <span style={{ fontSize: 13, color: "var(--text-faint)" }}>Nothing failed in the previous round.</span> : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {carried.map((s) => {
                  const now = cur.results[s.id];
                  return (
                    <div key={s.id} style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 13 }}>
                      <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", width: 24 }}>{s.id}</span>
                      <span style={{ flex: 1 }}>{s.title}</span>
                      <Badge tone={now === "pass" ? "ok" : now === "fail" ? "danger" : "neutral"}>{now === "pass" ? "Now passes" : now === "fail" ? "Still fails" : "Not re-run"}</Badge>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      </main>
    </>
  );
}

function NotesScreen({ go, toast }) {
  const { Badge, Button, Select } = DS;
  const F = window.SMFeatures;
  const [notes, setNotes] = React.useState(() => { try { return JSON.parse(localStorage.getItem("sm-notes")) || F.notes; } catch (e) { return F.notes; } });
  const [proj, setProj] = React.useState("simplex_mind");
  const [draft, setDraft] = React.useState("");
  const save = (n) => { setNotes(n); localStorage.setItem("sm-notes", JSON.stringify(n)); };
  const projects = ["simplex_mind", ...window.SMData.projects.map((p) => p.name)];
  const list = notes.filter((n) => n.project === proj).sort((a, b) => (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0));
  const add = () => {
    if (!draft.trim()) return;
    const d = new Date(); const time = d.toLocaleString("en-US", { month: "short", day: "numeric" }) + " · " + d.toTimeString().slice(0, 5);
    save([{ id: "n" + Date.now(), project: proj, text: draft.trim(), time, pinned: false }, ...notes]); setDraft("");
  };
  const toIssue = (n) => { window.SMPendingIssue = { title: n.text.split(/[.!?]/)[0].slice(0, 80), actual: n.text }; save(notes.map((x) => (x.id === n.id ? { ...x, promoted: "issue" } : x))); go("review"); };
  const toMemory = (n) => { save(notes.map((x) => (x.id === n.id ? { ...x, promoted: "memory" } : x))); toast("Written to " + proj + " memory"); };
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Notes", proj]} actions={null} />
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "220px minmax(0,1fr)" }}>
        <div style={{ borderRight: "1px solid var(--border-soft)", overflow: "auto", paddingTop: 8 }}>
          <div style={{ ...kitMono, padding: "8px 16px" }}>Projects</div>
          {projects.map((p) => {
            const n = notes.filter((x) => x.project === p).length;
            return (
              <div key={p} onClick={() => setProj(p)} style={{ display: "flex", alignItems: "center", padding: "8px 16px", cursor: "pointer", fontSize: 13, borderLeft: "3px solid " + (p === proj ? "var(--accent)" : "transparent"), background: p === proj ? "var(--surface-hover)" : "transparent", color: p === proj ? "var(--text-bright)" : "var(--text-body)" }}>
                <span style={{ flex: 1 }}>{p}</span><span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{n}</span>
              </div>
            );
          })}
        </div>
        <main style={{ overflow: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 14, maxWidth: 820 }}>
          <div style={{ border: "2px solid var(--border-default)", background: "var(--surface-sunken)" }}>
            <textarea value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) add(); }} placeholder={"Jot something about " + proj + "…"} style={{ width: "100%", boxSizing: "border-box", minHeight: 80, resize: "vertical", padding: "12px 14px", background: "transparent", border: 0, outline: "none", fontFamily: "var(--font-mono)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)" }}></textarea>
            <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 10px", borderTop: "1px solid var(--border-soft)" }}>
              <span style={{ ...kitMono, color: "var(--text-faint)" }}>⌘↵ to save</span>
              <span style={{ marginLeft: "auto" }}><Button size="sm" onClick={add}>Save note</Button></span>
            </div>
          </div>
          {list.map((n) => (
            <div key={n.id} style={{ border: "2px solid " + (n.pinned ? "var(--phosphor)" : "var(--border-hair)"), padding: "12px 14px", display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{n.time}</span>
                {n.pinned && <Badge tone="accent">Pinned</Badge>}
                {n.promoted && <Badge tone="ok" dot>→ {n.promoted}</Badge>}
                <span style={{ marginLeft: "auto", display: "flex", gap: 4 }}>
                  <button aria-label={n.pinned ? "Unpin" : "Pin"} onClick={() => save(notes.map((x) => (x.id === n.id ? { ...x, pinned: !x.pinned } : x)))} style={{ all: "unset", cursor: "pointer", color: n.pinned ? "var(--phosphor)" : "var(--text-faint)", display: "grid" }}><Icon name={n.pinned ? "PinOff" : "Pin"} size={14} /></button>
                  <button aria-label="Delete" onClick={() => save(notes.filter((x) => x.id !== n.id))} style={{ all: "unset", cursor: "pointer", color: "var(--text-faint)", display: "grid" }}><Icon name="Trash2" size={14} /></button>
                </span>
              </div>
              <div style={{ fontSize: 13.5, textWrap: "pretty", whiteSpace: "pre-wrap" }}>{n.text}</div>
              <div style={{ display: "flex", gap: 8 }}>
                <Button size="sm" variant="secondary" icon={<Icon name="MessageSquareWarning" />} onClick={() => toIssue(n)}>Make issue</Button>
                <Button size="sm" variant="ghost" icon={<Icon name="Brain" />} onClick={() => toMemory(n)}>Save to memory</Button>
              </div>
            </div>
          ))}
          {!list.length && <div style={{ ...kitMono, color: "var(--text-faint)" }}>No notes for {proj} yet</div>}
        </main>
      </div>
    </>
  );
}
Object.assign(window, { BoardScreen, RoundsScreen, NotesScreen, boardCols });
