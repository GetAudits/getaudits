import { ErrorPanel } from "@getaudits/ui-kit";
import { Component, type ErrorInfo, type ReactNode } from "react";

export type RemoteBoundaryProps = {
  /** Remote label, used in the message. */
  label: string;
  /** Called by "Try again" before the boundary renders its children again. */
  onRetry?: () => void;
  children: ReactNode;
};

type State = { error: Error | null };

/**
 * Catches a remote that fails to load or throws while rendering. Shows an error panel in the
 * remote area only, so the menu and company switcher keep working (FR-001-05).
 */
export class RemoteBoundary extends Component<RemoteBoundaryProps, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: unknown): State {
    return { error: error instanceof Error ? error : new Error(String(error)) };
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    console.error(`Module "${this.props.label}" failed`, error, info.componentStack);
  }

  private retry = (): void => {
    this.props.onRetry?.();
    this.setState({ error: null });
  };

  render() {
    if (this.state.error) {
      return (
        <ErrorPanel
          title={`${this.props.label} is not available right now`}
          message="The rest of GetAudits still works. Try again, or come back later."
          code={this.state.error.name === "Error" ? undefined : this.state.error.name}
          onRetry={this.retry}
        />
      );
    }
    return this.props.children;
  }
}
