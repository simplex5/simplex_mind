import * as React from "react";
import { type PollState, usePoll } from "../api";
import type { Overview } from "../api/types";

/** /api/overview takes about 1.7 s on the live brain (DASH-D1-003), so it is polled every 15 s, not 5. */
export const OVERVIEW_POLL_MS = 15000;

const OverviewContext = React.createContext<PollState<Overview> | null>(null);

/** One /api/overview poll shared by the SideNav counts and the Overview screen. */
export function OverviewProvider({ children }: { children?: React.ReactNode }) {
  const poll = usePoll<Overview>("/api/overview", OVERVIEW_POLL_MS);
  return <OverviewContext.Provider value={poll}>{children}</OverviewContext.Provider>;
}

export function useOverview(): PollState<Overview> {
  const poll = React.useContext(OverviewContext);
  if (!poll) throw new Error("useOverview() is used outside <OverviewProvider>");
  return poll;
}

/** A count from the overview answer, or undefined while there is none (no badge then). */
export function overviewCount(data: Overview | null, key: "awaiting_you" | "memories_active"): number | undefined {
  const n = data?.[key];
  return typeof n === "number" ? n : undefined;
}
