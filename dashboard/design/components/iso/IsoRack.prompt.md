Isometric rack elevation; slots stack bottom-up.

```jsx
<IsoRack label="RACK A-02" selected={sel} onSelectSlot={setSel} slots={[
  { span: 2, kind: "power", label: "PDU A+B" },
  { span: 4, kind: "gpu", label: "GPU-01" },
  { span: 3, kind: "empty" },
]} />
```
