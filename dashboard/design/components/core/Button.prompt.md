Square drafting-style button with mono uppercase label; use for all actions.

```jsx
<Button onClick={save}>Add node</Button>
<Button variant="secondary" size="sm">Export DWG</Button>
```

Variants: primary (ink fill), secondary (outline plate), ghost (quiet), danger. Sizes sm/md/lg. `icon` takes a 16px Lucide element. Hover lifts the plate; press lands it.
