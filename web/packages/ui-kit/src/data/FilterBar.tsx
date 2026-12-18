import type { ReactNode } from "react";
import { Button } from "../forms/Button";

export type FilterBarProps = {
  children: ReactNode;
  label?: string;
  /** Number of filters set; shows "Clear filters" when above 0 and `onClear` is given. */
  activeCount?: number;
  onClear?: () => void;
};

/** Groups the filter controls of a list screen in a labelled search landmark. */
export function FilterBar({ children, label = "Filters", activeCount = 0, onClear }: FilterBarProps) {
  return (
    <div className="ga-filter-bar" role="search" aria-label={label}>
      <div className="ga-filter-bar__controls">{children}</div>
      {onClear && activeCount > 0 ? (
        <Button variant="ghost" size="sm" onClick={onClear}>
          Clear filters ({activeCount})
        </Button>
      ) : null}
    </div>
  );
}
