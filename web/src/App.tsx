import type { ReactNode } from "react";
import { CapturesProvider } from "./captures/CapturesProvider";
import { CapturesScreen } from "./captures/CapturesScreen";
import { ChecklistList } from "./checklist/ChecklistList";
import { ChecklistRunner } from "./checklist/ChecklistRunner";
import { DocsScreen } from "./docs/DocsScreen";
import { IssuesScreen } from "./issues/IssuesScreen";
import { RoundsScreen } from "./rounds/RoundsScreen";
import { NotesScreen } from "./notes/NotesScreen";
import { BoardScreen } from "./screens/BoardScreen";
import { MemoryScreen } from "./screens/MemoryScreen";
import { OverviewScreen } from "./screens/OverviewScreen";
import { SessionsScreen } from "./sessions/SessionsScreen";
import { OverviewProvider } from "./shell/overview";
import { Shell } from "./shell/Shell";
import { ToastProvider } from "./shell/toast";
import { VerifyScreen } from "./verify/VerifyScreen";
import { type Params, useRoutes } from "./router";

export interface AppRoute {
  pattern: string;
  /** The SideNav item this route lights up. */
  nav: string;
  render: (params: Params) => ReactNode;
  /** A Review screen: a pasted or dropped screenshot anywhere on it goes to the capture inbox. */
  review?: boolean;
}

export const DEFAULT_PATH = "/overview";

export const ROUTES: readonly AppRoute[] = [
  { pattern: "/overview", nav: "/overview", render: () => <OverviewScreen /> },
  { pattern: "/checklists", nav: "/checklists", render: () => <ChecklistList /> },
  // A checklist's name repeats across days, so the day is part of its address (route.ts).
  { pattern: "/checklists/:project/:date/:name", nav: "/checklists", review: true, render: (p) => {
    const project = p.project ?? "", date = p.date ?? "", name = p.name ?? "";
    return <ChecklistRunner key={`${project}/${date}/${name}`} project={project} date={date} name={name} />;
  } },
  { pattern: "/review/issues", nav: "/review/issues", review: true, render: () => <IssuesScreen /> },
  { pattern: "/review/captures", nav: "/review/captures", review: true, render: () => <CapturesScreen /> },
  { pattern: "/review/verify", nav: "/review/verify", review: true, render: () => <VerifyScreen /> },
  { pattern: "/review/docs", nav: "/review/docs", review: true, render: () => <DocsScreen /> },
  { pattern: "/board", nav: "/board", render: () => <BoardScreen /> },
  { pattern: "/rounds", nav: "/rounds", render: () => <RoundsScreen /> },
  { pattern: "/memory", nav: "/memory", render: () => <MemoryScreen /> },
  { pattern: "/sessions", nav: "/sessions", render: () => <SessionsScreen /> },
  { pattern: "/notes", nav: "/notes", render: () => <NotesScreen /> },
];

export function App() {
  const hit = useRoutes(ROUTES, DEFAULT_PATH);
  return (
    <ToastProvider>
      <OverviewProvider>
        <CapturesProvider active={Boolean(hit?.route.review)}>
          <Shell active={hit?.route.nav}>{hit ? hit.route.render(hit.params) : null}</Shell>
        </CapturesProvider>
      </OverviewProvider>
    </ToastProvider>
  );
}
