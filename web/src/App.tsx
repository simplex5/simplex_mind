import type { ReactNode } from "react";
import { ChecklistList } from "./checklist/ChecklistList";
import { ChecklistRunner } from "./checklist/ChecklistRunner";
import { BoardScreen } from "./screens/BoardScreen";
import { MemoryScreen } from "./screens/MemoryScreen";
import { OverviewScreen } from "./screens/OverviewScreen";
import { OverviewProvider } from "./shell/overview";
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
  { pattern: "/overview", nav: "/overview", render: () => <OverviewScreen /> },
  { pattern: "/checklists", nav: "/checklists", render: () => <ChecklistList /> },
  // A checklist's name repeats across days, so the day is part of its address (route.ts).
  { pattern: "/checklists/:project/:date/:name", nav: "/checklists", render: (p) => {
    const project = p.project ?? "", date = p.date ?? "", name = p.name ?? "";
    return <ChecklistRunner key={`${project}/${date}/${name}`} project={project} date={date} name={name} />;
  } },
  { pattern: "/board", nav: "/board", render: () => <BoardScreen /> },
  { pattern: "/memory", nav: "/memory", render: () => <MemoryScreen /> },
];

export function App() {
  const hit = useRoutes(ROUTES, DEFAULT_PATH);
  return (
    <ToastProvider>
      <OverviewProvider>
        <Shell active={hit?.route.nav}>{hit ? hit.route.render(hit.params) : null}</Shell>
      </OverviewProvider>
    </ToastProvider>
  );
}
