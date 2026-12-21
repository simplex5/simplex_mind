function MemoryScreen({ toast }) {
  const { Card, Badge, Button, Tag, Input, Select, Checkbox, Switch, Radio, Dialog, Tabs } = DS;
  const [items, setItems] = React.useState(window.SMData.memory);
  const [q, setQ] = React.useState("");
  const [scope, setScope] = React.useState("All scopes");
  const [filters, setFilters] = React.useState(["convention", "incident"]);
  const [sel, setSel] = React.useState(items[0].id);
  const [open, setOpen] = React.useState(false);
  const [draft, setDraft] = React.useState({ title: "", body: "", kind: "convention", global: false });
  const [rev, setRev] = React.useState(window.SMFeatures.memoryReview);
  const [view, setView] = React.useState("all");
  const [editing, setEditing] = React.useState(null);
  const needs = (m) => rev[m.id] === false;
  const needCount = items.filter(needs).length;
  const kinds = ["convention", "incident", "preference", "fact"];
  const shown = items.filter((m) => (view === "all" || needs(m)) && (scope === "All scopes" || m.scope === scope) && (!filters.length || filters.includes(m.kind)) && (m.title + m.body).toLowerCase().includes(q.toLowerCase()));
  const cur = items.find((m) => m.id === sel) || shown[0];
  const save = () => {
    const id = "M-" + (129 + items.length - 5);
    setItems([{ id, scope: draft.global ? "global" : "orbit-api", kind: draft.kind, title: draft.title || "Untitled note", body: draft.body, source: "manual", updated: "now", tags: [] }, ...items]);
    setSel(id); setOpen(false); setDraft({ title: "", body: "", kind: "convention", global: false });
    toast(id + " written to memory");
  };
  return (
    <>
      <TopBar crumbs={["simplex_mind", "Memory"]} actions={<Button size="sm" icon={<Icon name="Plus" />} onClick={() => setOpen(true)}>New entry</Button>} />
      <div style={{ padding: "14px 20px", display: "flex", gap: 14, alignItems: "flex-end", flexWrap: "wrap", borderBottom: "1px solid var(--border-soft)" }}>
        <div style={{ width: 280 }}><Input label="Search" placeholder="jwt, backpressure…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <div style={{ width: 180 }}><Select label="Scope" value={scope} onChange={(e) => setScope(e.target.value)} options={["All scopes", "global", "orbit-api", "ground-ui", "telemetry-pipe", "infra"]} /></div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", paddingBottom: 6 }}>
          {filters.map((f) => <Tag key={f} onRemove={() => setFilters(filters.filter((x) => x !== f))}>{f}</Tag>)}
          {kinds.filter((k) => !filters.includes(k)).map((k) => <button key={k} onClick={() => setFilters([...filters, k])} style={{ all: "unset", cursor: "pointer", ...kitMono, fontSize: 10, color: "var(--text-faint)", padding: "3px 6px" }}>+ {k}</button>)}
        </div>
      </div>
      <div style={{ padding: "10px 20px 0" }}><Tabs value={view} onChange={setView} tabs={[{ value: "all", label: "All entries", count: items.length }, { value: "review", label: "Needs review", count: needCount }]} /></div>
      <div style={{ flex: 1, minHeight: 0, display: "grid", gridTemplateColumns: "minmax(0,1fr) minmax(0,1.1fr)" }}>
        <div style={{ overflow: "auto", borderRight: "1px solid var(--border-soft)" }}>
          <div style={{ ...kitMono, padding: "12px 20px" }}>{shown.length} entries</div>
          {shown.map((m) => (
            <div key={m.id} onClick={() => setSel(m.id)} style={{ padding: "12px 20px", cursor: "pointer", borderLeft: "3px solid " + (cur && cur.id === m.id ? "var(--accent)" : "transparent"), background: cur && cur.id === m.id ? "var(--surface-hover)" : "transparent", borderTop: "1px solid var(--border-hair)" }}>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}><span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{m.id}</span><Badge>{m.kind}</Badge>{needs(m) && <Badge tone="warn" dot>Review</Badge>}<span style={{ marginLeft: "auto", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{m.scope}</span></div>
              <div style={{ fontWeight: 500, marginTop: 6 }}>{m.title}</div>
              <div style={{ fontSize: 13, color: "var(--text-muted)", marginTop: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{m.body}</div>
            </div>
          ))}
        </div>
        <div style={{ overflow: "auto", padding: 24, backgroundImage: "var(--bg-dots)", backgroundSize: "var(--bg-dots-size)" }}>
          {cur && (
            <Card label={cur.id + " · " + cur.kind} labelRight={<Badge tone={cur.tags.includes("open") ? "warn" : "ok"} dot>{cur.tags.includes("open") ? "Open" : "Active"}</Badge>} titleBlock={{ left: "SRC " + cur.source + " · " + cur.scope, right: "UPDATED " + cur.updated }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <h2 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "var(--text-xl)", lineHeight: "var(--leading-tight)", letterSpacing: "var(--tracking-display)" }}>{cur.title}</h2>
                {needs(cur) && editing !== cur.id && <div style={{ border: "2px dashed var(--warn)", padding: "10px 12px", display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ fontSize: 13.5 }}>Claude saved this in <span style={{ fontFamily: "var(--font-mono)", color: "var(--phosphor)" }}>{cur.source}</span>. It goes into every new {cur.scope} session. Is it right?</div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <Button size="sm" icon={<Icon name="Check" />} onClick={() => { setRev({ ...rev, [cur.id]: true }); toast(cur.id + " confirmed"); }}>Correct</Button>
                    <Button size="sm" variant="secondary" icon={<Icon name="Pencil" />} onClick={() => setEditing(cur.id)}>Fix it</Button>
                    <Button size="sm" variant="danger" icon={<Icon name="Trash2" />} onClick={() => { setItems(items.filter((x) => x.id !== cur.id)); toast(cur.id + " deleted · won't be used again", "warn"); }}>Wrong, delete</Button>
                  </div>
                </div>}
                {editing === cur.id ? <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <textarea defaultValue={cur.body} id="sm-mem-edit" style={{ width: "100%", boxSizing: "border-box", minHeight: 100, resize: "vertical", padding: "8px 12px", background: "var(--surface-sunken)", border: "2px solid var(--border-default)", fontFamily: "var(--font-mono)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none" }}></textarea>
                  <div style={{ display: "flex", gap: 8 }}>
                    <Button size="sm" onClick={() => { const v = document.getElementById("sm-mem-edit").value; setItems(items.map((x) => (x.id === cur.id ? { ...x, body: v, updated: "now" } : x))); setRev({ ...rev, [cur.id]: true }); setEditing(null); toast(cur.id + " corrected"); }}>Save correction</Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                  </div>
                </div> : <p style={{ margin: 0, textWrap: "pretty" }}>{cur.body}</p>}
                <div style={{ display: "flex", gap: 6 }}>{cur.tags.map((t) => <Tag key={t}>{t}</Tag>)}</div>
                <div style={{ display: "flex", gap: 10, borderTop: "1px solid var(--border-hair)", paddingTop: 14 }}>
                  <Button size="sm" variant="secondary" icon={<Icon name="Send" />} onClick={() => toast("Injected into S-0142 context")}>Inject into session</Button>
                  <Button size="sm" variant="ghost" icon={<Icon name="Trash2" />} onClick={() => { setItems(items.filter((x) => x.id !== cur.id)); toast(cur.id + " archived", "warn"); }}>Archive</Button>
                </div>
              </div>
            </Card>
          )}
        </div>
      </div>
      <Dialog open={open} title="New memory entry" onClose={() => setOpen(false)} footer={<><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button onClick={save}>Write entry</Button></>}>
        <div style={{ display: "flex", flexDirection: "column", gap: 14, width: 420 }}>
          <Input label="Title" placeholder="JWT exp is in seconds" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
          <Input label="Note" placeholder="What should the agent remember?" value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
          <div style={{ display: "flex", gap: 16 }}>{kinds.map((k) => <Radio key={k} name="kind" label={k} checked={draft.kind === k} onChange={() => setDraft({ ...draft, kind: k })} />)}</div>
          <Switch label="Global — share across all projects" checked={draft.global} onChange={(e) => setDraft({ ...draft, global: e.target.checked })} />
          <Checkbox label="Pin to every new session" defaultChecked />
        </div>
      </Dialog>
    </>
  );
}
window.MemoryScreen = MemoryScreen;
