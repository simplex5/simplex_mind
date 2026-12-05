const clCodeStyle = { fontFamily: "var(--font-mono)", fontSize: "0.9em", background: "var(--paper-2)", border: "1px solid var(--border-hair)", padding: "0 4px" };

function clInline(s) {
  const out = [];
  String(s || "").split(/(`[^`]*`)/).forEach((p, i) => {
    if (p.length > 1 && p[0] === "`" && p[p.length - 1] === "`") return out.push(<code key={i} style={clCodeStyle}>{p.slice(1, -1)}</code>);
    p.split(/(\*\*[^*]+\*\*)/).forEach((q, j) => {
      if (q.length > 4 && q.startsWith("**") && q.endsWith("**")) out.push(<strong key={i + "-" + j} style={{ fontWeight: 600, color: "var(--text-body)" }}>{q.slice(2, -2)}</strong>);
      else if (q) out.push(<React.Fragment key={i + "-" + j}>{q}</React.Fragment>);
    });
  });
  return out;
}

function clBlocks(lines) {
  const out = []; let para = null, k = 0;
  const flush = () => { if (para) { out.push(para); para = null; } };
  while (k < lines.length) {
    const t = lines[k].trim();
    if (!t) { flush(); k++; continue; }
    if (t.startsWith("```")) {
      flush(); const code = []; k++;
      while (k < lines.length && !lines[k].trim().startsWith("```")) code.push(lines[k++]);
      k++;
      const ind = Math.min(...code.filter((c) => c.trim()).map((c) => c.match(/^ */)[0].length));
      out.push({ type: "code", text: code.map((c) => c.slice(isFinite(ind) ? ind : 0)).join("\n") });
      continue;
    }
    if (t.startsWith(">")) { const q = t.replace(/^>\s?/, ""); if (para && para.type === "quote") para.text += " " + q; else { flush(); para = { type: "quote", text: q }; } k++; continue; }
    if (t.startsWith("|")) {
      flush(); const rows = [];
      while (k < lines.length && lines[k].trim().startsWith("|")) { const r = lines[k].trim(); if (!/^\|[\s|:-]+\|$/.test(r)) rows.push(r.slice(1, -1).split("|").map((c) => c.trim())); k++; }
      out.push({ type: "table", rows }); continue;
    }
    if (/^- /.test(t)) { flush(); para = { type: "li", text: t.slice(2) }; k++; continue; }
    const pf = t.match(/^(Pass|Fail):\s*(.*)$/);
    if (pf) { flush(); para = { type: pf[1].toLowerCase(), text: pf[2] }; k++; continue; }
    if (para && para.type !== "quote") para.text += " " + t; else { flush(); para = { type: "p", text: t }; }
    k++;
  }
  flush(); return out;
}

