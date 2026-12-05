function CompareView({ before, after }) {
  const { Button } = DS;
  const [mode, setMode] = React.useState("side");
  const [pos, setPos] = React.useState(50);
  const ratio = before ? before.w + " / " + before.h : "16 / 10";
  const layer = (cap, label, tint) => (
    <div style={{ position: "absolute", inset: 0, background: tint, backgroundImage: cap && cap.src ? "none" : "var(--bg-grid-fine)" }}>
      {cap && cap.src && <img src={cap.src} alt={cap.name} style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }} />}
      {!(cap && cap.src) && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)", letterSpacing: "0.06em", textAlign: "center", lineHeight: 1.6 }}>{cap ? "SCREENSHOT PLACEHOLDER" : "NO AFTER SCREENSHOT YET"}<br />{cap ? cap.time + " · " + cap.w + " × " + cap.h : "PASTE ⌘V OR PICK ONE BELOW"}</div>}
      <span style={{ position: "absolute", top: 8, left: label === "BEFORE" ? 8 : "auto", right: label === "AFTER" ? 8 : "auto", fontFamily: "var(--font-display)", fontSize: 20, lineHeight: 1, padding: "2px 8px", background: label === "AFTER" ? "var(--phosphor)" : "var(--purple)", color: label === "AFTER" ? "var(--void)" : "var(--grey-bright)" }}>{label}</span>
    </div>
  );
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", gap: 8 }}>
        <Button size="sm" variant={mode === "side" ? "primary" : "ghost"} icon={<Icon name="Columns2" />} onClick={() => setMode("side")}>Side by side</Button>
        <Button size="sm" variant={mode === "slider" ? "primary" : "ghost"} icon={<Icon name="SquareSplitHorizontal" />} onClick={() => setMode("slider")}>Slider</Button>
      </div>
      {mode === "side" ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))", gap: 12 }}>
          {[[before, "BEFORE", "var(--paper-2)"], [after, "AFTER", "var(--paper-0)"]].map(([c, l, t]) => (
            <div key={l} style={{ position: "relative", aspectRatio: ratio, border: "2px solid " + (l === "AFTER" ? "var(--phosphor)" : "var(--border-default)"), overflow: "hidden" }}>{layer(c, l, t)}</div>
          ))}
        </div>
      ) : (
        <div style={{ position: "relative", aspectRatio: ratio, border: "2px solid var(--border-default)", overflow: "hidden", userSelect: "none" }}>
          {layer(before, "BEFORE", "var(--paper-2)")}
          <div style={{ position: "absolute", inset: 0, clipPath: `inset(0 0 0 ${pos}%)` }}>{layer(after, "AFTER", "var(--paper-0)")}</div>
          <div style={{ position: "absolute", top: 0, bottom: 0, left: pos + "%", width: 0, borderLeft: "2px solid var(--phosphor)", pointerEvents: "none" }}></div>
          <input type="range" min="0" max="100" value={pos} onChange={(e) => setPos(+e.target.value)} aria-label="Compare position" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0, cursor: "ew-resize", margin: 0 }} />
        </div>
      )}
    </div>
  );
}

