const reviewFieldStyle = { width: "100%", boxSizing: "border-box", minHeight: 64, resize: "vertical", padding: "8px 12px", background: "var(--surface-card)", border: "1px solid var(--border-soft)", fontFamily: "var(--font-body)", fontSize: 13.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none" };

function ReviewArea({ label, value, onChange, placeholder }) {
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span style={kitMono}>{label}</span>
      <textarea style={reviewFieldStyle} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} onFocus={(e) => (e.target.style.borderColor = "var(--border-default)")} onBlur={(e) => (e.target.style.borderColor = "var(--border-soft)")}></textarea>
    </label>
  );
}

function buildPacket(cur, cap, docs, review, withConsole) {
  const out = [`## ${cur.id} · ${cur.title || "Untitled issue"}`, `Review ${review.id} · ${review.project} @ ${review.branch} (${review.commit})`, `Severity: ${cur.severity} · Area: ${cur.area}`, "", "Expected", cur.expected || "—", "", "Actual", cur.actual || "—"];
  if (cap) { out.push("", "Screenshot: " + cap.name); cur.pins.forEach((p, i) => out.push(`  [${i + 1}] at ${Math.round(p.x)}%, ${Math.round(p.y)}% — ${p.note || "—"}`)); }
  if ((cur.repro || []).length) { out.push("", "Repro steps"); cur.repro.forEach((s, i) => out.push(`  ${i + 1}. ${s}`)); }
  if (withConsole && (cur.console || []).length) { out.push("", "Console"); cur.console.forEach((l) => out.push(`  ${l.time} ${l.kind}: ${l.text}`)); }
  if (withConsole && (cur.network || []).filter((n) => n.status >= 400).length) { out.push("", "Failed requests"); cur.network.filter((n) => n.status >= 400).forEach((n) => out.push(`  ${n.method} ${n.url} → ${n.status}`)); }
  if ((cur.history || []).filter((h) => h.result === "still broken").length) { out.push("", "Earlier attempts that did not fix it"); cur.history.filter((h) => h.result === "still broken").forEach((h) => out.push(`  ${h.session}: ${h.summary}`)); }
  if (cur.docs.length) { out.push("", "Context"); cur.docs.forEach((id) => { const d = docs.find((x) => x.id === id); d && out.push("  " + d.path); }); }
  return out.join("\n");
}

