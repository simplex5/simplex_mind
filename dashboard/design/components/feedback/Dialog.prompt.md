Modal confirmation/detail plate.

```jsx
<Dialog open={open} title="Purge rack A-02" onClose={close}
  footer={<><Button variant="ghost" onClick={close}>Cancel</Button><Button variant="danger">Purge</Button></>}>
  Removes all 8 nodes from the sheet. This cannot be undone.
</Dialog>
```

`inline` renders the plate without the scrim (specimen/preview use).
