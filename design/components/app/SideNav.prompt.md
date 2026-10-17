Full-height app sidebar for the simplex_mind dashboard; use as the left rail of every app screen.

```jsx
<SideNav value={view} onChange={setView} sections={[
  { items: [{ value: "overview", label: "Overview", icon: <i data-lucide="layout-grid"></i> }] },
  { title: "Workspace", items: [{ value: "sessions", label: "Sessions", count: 4 }, { value: "memory", label: "Memory", count: 128 }] },
]} footer={<Badge tone="ok" dot>Agent online</Badge>} />
```

- Active item: white fill + 2.5px accent left rule.
- Icons: Lucide 16px, stroke 1.5.
- `footer` is pinned; use for connection status.
