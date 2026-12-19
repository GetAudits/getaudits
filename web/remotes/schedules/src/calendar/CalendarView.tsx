import { Button, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useSchedulesClient } from "../api/client";
import { problemOf } from "../api/errors";
import type { CalendarItem, CalendarOut } from "../api/generated/schedules/types.gen";
import { loadCalendar, STATUS_LABEL, type OccurrenceQuery } from "../occurrences/occurrencesApi";
import {
  addDays,
  addMonths,
  byLocalDate,
  longDate,
  monthGrid,
  monthTitle,
  sameMonth,
  weekGrid,
  weekStart,
} from "./calendarModel";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export type CalendarViewProps = {
  query: OccurrenceQuery;
  /** Opens one occurrence's details and actions. */
  onOpen: (item: CalendarItem) => void;
  /** Bumped by the page after a change, to load again. */
  version?: number;
};

/**
 * Occurrences by month or week, in each location's time zone, labelled by status (FR-004-22).
 * The day cells form a grid: arrow keys move a day or a week, Home and End go to the week's
 * ends, and Page Up and Page Down change the month or week.
 */
export function CalendarView({ query, onOpen, version = 0 }: CalendarViewProps) {
  const client = useSchedulesClient();
  const [mode, setMode] = useState<"month" | "week">("month");
  const [focusDate, setFocusDate] = useState(query.from);
  const [data, setData] = useState<CalendarOut | null>(null);
  const [error, setError] = useState<{ message: string; code: string } | null>(null);
  const [tries, setTries] = useState(0);
  const moved = useRef(false);
  const grid = useRef<HTMLTableElement>(null);

  const days = useMemo(() => (mode === "month" ? monthGrid(focusDate) : weekGrid(focusDate)), [mode, focusDate]);
  const from = days[0]!;
  const to = days[days.length - 1]!;

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    setData(null);
    loadCalendar(client, query, { from, to }, abort.signal).then(setData, (err: unknown) => {
      if (!abort.signal.aborted) setError(problemOf(err));
    });
    return () => abort.abort();
  }, [client, query, from, to, tries, version]);

  // Keyboard moves keep focus on the newly current day.
  useEffect(() => {
    if (!moved.current) return;
    moved.current = false;
    grid.current?.querySelector<HTMLElement>(`[data-date="${focusDate}"]`)?.focus();
  }, [focusDate, days]);

  const byDate = useMemo(() => byLocalDate(data?.items ?? []), [data]);
  const step = (n: number) => setFocusDate((d) => (mode === "month" ? addMonths(d, n) : addDays(d, 7 * n)));

  const onKey = (e: KeyboardEvent<HTMLTableCellElement>) => {
    const moves: Record<string, () => string> = {
      ArrowLeft: () => addDays(focusDate, -1),
      ArrowRight: () => addDays(focusDate, 1),
      ArrowUp: () => addDays(focusDate, -7),
      ArrowDown: () => addDays(focusDate, 7),
      Home: () => weekStart(focusDate),
      End: () => addDays(weekStart(focusDate), 6),
      PageUp: () => (mode === "month" ? addMonths(focusDate, -1) : addDays(focusDate, -7)),
      PageDown: () => (mode === "month" ? addMonths(focusDate, 1) : addDays(focusDate, 7)),
    };
    const move = moves[e.key];
    if (!move || e.target !== e.currentTarget) return;
    e.preventDefault();
    moved.current = true;
    setFocusDate(move());
  };

  const weeks = Array.from({ length: days.length / 7 }, (_, w) => days.slice(w * 7, w * 7 + 7));
  const title = mode === "month" ? monthTitle(focusDate) : `Week of ${longDate(from)}`;

  return (
    <section aria-label="Calendar" className="ga-schedules-calendar">
      <div className="ga-schedules-toolbar">
        <div role="group" aria-label="Calendar view" className="ga-schedules-tabs">
          {(["month", "week"] as const).map((m) => (
            <button key={m} type="button" className="ga-schedules-tabs__tab" aria-pressed={mode === m} onClick={() => setMode(m)}>
              {m === "month" ? "Month" : "Week"}
            </button>
          ))}
        </div>
        <Button variant="secondary" size="sm" onClick={() => step(-1)}>
          {mode === "month" ? "Previous month" : "Previous week"}
        </Button>
        <Button variant="secondary" size="sm" onClick={() => setFocusDate(query.from)}>
          Back to start date
        </Button>
        <Button variant="secondary" size="sm" onClick={() => step(1)}>
          {mode === "month" ? "Next month" : "Next week"}
        </Button>
      </div>
      <h2 aria-live="polite">{title}</h2>
      {error ? (
        <ErrorPanel title="Could not load the calendar" message={error.message} code={error.code} onRetry={() => setTries((n) => n + 1)} />
      ) : null}
      {!data && !error ? <Spinner label="Loading the calendar" /> : null}
      {data?.truncated ? (
        <p role="status">Showing the first {data.items.length} occurrences. Narrow the filters to see the rest.</p>
      ) : null}
      <p className="ga-field__hint">Times are in each location's time zone. Use the arrow keys to move between days.</p>
      <table ref={grid} role="grid" aria-label={title} className="ga-schedules-calendar__grid">
        <thead>
          <tr>
            {DAY_NAMES.map((d) => (
              <th key={d} scope="col">
                {d}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {weeks.map((week) => (
            <tr key={week[0]}>
              {week.map((day) => {
                const list = byDate.get(day) ?? [];
                const outside = mode === "month" && !sameMonth(day, focusDate);
                return (
                  <td
                    key={day}
                    role="gridcell"
                    data-date={day}
                    tabIndex={day === focusDate ? 0 : -1}
                    aria-label={`${longDate(day)}, ${list.length} ${list.length === 1 ? "occurrence" : "occurrences"}`}
                    aria-selected={day === focusDate}
                    className={outside ? "ga-schedules-calendar__day is-outside" : "ga-schedules-calendar__day"}
                    onKeyDown={onKey}
                    onFocus={(e) => {
                      if (e.target === e.currentTarget && day !== focusDate) setFocusDate(day);
                    }}
                  >
                    <span aria-hidden="true" className="ga-schedules-calendar__date">
                      {Number(day.slice(8))}
                    </span>
                    <ul className="ga-schedules-calendar__items">
                      {list.map(({ item, time }) => (
                        <li key={item.id}>
                          <button
                            type="button"
                            className={`ga-schedules-calendar__item is-${item.status}`}
                            onClick={() => onOpen(item)}
                          >
                            {time} {item.title}, {item.locationName}, {STATUS_LABEL[item.status]}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