function ReviewVerify({ issues, setIssues, captures, cl, marks, setMark, setSel, pickTab, w, toast }) {
  const { Card, Badge, Button, Select, Input } = DS;
  const queue = issues.filter((i) => i.status === "fixed");
  const failedSteps = cl ? cl.doc.items.filter((it) => marks[it.id] && marks[it.id].state === "fail") : [];
  const [cur, setCur] = React.useState(queue[0] ? queue[0].id : null);
  const [why, setWhy] = React.useState("");
  const issue = issues.find((i) => i.id === cur && i.status === "fixed") || queue[0];
  const before = issue && captures.find((c) => c.id === issue.capture);
  const afterId = issue && issue.verify && issue.verify.after;
  const after = afterId && captures.find((c) => c.id === afterId);
  const lastFix = issue && (issue.history || []).slice(-1)[0];
  const update = (patch) => setIssues((l) => l.map((i) => (i.id === issue.id ? { ...i, ...patch } : i)));
  const verified = () => { update({ status: "verified" }); toast(issue.id + " verified"); setWhy(""); };
  const reopen = () => {
    const t = new Date().toTimeString().slice(0, 5);
    update({ status: "open", sent: null, actual: why ? why + "\n\n(Previous: " + issue.actual + ")" : issue.actual, history: [...(issue.history || []), { session: "manual", when: "Today · " + t, summary: "Re-test failed" + (why ? ": " + why : "."), files: [], tokens: 0, result: "still broken" }] });
    toast(issue.id + " reopened", "warn"); setWhy("");
  };
  const mid = w >= 1100;

  return (
    <div style={{ display: "grid", gridTemplateColumns: mid ? "280px minmax(0,1fr)" : "minmax(0,1fr)", minHeight: "100%" }}>
      <div style={{ borderRight: mid ? "1px solid var(--border-soft)" : 0, borderBottom: mid ? 0 : "1px solid var(--border-soft)", overflow: "auto", maxHeight: mid ? "none" : 260 }}>
        <div style={{ ...kitMono, padding: "14px 16px 8px" }}>Fixed · waiting for you · {queue.length}</div>
        {!queue.length && <div style={{ padding: "0 16px 12px", fontSize: 13, color: "var(--text-faint)" }}>Nothing to re-test. Issues land here when Claude marks them fixed.</div>}
        {queue.map((i) => (
          <div key={i.id} onClick={() => { setCur(i.id); setWhy(""); }} style={{ padding: "11px 16px", cursor: "pointer", borderLeft: "3px solid " + (issue && i.id === issue.id ? "var(--accent)" : "transparent"), background: issue && i.id === issue.id ? "var(--surface-hover)" : "transparent", borderBottom: "1px solid var(--border-hair)" }}>
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{i.id}</span>
              <Badge tone={sevTone[i.severity]}>{i.severity}</Badge>
              <span style={{ marginLeft: "auto", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{(i.history || []).slice(-1)[0] ? (i.history || []).slice(-1)[0].session : ""}</span>
            </div>
            <div style={{ fontSize: 13.5, fontWeight: 500, marginTop: 6 }}>{i.title}</div>
          </div>
        ))}
        <div style={{ ...kitMono, padding: "18px 16px 8px" }}>Failed steps to re-run · {failedSteps.length}</div>
        {!failedSteps.length && <div style={{ padding: "0 16px 12px", fontSize: 13, color: "var(--text-faint)" }}>No failed steps in {cl ? cl.name.slice(0, 2) === "04" ? "round 04" : "this checklist" : "the checklist"}.</div>}
        {failedSteps.map((it) => (
          <div key={it.id} style={{ padding: "8px 16px", borderBottom: "1px solid var(--border-hair)", display: "flex", flexDirection: "column", gap: 6 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600, background: "var(--danger)", color: "var(--void)", padding: "0 5px" }}>{it.id}</span>
              <span style={{ fontSize: 13 }}>{it.title.replace(/\*\*|`/g, "")}</span>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <Button size="sm" variant="secondary" onClick={() => { setMark(it.id, { state: "pass" }); toast(it.id + " now passes"); }}>Passes now</Button>
              <Button size="sm" variant="ghost" onClick={() => pickTab("checklist")}>Open step</Button>
            </div>
          </div>
        ))}
      </div>

      <div style={{ padding: 20, display: "flex", flexDirection: "column", gap: 18, minWidth: 0, maxWidth: 1100 }}>
        {!issue ? (
          <div style={{ border: "2px dashed var(--border-default)", padding: 32, textAlign: "center", ...kitMono, color: "var(--text-faint)" }}>Re-test queue is empty</div>
        ) : <>
          <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
            <div style={{ flex: "1 1 320px", minWidth: 0 }}>
              <div style={kitMono}>{issue.id} · fixed in {lastFix ? lastFix.session : "—"}</div>
              <h2 style={{ margin: "6px 0 0", fontFamily: "var(--font-display)", fontSize: "var(--display-md)", fontWeight: 400, lineHeight: 1.1, textTransform: "uppercase", color: "var(--phosphor)" }}>{issue.title}</h2>
            </div>
            <Button size="sm" variant="ghost" icon={<Icon name="ArrowUpRight" />} onClick={() => { setSel(issue.id); pickTab("issues"); }}>Open issue</Button>
          </div>
          <CompareView before={before} after={after} />
          <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
            <div style={{ flex: "1 1 260px" }}><Select label="After screenshot" value={afterId || ""} onChange={(e) => update({ verify: { ...(issue.verify || {}), after: e.target.value || null } })} options={[{ value: "", label: "None yet" }, ...captures.filter((c) => c.id !== issue.capture).map((c) => ({ value: c.id, label: c.time + " · " + c.name.replace("Screenshot ", "") + (c.issue ? "" : " · new") }))]} /></div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))", gap: 16 }}>
            <Card quiet label="What should be true now">
              <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13.5 }}>
                <div style={{ textWrap: "pretty" }}>{issue.expected}</div>
                {(issue.repro || []).length > 0 && <ol style={{ margin: 0, paddingLeft: 20, color: "var(--text-muted)", fontSize: 13 }}>{issue.repro.map((s, k) => <li key={k}>{s}</li>)}</ol>}
              </div>
            </Card>
            <Card quiet label="What Claude changed">
              {lastFix ? <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ fontSize: 13.5, textWrap: "pretty" }}>{lastFix.summary}</div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>{lastFix.files.map((f) => <span key={f} style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--lavender)", border: "1px solid var(--border-soft)", padding: "1px 6px" }}>{f}</span>)}</div>
              </div> : <span style={{ fontSize: 13, color: "var(--text-faint)" }}>No session recorded</span>}
            </Card>
          </div>
          <div style={{ borderTop: "2px solid var(--border-default)", paddingTop: 16, display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
            <Button icon={<Icon name="Check" />} onClick={verified}>Verified</Button>
            <div style={{ flex: "1 1 260px" }}><Input label="Still broken? What you see now" placeholder="Countdown still wraps at 1280px" value={why} onChange={(e) => setWhy(e.target.value)} /></div>
            <Button variant="danger" icon={<Icon name="RotateCcw" />} onClick={reopen}>Still broken</Button>
          </div>
        </>}
      </div>
    </div>
  );
}
Object.assign(window, { ReviewVerify, CompareView });
