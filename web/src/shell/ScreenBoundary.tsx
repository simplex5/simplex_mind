import * as React from "react";
import { Button } from "../components/core/Button";
import { DashedNote } from "../screens/states";

/** The note shown when a screen's chunk cannot be loaded (ruling R-D48). */
export const SCREEN_LOAD_FAILED = "This screen changed since the page was loaded. Reload to open it.";

/** The note's Reload: only the user's press reloads the page (an object, so a test can watch it). */
export const page = { reload: () => window.location.reload() };

/**
 * A routed screen's chunk did not load: the page was built again while this tab was open, so the
 * chunk file it names is gone. Only lazyScreen's import throws it, so no other error is taken for one.
 */
export class ScreenLoadError extends Error {
  constructor(cause: unknown) {
    super("screen chunk did not load: " + String(cause instanceof Error ? cause.message : cause));
    this.name = "ScreenLoadError";
    this.cause = cause;
  }
}

/** React.lazy over a screen module's named export; a failed import becomes a ScreenLoadError. */
export function lazyScreen<P>(load: () => Promise<React.ComponentType<P>>): React.LazyExoticComponent<React.ComponentType<P>> {
  return React.lazy(() => load().then(
    (component) => ({ default: component }),
    (cause: unknown) => { throw new ScreenLoadError(cause); },
  ));
}

/**
 * Catches a ScreenLoadError from the routed screen and shows the reload note in its place; the user
 * reloads, never the page by itself. Any other error is thrown on, as it was before there was a
 * boundary. Keyed by the route (App), so a route change starts it afresh.
 */
export class ScreenBoundary extends React.Component<{ children?: React.ReactNode }, { error: unknown }> {
  override state: { error: unknown } = { error: null };

  static getDerivedStateFromError(error: unknown): { error: unknown } {
    return { error };
  }

  override render() {
    const { error } = this.state;
    if (error === null) return this.props.children;
    if (!(error instanceof ScreenLoadError)) throw error;
    return (
      <div style={{ padding: 24 }}>
        <DashedNote testId="screen-load-failed">
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
            <span>{SCREEN_LOAD_FAILED}</span>
            <Button size="sm" variant="secondary" onClick={() => page.reload()}>Reload</Button>
          </div>
        </DashedNote>
      </div>
    );
  }
}
