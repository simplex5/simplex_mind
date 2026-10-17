import * as React from "react";

/** The window's inner width, updated on resize: the screens' breakpoints follow the hand-off's window widths. */
export function useWidth(): number {
  const [w, setW] = React.useState(window.innerWidth);
  React.useEffect(() => {
    const f = () => setW(window.innerWidth);
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  return w;
}
