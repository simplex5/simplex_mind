function ReviewCaptures({ captures, setCaptures, issues, setIssues, setSel, newIssue, pickTab }) {
  const { Card, Badge, Select } = DS;
  const [show, setShow] = React.useState("All");
  const list = show === "Unassigned" ? captures.filter((c) => !c.issue) : captures;
  const assign = (c, v) => {
    if (v === "__new") { const id = newIssue({ capture: c.id }); setCaptures((cs) => cs.map((x) => (x.id === c.id ? { ...x, issue: id } : x))); return; }
    setCaptures((cs) => cs.map((x) => (x.id === c.id ? { ...x, issue: v || null } : x)));
    if (v) setIssues((l) => l.map((i) => (i.id === v && !i.capture ? { ...i, capture: c.id } : i)));
  };
  return (
    <div style={{ padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap", border: "2px dashed var(--border-default)", padding: "14px 16px", background: "var(--surface-card)" }}>
        <Icon name="ImagePlus" size={20} />
        <div style={{ flex: "1 1 240px" }}>
          <div style={{ fontWeight: 500 }}>Paste (⌘V) or drop screenshots anywhere on this page</div>
          <div style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>New OS screenshots land here unassigned. Attach them to an issue or start a new one.</div>
        </div>
        <Badge tone="ok" dot>Watching ~/Desktop/Screenshots</Badge>
        <div style={{ width: 150 }}><Select value={show} onChange={(e) => setShow(e.target.value)} options={["All", "Unassigned"]} /></div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(220px,1fr))", gap: 20 }}>
        {list.map((c) => {
          const iss = c.issue && issues.find((i) => i.id === c.issue);
          return (
            <Card key={c.id} padded={false} quiet={!c.issue}>
              <div onClick={() => iss && (setSel(iss.id), pickTab("issues"))} style={{ cursor: iss ? "pointer" : "default" }}><Shot cap={c} pins={iss && iss.capture === c.id ? iss.pins : []} compact /></div>
              <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1, minWidth: 0 }} title={c.name}>{c.name}</span>
                  {!c.issue && <Badge tone="accent">New</Badge>}
                </div>
                <Select value={c.issue || ""} onChange={(e) => assign(c, e.target.value)} options={[{ value: "", label: "Unassigned" }, ...issues.map((i) => ({ value: i.id, label: i.id + " · " + (i.title || "Untitled") })), { value: "__new", label: "+ New issue from this" }]} />
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}

function ReviewDocs({ docs, issues, setIssues, sel, w, toast }) {
  const { Card, Input, Button, Badge } = DS;
  const [q, setQ] = React.useState("");
  const [cur, setCur] = React.useState(docs[0].id);
  const groups = ["Specs", "Notes", "Records", "Session logs"];
  const hits = docs.filter((d) => (d.title + d.path + JSON.stringify(d.blocks)).toLowerCase().includes(q.toLowerCase()));
  const doc = docs.find((d) => d.id === cur);
  const issue = issues.find((i) => i.id === sel);
  const attached = issue && issue.docs.includes(doc.id);
  const mid = w >= 1100;
  return (
    <div style={{ display: "grid", gridTemplateColumns: mid ? "280px minmax(0,1fr)" : "minmax(0,1fr)", minHeight: "100%" }}>
      <div style={{ borderRight: mid ? "1px solid var(--border-soft)" : 0, borderBottom: mid ? 0 : "1px solid var(--border-soft)", padding: "16px 0", maxHeight: mid ? "none" : 260, overflow: "auto" }}>
        <div style={{ padding: "0 16px 6px" }}><Input placeholder="Search docs, notes, records…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        {groups.map((g) => {
          const items = hits.filter((d) => d.group === g);
          if (!items.length) return null;
          return (
            <div key={g}>
              <div style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)", padding: "14px 16px 6px" }}>{g}</div>
              {items.map((d) => (
                <div key={d.id} onClick={() => setCur(d.id)} style={{ padding: "7px 16px", cursor: "pointer", borderLeft: "3px solid " + (d.id === cur ? "var(--accent)" : "transparent"), background: d.id === cur ? "var(--surface-hover)" : "transparent" }}>
                  <div style={{ fontSize: 13.5, fontWeight: d.id === cur ? 500 : 400 }}>{d.title}</div>
                  <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{d.path}</div>
                </div>
              ))}
            </div>
          );
        })}
      </div>
      <div style={{ padding: 24, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
        <Card label={doc.path} labelRight={<span>Updated {doc.updated}</span>} titleBlock={{ left: doc.group.toUpperCase(), right: issue ? (attached ? "ATTACHED TO " + issue.id : "NOT ATTACHED") : "—" }} style={{ maxWidth: 720 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h2 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)" }}>{doc.title}</h2>
            {doc.blocks.map((b, i) => b.h ? <div key={i} style={{ ...kitMono, marginTop: 6 }}>{b.h}</div> : b.p ? <p key={i} style={{ margin: 0, textWrap: "pretty", maxWidth: "62ch" }}>{b.p}</p> : <ul key={i} style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>{b.li.map((t, j) => <li key={j}>{t}</li>)}</ul>)}
            <div style={{ display: "flex", gap: 10, borderTop: "1px solid var(--border-hair)", paddingTop: 14, flexWrap: "wrap" }}>
              {issue && <Button size="sm" variant={attached ? "ghost" : "secondary"} icon={<Icon name={attached ? "Check" : "Paperclip"} />} onClick={() => { if (attached) return; setIssues((l) => l.map((i) => (i.id === issue.id ? { ...i, docs: [...i.docs, doc.id] } : i))); toast(doc.path + " attached to " + issue.id); }}>{attached ? "Attached to " + issue.id : "Attach to " + issue.id}</Button>}
              <Button size="sm" variant="ghost" icon={<Icon name="ExternalLink" />} onClick={() => toast("Opening " + doc.path, "info")}>Open in editor</Button>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
Object.assign(window, { ReviewCaptures, ReviewDocs });
