import type { ReactNode } from "react";
import { Placeholder } from "./screens/Placeholder";
import { Shell } from "./shell/Shell";
import { ToastProvider } from "./shell/toast";
import { type Params, useRoutes } from "./router";

export interface AppRoute {
  pattern: string;
  /** The SideNav item this route lights up. */
  nav: string;
  render: (params: Params) => ReactNode;
}

export const DEFAULT_PATH = "/overview";

export const ROUTES: readonly AppRoute[] = [
  { pattern: "/overview", nav: "/overview", render: () => <Placeholder screen="Overview" ticket="DASH-D1-005" crumbs={["simplex_mind", "Overview"]} /> },
  { pattern: "/checklists", nav: "/checklists", render: () => <Placeholder screen="Checklists" ticket="DASH-D1-004" crumbs={["simplex_mind", "Checklists"]} /> },
  { pattern: "/checklists/:project/:name", nav: "/checklists", render: (p) => <Placeholder screen="Checklists" ticket="DASH-D1-004" crumbs={["simplex_mind", "Checklists", p.project ?? "", p.name ?? ""]} /> },
  { pattern: "/board", nav: "/board", render: () => <Placeholder screen="Board" ticket="DASH-D1-005" crumbs={["simplex_mind", "Board"]} /> },
  { pattern: "/memory", nav: "/memory", render: () => <Placeholder screen="Memory" ticket="DASH-D1-005" crumbs={["simplex_mind", "Memory"]} /> },
];

export function App() {
  const hit = useRoutes(ROUTES, DEFAULT_PATH);
  return (
    <ToastProvider>
      <Shell active={hit?.route.nav}>{hit ? hit.route.render(hit.params) : null}</Shell>
    </ToastProvider>
  );
}
