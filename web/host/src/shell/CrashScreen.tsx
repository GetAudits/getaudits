import { Component, type ErrorInfo, type ReactNode } from "react";

/**
 * The last resort: a failure in GetAudits' own frame would otherwise leave an empty page. Plain
 * markup, so it still shows when what failed is a shared part. Modules have their own RemoteBoundary.
 */
export class CrashScreen extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    console.error("GetAudits failed", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="ga-crash" role="alert">
        <h1>Something went wrong</h1>
        <p>GetAudits could not show this page. Reload to try again. What you had saved is safe.</p>
        <button type="button" className="ga-button ga-button--primary" onClick={() => window.location.reload()}>
          Reload
        </button>
      </main>
    );
  }
}