function parseChecklist(raw) {
  const L = raw.replace(/\r/g, "").split("\n");
  const doc = { title: "", intro: [], meta: [], sections: [], items: [] };
  let buf = [], sec = null, i = 0;
  const flushBuf = () => { const b = clBlocks(buf); buf = []; if (!b.length) return; if (sec) sec.content.push({ kind: "blocks", blocks: b }); else doc.intro.push(...b); };
  while (i < L.length) {
    const l = L[i];
    if (/^# /.test(l)) { doc.title = l.slice(2).trim(); i++; continue; }
    if (/^## /.test(l)) { flushBuf(); sec = { title: l.slice(3).trim(), content: [] }; doc.sections.push(sec); i++; continue; }
    if (/^---\s*$/.test(l)) { flushBuf(); i++; continue; }
    const m = !sec && l.match(/^\*\*([^*]+?):\*\*\s*(.*)$/);
    if (m) {
      flushBuf(); let v = m[2]; i++;
      while (i < L.length && L[i].trim() && !/^(\*\*|#|- |\|)/.test(L[i].trim())) v += " " + L[i++].trim();
      doc.meta.push({ key: m[1], value: v }); continue;
    }
    const it = l.match(/^- \[( |x|X)\]\s*(.*)$/);
    if (it) {
      flushBuf();
      const start = i; let id = "", title = "", rest = it[2];
      const hm = rest.match(/^\*\*([A-Z]+\d+)\.\s*(.*?)\*\*\s*(.*)$/);
      if (hm) { id = hm[1]; title = hm[2].replace(/:$/, ""); rest = hm[3]; }
      const body = rest ? [rest] : []; i++;
      while (i < L.length) {
        if (!L[i].trim()) { let j = i; while (j < L.length && !L[j].trim()) j++; if (j < L.length && /^\s/.test(L[j])) { body.push(""); i++; continue; } break; }
        if (/^\s/.test(L[i])) { body.push(L[i].replace(/^ {0,6}/, "")); i++; continue; }
        break;
      }
      let end = i - 1; while (end > start && !L[end].trim()) end--;
      const blocks = clBlocks(body);
      if (!title && blocks[0] && blocks[0].type === "p") title = blocks.shift().text;
      const item = { id: id || "#" + (doc.items.length + 1), title, blocks, line: start, end };
      doc.items.push(item);
      if (!sec) { sec = { title: "", content: [] }; doc.sections.push(sec); }
      sec.content.push({ kind: "item", item });
      continue;
    }
    buf.push(l); i++;
  }
  flushBuf(); return doc;
}

function exportReviewed(raw, doc, marks) {
  const L = raw.replace(/\r/g, "").split("\n"), out = [], byStart = {}, byEnd = {};
  doc.items.forEach((it) => { byStart[it.line] = it; byEnd[it.end] = it; });
  L.forEach((l, idx) => {
    const s = byStart[idx];
    out.push(s ? l.replace(/^- \[( |x|X)\]/, marks[s.id] && marks[s.id].state === "pass" ? "- [x]" : "- [ ]") : l);
    const e = byEnd[idx], m = e && marks[e.id];
    if (m && m.state === "fail") { out.push("", "      **Seen:**", "      ```"); (m.seen || "(nothing pasted)").split("\n").forEach((x) => out.push("      " + x)); out.push("      ```"); }
  });
  return out.join("\n");
}

function ClBlock({ b, toast }) {
  if (b.type === "p") return <p style={{ margin: 0, fontSize: 13.5, color: "var(--text-muted)", textWrap: "pretty" }}>{clInline(b.text)}</p>;
  if (b.type === "li") return <div style={{ display: "flex", gap: 10, fontSize: 13.5, color: "var(--text-muted)" }}><span style={{ fontFamily: "var(--font-mono)", color: "var(--text-faint)" }}>–</span><span style={{ textWrap: "pretty" }}>{clInline(b.text)}</span></div>;
  if (b.type === "quote") return <div style={{ border: "1px dashed var(--border-soft)", background: "var(--surface-sunken)", padding: "10px 12px", fontSize: 13, color: "var(--text-muted)", textWrap: "pretty" }}>{clInline(b.text)}</div>;
  if (b.type === "pass" || b.type === "fail") return (
    <div style={{ display: "grid", gridTemplateColumns: "44px minmax(0,1fr)", gap: 10, fontSize: 13, alignItems: "baseline" }}>
      <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, fontWeight: 600, letterSpacing: "var(--tracking-label)", color: b.type === "pass" ? "var(--ok)" : "var(--danger)" }}>{b.type.toUpperCase()}</span>
      <span style={{ textWrap: "pretty" }}>{clInline(b.text)}</span>
    </div>
  );
  if (b.type === "code") return (
    <div style={{ position: "relative", background: "var(--inverse-surface)" }}>
      <pre style={{ margin: 0, padding: "10px 44px 10px 14px", color: "var(--inverse-text)", fontFamily: "var(--font-mono)", fontSize: 12.5, lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-all" }}>{b.text}</pre>
      <button aria-label="Copy command" onClick={() => { navigator.clipboard && navigator.clipboard.writeText(b.text); toast("Command copied", "info"); }} style={{ all: "unset", cursor: "pointer", position: "absolute", top: 8, right: 10, color: "var(--inverse-muted)", display: "grid" }}><Icon name="Copy" /></button>
    </div>
  );
  if (b.type === "table") return (
    <div style={{ overflowX: "auto" }}><table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}><tbody>
      {b.rows.map((r, i) => <tr key={i}>{r.map((c, j) => i === 0
        ? <th key={j} style={{ textAlign: "left", padding: "6px 10px", borderBottom: "2px solid var(--border-default)", fontFamily: "var(--font-mono)", fontSize: 10, fontWeight: 500, letterSpacing: "var(--tracking-label)", textTransform: "uppercase", color: "var(--text-muted)" }}>{c}</th>
        : <td key={j} style={{ padding: "6px 10px", borderBottom: "1px solid var(--border-hair)", verticalAlign: "top" }}>{clInline(c)}</td>)}</tr>)}
    </tbody></table></div>
  );
  return null;
}

function ClItem({ item, mark, setMark, issues, onLogIssue, onOpenIssue, toast }) {
  const { Button, Badge } = DS;
  const st = mark && mark.state;
  const linked = mark && mark.issue && issues.find((i) => i.id === mark.issue);
  const idBg = st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : "var(--ink-1)";
  const opts = [{ v: "pass", label: "Pass", bg: "var(--ok)" }, { v: "fail", label: "Fail", bg: "var(--danger)" }];
  return (
    <div id={"cl-" + item.id} style={{ background: "var(--surface-card)", border: "2px solid var(--border-default)", boxShadow: st ? "none" : "var(--shadow-plate-sm)" }}>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start", padding: "12px 14px" }}>
        <span style={{ flex: "none", minWidth: 30, height: 22, padding: "0 5px", boxSizing: "border-box", display: "grid", placeItems: "center", background: idBg, color: "var(--screen)", fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600 }}>{item.id}</span>
        <div style={{ flex: 1, minWidth: 0, fontWeight: 600, fontSize: 14.5, lineHeight: 1.4, paddingTop: 1, textWrap: "pretty" }}>{clInline(item.title)}</div>
        <div style={{ display: "flex", border: "1px solid var(--border-soft)", flex: "none" }}>
          {opts.map((o, k) => {
            const on = st === o.v;
            return <button key={o.v} onClick={() => setMark(item.id, { state: on ? null : o.v })} style={{ all: "unset", cursor: "pointer", padding: "4px 10px", fontFamily: "var(--font-mono)", fontSize: 10.5, fontWeight: 500, letterSpacing: "var(--tracking-label)", textTransform: "uppercase", background: on ? o.bg : "var(--surface-card)", color: on ? "var(--screen)" : "var(--text-muted)", borderLeft: k ? "1px solid var(--border-soft)" : 0 }}>{o.label}</button>;
          })}
        </div>
      </div>
      {item.blocks.length > 0 && <div style={{ padding: "0 14px 14px 56px", display: "flex", flexDirection: "column", gap: 10 }}>{item.blocks.map((b, i) => <ClBlock key={i} b={b} toast={toast} />)}</div>}
      {st === "fail" && (
        <div style={{ borderTop: "1px solid var(--border-soft)", padding: "12px 14px 14px 56px", display: "flex", flexDirection: "column", gap: 8, background: "var(--danger-soft)" }}>
          <span style={{ ...kitMono, color: "var(--danger)" }}>What you saw</span>
          <textarea value={(mark && mark.seen) || ""} onChange={(e) => setMark(item.id, { seen: e.target.value })} placeholder="Paste the output or describe it" style={{ width: "100%", boxSizing: "border-box", minHeight: 64, resize: "vertical", padding: "8px 12px", background: "var(--surface-card)", border: "1px solid var(--danger)", fontFamily: "var(--font-mono)", fontSize: 12.5, lineHeight: 1.5, color: "var(--text-body)", outline: "none" }}></textarea>
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            {linked
              ? <button onClick={() => onOpenIssue(linked.id)} style={{ all: "unset", cursor: "pointer" }}><Badge tone={issueTone[linked.status]} dot>{linked.id} · {linked.status}</Badge></button>
              : <Button size="sm" variant="secondary" icon={<Icon name="Plus" />} onClick={() => onLogIssue(item)}>Log issue with screenshot</Button>}
          </div>
        </div>
      )}
    </div>
  );
}

function ReviewChecklist({ cl, marks, setMark, loadCl, issues, newIssue, setSel, pickTab, w, toast }) {
  const { Card, Badge, Button, Meter } = DS;
  const [preview, setPreview] = React.useState(false);
  const fileRef = React.useRef(null);
  if (!cl) return <div style={{ padding: 20, ...kitMono }}>Loading checklist…</div>;
  const { doc, name, raw } = cl;
  const total = doc.items.length;
  const marked = doc.items.filter((i) => marks[i.id] && marks[i.id].state).length;
  const failed = doc.items.filter((i) => marks[i.id] && marks[i.id].state === "fail").length;
  const reviewedName = name.replace(/(_reviewed)?\.md$/i, "_reviewed.md");
  const ticket = ((doc.intro.map((b) => b.text).join(" ") + doc.title).match(/[A-Z]+-[A-Z]\d+-\d+/) || [""])[0];
  const fm = name.match(/^(\d+)-(\d{4}-\d{2}-\d{2})_/);
  const mid = w >= 1200;
  const exported = exportReviewed(raw, doc, marks);
  const download = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([exported], { type: "text/markdown" })); a.download = reviewedName; a.click(); };
  const openFile = (e) => { const f = e.target.files && e.target.files[0]; if (!f) return; f.text().then((t) => { loadCl(f.name, t); toast(f.name + " opened", "info"); }); e.target.value = ""; };
  const jump = (id) => { const el = document.getElementById("cl-" + id); const main = el && el.closest("main"); if (main) main.scrollTo({ top: main.scrollTop + el.getBoundingClientRect().top - main.getBoundingClientRect().top - 72, behavior: "smooth" }); };
  const logIssue = (item) => {
    const m = marks[item.id] || {}; const pass = item.blocks.find((b) => b.type === "pass");
    const id = newIssue({ title: item.id + " failed: " + item.title.replace(/\*\*|`/g, ""), expected: pass ? pass.text.replace(/`/g, "") : "", actual: m.seen || "", area: "Other" });
    setMark(item.id, { issue: id });
  };
  const openIssue = (id) => { setSel(id); pickTab("issues"); };
  const sections = doc.sections.filter((s) => s.content.some((c) => c.kind === "item"));

  return (
    <div>
      <div style={{ position: "sticky", top: 0, zIndex: 5, background: "var(--surface-page)", borderBottom: "1px solid var(--border-soft)", padding: "10px 20px", display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 220px", minWidth: 0 }}><Meter label={marked + " of " + total + " marked" + (failed ? " · " + failed + " failed" : "")} value={marked} max={total} /></div>
        <input ref={fileRef} type="file" accept=".md,text/markdown" onChange={openFile} style={{ display: "none" }} />
        <Button size="sm" variant="ghost" icon={<Icon name="FolderOpen" />} onClick={() => fileRef.current.click()}>Open .md</Button>
        <Button size="sm" variant="ghost" icon={<Icon name={preview ? "EyeOff" : "Eye"} />} onClick={() => setPreview(!preview)}>{preview ? "Hide" : "Preview"} reviewed.md</Button>
        <Button size="sm" variant="secondary" icon={<Icon name="Download" />} onClick={download}>Download</Button>
        <Button size="sm" icon={<Icon name="Send" />} onClick={() => toast(reviewedName + " sent to Claude Code" + (ticket ? " · " + ticket : ""))}>Send back</Button>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: mid ? "220px minmax(0,1fr)" : "minmax(0,1fr)", gap: 24, padding: 20, alignItems: "start" }}>
        {mid && (
          <nav style={{ position: "sticky", top: 76, display: "flex", flexDirection: "column", gap: 2 }}>
            {sections.map((s, si) => (
              <div key={si} style={{ display: "flex", flexDirection: "column", gap: 2, marginBottom: 10 }}>
                <div style={{ ...kitMono, fontSize: 10, color: "var(--text-faint)", padding: "0 0 4px" }}>{s.title}</div>
                {s.content.filter((c) => c.kind === "item").map(({ item }) => {
                  const st = marks[item.id] && marks[item.id].state;
                  return (
                    <button key={item.id} onClick={() => jump(item.id)} style={{ all: "unset", cursor: "pointer", display: "flex", gap: 8, alignItems: "center", padding: "4px 0", fontSize: 12.5, color: "var(--text-muted)" }}>
                      <span style={{ width: 8, height: 8, borderRadius: "50%", flex: "none", background: st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : "transparent", boxShadow: "0 0 0 1.5px " + (st === "pass" ? "var(--ok)" : st === "fail" ? "var(--danger)" : "var(--ink-3)") }}></span>
                      <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-body)", flex: "none" }}>{item.id}</span>
                      <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{item.title.replace(/\*\*|`/g, "")}</span>
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>
        )}
        <div style={{ display: "flex", flexDirection: "column", gap: 22, maxWidth: 820, minWidth: 0 }}>
          {preview && <pre style={{ margin: 0, padding: 14, background: "var(--inverse-surface)", color: "var(--inverse-text)", fontFamily: "var(--font-mono)", fontSize: 12, lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-word", maxHeight: 360, overflow: "auto" }}>{exported}</pre>}
          <Card label={name} labelRight={fm ? <Badge tone="ink">Round {fm[1]}</Badge> : null} titleBlock={{ left: ticket || "—", right: (fm ? fm[2] + " · " : "") + marked + "/" + total + " MARKED" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <h1 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "var(--display-lg)", fontWeight: 400, lineHeight: 1, letterSpacing: 0, textTransform: "uppercase", color: "var(--phosphor)" }}>{doc.title}</h1>
              {doc.intro.map((b, i) => <ClBlock key={i} b={b} toast={toast} />)}
              {doc.meta.length > 0 && (
                <div style={{ display: "grid", gridTemplateColumns: "140px minmax(0,1fr)", borderTop: "1px solid var(--border-soft)" }}>
                  {doc.meta.map((m) => <React.Fragment key={m.key}>
                    <span style={{ ...kitMono, fontSize: 10, padding: "8px 0", borderBottom: "1px solid var(--border-hair)" }}>{m.key}</span>
                    <span style={{ fontSize: 13, padding: "6px 0", borderBottom: "1px solid var(--border-hair)", textWrap: "pretty" }}>{clInline(m.value)}</span>
                  </React.Fragment>)}
                </div>
              )}
            </div>
          </Card>
          {doc.sections.map((s, si) => (
            <section key={si} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {s.title && <div style={{ ...kitMono, color: "var(--text-body)", fontSize: 11.5, paddingBottom: 6, borderBottom: "2px solid var(--border-default)" }}>{s.title}</div>}
              {s.content.map((c, ci) => c.kind === "item"
                ? <ClItem key={c.item.id} item={c.item} mark={marks[c.item.id]} setMark={setMark} issues={issues} onLogIssue={logIssue} onOpenIssue={openIssue} toast={toast} />
                : <div key={ci} style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: "70ch" }}>{c.blocks.map((b, bi) => <ClBlock key={bi} b={b} toast={toast} />)}</div>)}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
Object.assign(window, { ReviewChecklist, parseChecklist, exportReviewed });
