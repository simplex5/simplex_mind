Primary container plate; use for panels, list items, and drawings.

```jsx
<Card label="Rack A-02" labelRight={<Badge tone="ok" dot>Nominal</Badge>}
      titleBlock={{ left: "DWG SPX-RK-042", right: "REV C · 2026-07-21" }}>
  …content…
</Card>
```

`quiet` for hairline/no-shadow nesting; `padded={false}` for full-bleed content.