function ReviewIssues({ issues, setIssues, captures, setCaptures, sel, setSel, newIssue, w, toast, docs, review, go }) {
  const { Card, Badge, Button, Input, Select, Tag } = DS;
  const [activePin, setActivePin] = React.useState(null);
  const [pinMode, setPinMode] = React.useState(false);
  const [tpl, setTpl] = React.useState("fix");
  const [withConsole, setWithConsole] = React.useState(true);
  const cur = issues.find((i) => i.id === sel) || issues[0];
  if (!cur) return null;
  const cap = captures.find((c) => c.id === cur.capture);
  const update = (patch) => setIssues((l) => l.map((i) => (i.id === cur.id ? { ...i, ...patch } : i)));
  const mid = w >= 1100, wide = w >= 1480;
  const packet = window.renderTemplate(tpl, buildPacket(cur, cap, docs, review, withConsole));
  const setRepro = (v) => setIssues((l) => l.map((i) => (i.id === cur.id ? { ...i, repro: typeof v === "function" ? v(i.repro || []) : v } : i)));
  const attach = (cid) => { update({ capture: cid || null, pins: [] }); if (cid) setCaptures((cs) => cs.map((c) => (c.id === cid ? { ...c, issue: cur.id } : c))); };
  const send = () => { update({ status: "sent", sent: "S-0143" }); toast(cur.id + " sent to Claude Code · S-0143"); };
  const copy = () => { navigator.clipboard && navigator.clipboard.writeText(packet); toast("Packet copied", "info"); };

  return (
    <div style={{ display: "grid", gridTemplateColumns: mid ? "260px minmax(0,1fr)" : "minmax(0,1fr)", minHeight: "100%" }}>
      <div style={{ borderRight: mid ? "1px solid var(--border-soft)" : 0, borderBottom: mid ? 0 : "1px solid var(--border-soft)", maxHeight: mid ? "none" : 220, overflow: "auto" }}>
        {issues.map((i) => (
          <div key={i.id} onClick={() => { setSel(i.id); setActivePin(null); setPinMode(false); }} style={{ padding: "11px 16px", cursor: "pointer", borderLeft: "3px solid " + (i.id === cur.id ? "var(--accent)" : "transparent"), background: i.id === cur.id ? "var(--surface-hover)" : "transparent", borderBottom: "1px solid var(--border-hair)" }}>
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-faint)" }}>{i.id}</span>
              <Badge tone={sevTone[i.severity]}>{i.severity}</Badge>
              <span style={{ marginLeft: "auto" }}><Badge tone={issueTone[i.status]} dot>{i.status}</Badge></span>
            </div>
            <div style={{ fontSize: 13.5, fontWeight: 500, marginTop: 6, color: i.status === "fixed" || i.status === "verified" ? "var(--text-faint)" : "var(--text-body)" }}>{i.title || "Untitled issue"}</div>
            <div style={{ display: "flex", gap: 10, marginTop: 4, fontFamily: "var(--font-mono)", fontSize: 11, color: isCircling(i) ? "var(--warn)" : "var(--text-faint)" }}><span>{(i.tokens || 0)}k tokens</span><span>{(i.history || []).length} sessions</span>{isCircling(i) && <span>· circling</span>}</div>
          </div>
        ))}
        <button onClick={() => newIssue()} style={{ all: "unset", cursor: "pointer", display: "block", padding: "12px 16px", ...kitMono, color: "var(--text-faint)" }}>+ New issue</button>
      </div>

      <div style={{ padding: 20, display: "grid", gridTemplateColumns: wide ? "minmax(0,1fr) 360px" : "minmax(0,1fr)", gap: 20, alignContent: "start" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
          <input value={cur.title} onChange={(e) => update({ title: e.target.value })} placeholder="Describe the issue in one line" style={{ all: "unset", fontFamily: "var(--font-display)", fontSize: "var(--display-md)", fontWeight: 400, lineHeight: 1.1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)", borderBottom: "1px dashed var(--border-soft)", paddingBottom: 6 }} />
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: 12 }}>
            <Select label="Severity" value={cur.severity} onChange={(e) => update({ severity: e.target.value })} options={["blocker", "major", "minor", "polish"]} />
            <Select label="Area" value={cur.area} onChange={(e) => update({ area: e.target.value })} options={["Pass panel", "Charts", "Filters", "Theme", "Other"]} />
            <Select label="Status" value={cur.status} onChange={(e) => update({ status: e.target.value })} options={["open", "sent", "fixed", "verified", "won't fix"]} />
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
              <div style={{ flex: "1 1 240px" }}><Select label="Screenshot" value={cur.capture || ""} onChange={(e) => attach(e.target.value)} options={[{ value: "", label: "None attached" }, ...captures.map((c) => ({ value: c.id, label: c.time + " · " + c.name.replace("Screenshot ", "") }))]} /></div>
              {cap && <Button size="sm" variant={pinMode ? "primary" : "secondary"} icon={<Icon name="MapPin" />} onClick={() => setPinMode(!pinMode)}>{pinMode ? "Click to place" : "Add pin"}</Button>}
            </div>
            {cap
              ? <Shot cap={cap} pins={cur.pins} activePin={activePin} onPin={setActivePin} onAddPin={pinMode ? (x, y) => { update({ pins: [...cur.pins, { x, y, note: "" }] }); setActivePin(cur.pins.length); setPinMode(false); } : undefined} />
              : <div style={{ border: "2px dashed var(--border-default)", padding: "28px 16px", textAlign: "center", ...kitMono, color: "var(--text-faint)" }}>No screenshot · paste ⌘V, drop a file, or pick from the inbox</div>}
            {cur.pins.map((p, i) => (
              <div key={i} style={{ display: "flex", gap: 10, alignItems: "center", padding: "2px 0" }}>
                <span onClick={() => setActivePin(i)} style={{ width: 20, height: 20, flex: "none", borderRadius: "50%", background: activePin === i ? "var(--accent)" : "var(--ink-1)", color: "var(--paper-1)", fontFamily: "var(--font-mono)", fontSize: 10.5, fontWeight: 600, display: "grid", placeItems: "center", cursor: "pointer" }}>{i + 1}</span>
                <div style={{ flex: 1 }}><Input value={p.note} placeholder="What's wrong here?" onFocus={() => setActivePin(i)} onChange={(e) => update({ pins: cur.pins.map((q, j) => (j === i ? { ...q, note: e.target.value } : q)) })} /></div>
                <button aria-label="Remove pin" onClick={() => { update({ pins: cur.pins.filter((_, j) => j !== i) }); setActivePin(null); }} style={{ all: "unset", cursor: "pointer", color: "var(--text-faint)", display: "grid" }}><Icon name="X" /></button>
              </div>
            ))}
          </div>

          <CapturedContext issue={cur} include={withConsole} setInclude={setWithConsole} />

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))", gap: 12 }}>
            <ReviewArea label="Expected" value={cur.expected} onChange={(v) => update({ expected: v })} placeholder="What should happen" />
            <ReviewArea label="Actual" value={cur.actual} onChange={(v) => update({ actual: v })} placeholder="What happens instead" />
          </div>

          <ReproSteps steps={cur.repro || []} onChange={setRepro} toast={toast} />

          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span style={kitMono}>Context</span>
            {cur.docs.map((id) => { const d = docs.find((x) => x.id === id); return <Tag key={id} onRemove={() => update({ docs: cur.docs.filter((x) => x !== id) })}>{d.path}</Tag>; })}
            <select value="" onChange={(e) => e.target.value && update({ docs: [...cur.docs, e.target.value] })} style={{ all: "unset", cursor: "pointer", ...kitMono, color: "var(--text-faint)" }}>
              <option value="">+ Attach doc</option>
              {docs.filter((d) => !cur.docs.includes(d.id)).map((d) => <option key={d.id} value={d.id}>{d.path}</option>)}
            </select>
          </div>

          <SpendLine issue={cur} />
          <IssueHistory issue={cur} go={go} />
        </div>

        <div style={{ minWidth: 0, alignSelf: "start", position: wide ? "sticky" : "static", top: 20 }}>
          <Card label="Packet for Claude Code" labelRight={cur.sent ? <Badge tone="purple">Sent → {cur.sent}</Badge> : <Badge>Draft</Badge>} padded={false}>
            <div style={{ padding: 12, borderBottom: "1px solid var(--border-soft)" }}><Select label="Template" value={tpl} onChange={(e) => setTpl(e.target.value)} options={window.SMFeatures.templates.map((t) => ({ value: t.id, label: t.name }))} /></div>
            <pre style={{ margin: 0, padding: 14, background: "var(--inverse-surface)", color: "var(--inverse-text)", fontFamily: "var(--font-mono)", fontSize: 12, lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-word", maxHeight: 520, overflow: "auto" }}>{packet}</pre>
            <div style={{ display: "flex", gap: 10, padding: 12, borderTop: "1px solid var(--border-soft)" }}>
              <Button size="sm" icon={<Icon name="Send" />} onClick={send}>{cur.sent ? "Resend" : "Send to Claude Code"}</Button>
              <Button size="sm" variant="ghost" icon={<Icon name="Copy" />} onClick={copy}>Copy</Button>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
window.ReviewIssues = ReviewIssues;
