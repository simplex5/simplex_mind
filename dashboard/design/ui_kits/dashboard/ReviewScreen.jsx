function useWidth() {
  const [w, setW] = React.useState(window.innerWidth);
  React.useEffect(() => { const f = () => setW(window.innerWidth); window.addEventListener("resize", f); return () => window.removeEventListener("resize", f); }, []);
  return w;
}

const sevTone = { blocker: "danger", major: "warn", minor: "neutral", polish: "neutral" };
const issueTone = { open: "accent", sent: "purple", fixed: "info", verified: "ok", "won't fix": "neutral" };
const issueDefaults = { repro: [], console: [], network: [], history: [], tokens: 0 };

function Shot({ cap, pins = [], onAddPin, activePin, onPin, compact }) {
  if (!cap) return null;
  const click = onAddPin ? (e) => { const r = e.currentTarget.getBoundingClientRect(); onAddPin(((e.clientX - r.left) / r.width) * 100, ((e.clientY - r.top) / r.height) * 100); } : undefined;
  return (
    <div onClick={click} style={{ position: "relative", aspectRatio: `${cap.w} / ${cap.h}`, background: "var(--paper-2)", backgroundImage: cap.src ? "none" : "var(--bg-grid-fine)", border: compact ? 0 : "2px solid var(--border-default)", borderBottom: compact ? "1px solid var(--border-soft)" : undefined, cursor: onAddPin ? "crosshair" : "default", overflow: "hidden" }}>
      {cap.src
        ? <img src={cap.src} alt={cap.name} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block", background: "var(--paper-0)" }} />
        : <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", textAlign: "center", padding: 12 }}><div style={{ fontFamily: "var(--font-mono)", fontSize: compact ? 10 : 11, letterSpacing: "0.06em", color: "var(--text-faint)", lineHeight: 1.6 }}>SCREENSHOT PLACEHOLDER<br />{cap.w} × {cap.h}</div></div>}
      {pins.map((p, i) => (
        <button key={i} onClick={(e) => { e.stopPropagation(); onPin && onPin(i); }} style={{ all: "unset", position: "absolute", left: p.x + "%", top: p.y + "%", transform: "translate(-50%,-50%)", width: compact ? 16 : 22, height: compact ? 16 : 22, borderRadius: "50%", background: activePin === i ? "var(--accent)" : "var(--ink-1)", color: "var(--paper-1)", boxShadow: "0 0 0 2px var(--paper-0), 0 0 0 3.5px " + (activePin === i ? "var(--accent)" : "var(--ink-1)"), fontFamily: "var(--font-mono)", fontSize: compact ? 9 : 11, fontWeight: 600, display: "grid", placeItems: "center", cursor: "pointer" }}>{i + 1}</button>
      ))}
    </div>
  );
}

function ReviewScreen({ tab: routeTab, go, toast }) {
  const { Button, Tabs, StatReadout } = DS;
  const R = window.SMReview;
  const w = useWidth();
  const [tab, setTab] = React.useState(routeTab || "issues");
  React.useEffect(() => { setTab(routeTab || "issues"); }, [routeTab]);
  const F = window.SMFeatures;
  const [issues, setIssues] = React.useState(() => R.issues.map((i) => ({ ...issueDefaults, ...i, ...(F.issueExtras[i.id] || {}) })));
  const [captures, setCaptures] = React.useState([...F.afterCaptures, ...R.captures]);
  const [batch, setBatch] = React.useState(false);
  const [cl, setCl] = React.useState(null);
  const [marks, setMarks] = React.useState({});
  const loadCl = React.useCallback((name, raw) => {
    setCl({ name, raw, doc: window.parseChecklist(raw) });
    try { setMarks(JSON.parse(localStorage.getItem("sm-cl-" + name) || "{}")); } catch (e) { setMarks({}); }
  }, []);
  React.useEffect(() => { fetch(R.checklistFile).then((r) => r.text()).then((t) => loadCl(R.checklistFile.split("/").pop(), t)).catch(() => {}); }, [loadCl]);
  const setMark = (id, patch) => setMarks((m) => { const n = { ...m, [id]: { ...(m[id] || {}), ...patch } }; if (cl) localStorage.setItem("sm-cl-" + cl.name, JSON.stringify(n)); return n; });
  const [sel, setSel] = React.useState("I-01");
  const toView = { issues: "review", checklist: "checklist", verify: "verify", captures: "captures", docs: "docs" };
  const pickTab = (t) => { setTab(t); go(toView[t]); };

  const addCapture = React.useCallback((src, name, w, h) => {
    const now = new Date().toTimeString().slice(0, 5);
    setCaptures((c) => [{ id: "c" + Date.now() + Math.random(), name, w, h, time: now, issue: null, src }, ...c]);
    toast("Capture added to inbox");
  }, [toast]);
  React.useEffect(() => {
    const take = (files) => files.filter((f) => f.type.startsWith("image/")).forEach((f) => {
      const src = URL.createObjectURL(f); const img = new Image();
      img.onload = () => addCapture(src, f.name && f.name !== "image.png" ? f.name : "Pasted " + new Date().toTimeString().slice(0, 8) + ".png", img.naturalWidth, img.naturalHeight);
      img.src = src;
    });
    const onPaste = (e) => take([...(e.clipboardData ? e.clipboardData.files : [])]);
    const onOver = (e) => e.preventDefault();
    const onDrop = (e) => { e.preventDefault(); take([...(e.dataTransfer ? e.dataTransfer.files : [])]); };
    window.addEventListener("paste", onPaste); window.addEventListener("dragover", onOver); window.addEventListener("drop", onDrop);
    return () => { window.removeEventListener("paste", onPaste); window.removeEventListener("dragover", onOver); window.removeEventListener("drop", onDrop); };
  }, [addCapture]);

  const newIssue = (patch = {}) => {
    const id = "I-" + String(issues.length + 1).padStart(2, "0");
    setIssues((l) => [...l, { id, title: "", severity: "minor", area: "Other", status: "open", expected: "", actual: "", capture: null, pins: [], docs: [], sent: null, ...issueDefaults, ...patch }]);
    setSel(id); pickTab("issues");
    return id;
  };
  React.useEffect(() => { const p = window.SMPendingIssue; if (p) { window.SMPendingIssue = null; newIssue(p); toast("Issue created from note", "info"); } }, []);
  const sendBatch = (ids, tpl) => {
    setIssues((l) => l.map((i) => (ids.includes(i.id) ? { ...i, status: "sent", sent: "S-0144" } : i)));
    setBatch(false);
    toast(ids.length + " issues sent in order · " + F.templates.find((t) => t.id === tpl).name + " · S-0144");
  };

  const openCount = issues.filter((i) => i.status === "open").length;
  const clItems = cl ? cl.doc.items : [];
  const done = clItems.filter((i) => marks[i.id] && marks[i.id].state).length;
  const inbox = captures.filter((c) => !c.issue).length;
  const retest = issues.filter((i) => i.status === "fixed").length;
  const shared = { issues, setIssues, captures, setCaptures, cl, marks, setMark, loadCl, sel, setSel, newIssue, w, toast, docs: R.docs, review: R.review, pickTab, go };

  return (
    <>
      <TopBar crumbs={["simplex_mind", "Review", R.review.id]} actions={<>
        <Button size="sm" variant="secondary" icon={<Icon name="Plus" />} onClick={() => newIssue()}>New issue</Button>
        <Button size="sm" icon={<Icon name="Send" />} onClick={() => setBatch(true)}>Send open to Claude</Button>
      </>} />
      <div style={{ padding: "18px 20px 0", display: "flex", flexWrap: "wrap", gap: "16px 32px", alignItems: "flex-end" }}>
        <div style={{ minWidth: 0 }}>
          <div style={kitMono}>{R.review.id} · {R.review.project} · {R.review.branch} @ {R.review.commit}</div>
          <h1 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)" }}>{R.review.title}</h1>
        </div>
        <div style={{ display: "flex", gap: 28, marginLeft: "auto" }}>
          <StatReadout label="Open issues" value={openCount} />
          <StatReadout label="Checklist" value={done + "/" + clItems.length} />
          <StatReadout label="Re-test" value={retest} />
          <StatReadout label="Inbox" value={inbox} unit="new" />
        </div>
      </div>
      <div style={{ padding: "14px 20px 0" }}>
        <div style={{ overflowX: "auto", overflowY: "hidden", paddingBottom: 2, scrollbarWidth: "none" }}>
          <Tabs style={{ minWidth: "max-content" }} value={tab} onChange={pickTab} tabs={[{ value: "issues", label: "Issues", count: issues.length }, { value: "checklist", label: "Checklist", count: clItems.length }, { value: "verify", label: "Verify", count: retest }, { value: "captures", label: "Captures", count: captures.length }, { value: "docs", label: "Docs", count: R.docs.length }]} />
        </div>
      </div>
      <main style={{ flex: 1, minHeight: 0, overflow: "auto" }}>
        {tab === "issues" && <ReviewIssues {...shared} />}
        {tab === "checklist" && <ReviewChecklist {...shared} />}
        {tab === "verify" && <ReviewVerify {...shared} />}
        {tab === "captures" && <ReviewCaptures {...shared} />}
        {tab === "docs" && <ReviewDocs {...shared} />}
      </main>
      <BatchSendDialog open={batch} onClose={() => setBatch(false)} issues={issues} onSend={sendBatch} />
    </>
  );
}

Object.assign(window, { ReviewScreen, Shot, sevTone, issueTone, issueDefaults });
