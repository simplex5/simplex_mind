import { Suspense, type ReactNode } from "react";
import { CapturesProvider } from "./captures/CapturesProvider";
import { DashedNote } from "./screens/states";
import { OverviewProvider } from "./shell/overview";
import { lazyScreen, ScreenBoundary } from "./shell/ScreenBoundary";
import { Shell } from "./shell/Shell";
import { ToastProvider } from "./shell/toast";
import { type Params, useRoutes } from "./router";

// Each routed screen is its own chunk, loaded the first time its route is shown (ruling R-D47:
// split the build, never raise the chunk-size warning limit). The Shell, providers and router stay
// in the main chunk. A chunk that fails to load (the page was built again while this tab was open)
// shows a reload note in its place (ScreenBoundary, ruling R-D48).
const OverviewScreen = lazyScreen(() => import("./screens/OverviewScreen").then((m) => m.OverviewScreen));
const ChecklistList = lazyScreen(() => import("./checklist/ChecklistList").then((m) => m.ChecklistList));
const ChecklistRunner = lazyScreen(() => import("./checklist/ChecklistRunner").then((m) => m.ChecklistRunner));
const IssuesScreen = lazyScreen(() => import("./issues/IssuesScreen").then((m) => m.IssuesScreen));
const CapturesScreen = lazyScreen(() => import("./captures/CapturesScreen").then((m) => m.CapturesScreen));
const VerifyScreen = lazyScreen(() => import("./verify/VerifyScreen").then((m) => m.VerifyScreen));
const DocsScreen = lazyScreen(() => import("./docs/DocsScreen").then((m) => m.DocsScreen));
const BoardScreen = lazyScreen(() => import("./screens/BoardScreen").then((m) => m.BoardScreen));
const GoalsScreen = lazyScreen(() => import("./goals/GoalsScreen").then((m) => m.GoalsScreen));
const DevlogScreen = lazyScreen(() => import("./devlog/DevlogScreen").then((m) => m.DevlogScreen));
const KnownIssuesScreen = lazyScreen(() => import("./devlog/KnownIssuesScreen").then((m) => m.KnownIssuesScreen));
const ConceptsScreen = lazyScreen(() => import("./concepts/ConceptsScreen").then((m) => m.ConceptsScreen));
const ResearchScreen = lazyScreen(() => import("./research/ResearchScreen").then((m) => m.ResearchScreen));
const RoundsScreen = lazyScreen(() => import("./rounds/RoundsScreen").then((m) => m.RoundsScreen));
const MemoryScreen = lazyScreen(() => import("./screens/MemoryScreen").then((m) => m.MemoryScreen));
const SessionsScreen = lazyScreen(() => import("./sessions/SessionsScreen").then((m) => m.SessionsScreen));
const NotesScreen = lazyScreen(() => import("./notes/NotesScreen").then((m) => m.NotesScreen));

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
  { pattern: "/goals", nav: "/goals", render: () => <GoalsScreen /> },
  { pattern: "/devlog", nav: "/devlog", render: () => <DevlogScreen /> },
  { pattern: "/known-issues", nav: "/known-issues", render: () => <KnownIssuesScreen /> },
  { pattern: "/concepts", nav: "/concepts", render: () => <ConceptsScreen /> },
  { pattern: "/research", nav: "/research", render: () => <ResearchScreen /> },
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
          <Shell active={hit?.route.nav}>
            {/* Inside the Shell, so the side bar stays while a screen's chunk loads. Keyed by the route:
                the screen being left unmounts at once (its cleanup runs, e.g. the runner's save on
                leave), not kept hidden behind the fallback until the next screen's chunk arrives, and
                a failed load's note is cleared by the next route. */}
            <ScreenBoundary key={hit?.route.pattern}>
              <Suspense fallback={<div style={{ padding: 24 }}><DashedNote testId="screen-loading">Loading…</DashedNote></div>}>
                {hit ? hit.route.render(hit.params) : null}
              </Suspense>
            </ScreenBoundary>
          </Shell>
        </CapturesProvider>
      </OverviewProvider>
    </ToastProvider>
  );
}
