import type { ReactNode } from "react";
import { ChecklistList } from "./checklist/ChecklistList";
import { ChecklistRunner } from "./checklist/ChecklistRunner";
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
  { pattern: "/checklists", nav: "/checklists", render: () => <ChecklistList /> },
  // A checklist's name repeats across days, so the day is part of its address (route.ts).
  { pattern: "/checklists/:project/:date/:name", nav: "/checklists", render: (p) => {
    const project = p.project ?? "", date = p.date ?? "", name = p.name ?? "";
    return <ChecklistRunner key={`${project}/${date}/${name}`} project={project} date={date} name={name} />;
  } },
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
