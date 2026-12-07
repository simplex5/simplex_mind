window.SMReview = {
  review: { id: "R-018", title: "Pass panel refactor review", project: "ground-ui", branch: "feat/pass-panel", commit: "a41c9e2", session: "S-0140" },
  issues: [
    { id: "I-01", title: "Pass panel clips countdown at 1280px", severity: "major", area: "Pass panel", status: "open", expected: "Countdown stays on the same row as the pass name at every width from 1024px up.", actual: "At 1280px the header takes the full row, the countdown wraps underneath and is clipped by the panel edge.", capture: "c1", pins: [{ x: 74, y: 16, note: "Countdown clipped by panel edge" }, { x: 28, y: 16, note: "Header spans the full row" }], docs: ["d1", "d4"], sent: null },
    { id: "I-02", title: "Elevation chart y-axis labels overlap", severity: "minor", area: "Charts", status: "open", expected: "Axis labels every 15°, no overlap.", actual: "10° and 15° labels render on top of each other below 400px chart height.", capture: "c2", pins: [{ x: 9, y: 62, note: "10° / 15° overlap" }], docs: ["d2"], sent: null },
    { id: "I-03", title: "Station filter resets on tab switch", severity: "blocker", area: "Filters", status: "sent", expected: "Selected stations persist when switching between Passes and Telemetry tabs.", actual: "Filter clears to All stations every time the tab changes.", capture: "c3", pins: [{ x: 18, y: 9, note: "Was 'Svalbard, Inuvik' before switching" }], docs: [], sent: "S-0143" },
    { id: "I-04", title: "Title block text below contrast on ink", severity: "polish", area: "Theme", status: "fixed", expected: "Muted text on ink surfaces at 4.5:1 or better.", actual: "Revision line uses --ink-3 on --ink-1.", capture: "c4", pins: [], docs: [], sent: "S-0141" },
  ],
  checklistFile: "checklists/04-2026-10-13_statusline-live-copy-manual-tests.md",
  captures: [
    { id: "c1", name: "Screenshot 2026-10-16 at 14.21.07.png", w: 1280, h: 800, time: "14:21", issue: "I-01" },
    { id: "c2", name: "Screenshot 2026-10-16 at 14.24.52.png", w: 1440, h: 900, time: "14:24", issue: "I-02" },
    { id: "c3", name: "Screenshot 2026-10-16 at 14.31.10.png", w: 1440, h: 900, time: "14:31", issue: "I-03" },
    { id: "c4", name: "Screenshot 2026-10-16 at 14.33.45.png", w: 1440, h: 900, time: "14:33", issue: "I-04" },
    { id: "c5", name: "Screenshot 2026-10-16 at 14.40.02.png", w: 1024, h: 768, time: "14:40", issue: null },
    { id: "c6", name: "Screenshot 2026-10-16 at 14.41.19.png", w: 1440, h: 900, time: "14:41", issue: null },
    { id: "c7", name: "Screenshot 2026-10-16 at 14.44.36.png", w: 1920, h: 1080, time: "14:44", issue: null },
  ],
  docs: [
    { id: "d1", group: "Specs", title: "Pass panel layout", path: "docs/specs/pass-panel.md", updated: "Oct 14", blocks: [{ h: "Layout" }, { p: "The pass panel is a three-row grid: header, timeline, detail. The header row holds the pass name on the left and the countdown on the right; both stay on one row from 1024px up." }, { h: "Breakpoints" }, { li: ["≥ 1440px: detail beside timeline", "1024–1439px: detail below timeline", "< 1024px: panel goes full width"] }] },
    { id: "d2", group: "Specs", title: "Elevation chart", path: "docs/specs/elevation-chart.md", updated: "Oct 9", blocks: [{ p: "Y axis 0–90°, labels every 15°. Minimum chart height 320px; below that, drop to 30° steps." }] },
    { id: "d3", group: "Notes", title: "Review notes — Oct 14", path: "notes/2026-10-14-review.md", updated: "Oct 14", blocks: [{ li: ["Filter state lives in the tab component, not the store", "Ask Claude to move filter to store before next review", "Check countdown again after grid refactor"] }] },
    { id: "d4", group: "Records", title: "ADR-007: Panels use CSS grid", path: "docs/decisions/ADR-007-grid-panels.md", updated: "Oct 2", blocks: [{ h: "Decision" }, { p: "All layout panels use CSS grid with named areas. Absolute positioning is not used inside panels." }, { h: "Status" }, { p: "Accepted." }] },
    { id: "d5", group: "Records", title: "Changelog", path: "CHANGELOG.md", updated: "Oct 15", blocks: [{ h: "0.9.0" }, { li: ["Pass panel moved to grid layout", "Station filter added", "Ink title blocks"] }] },
    { id: "d6", group: "Session logs", title: "S-0140 summary", path: ".simplex/sessions/S-0140.md", updated: "Today", blocks: [{ p: "Refactored PassPanel.tsx to CSS grid. Removed absolute positioning from header and countdown. 6 files changed, tests pass." }] },
  ],
};
