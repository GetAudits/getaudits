import { useHost } from "@getaudits/host-contract";
import { Button, Card, EmptyState, ErrorPanel, SelectField, Spinner, tabPanelProps, Tabs, TextField } from "@getaudits/ui-kit";
import { LineChart } from "../shared/LineChart";
import { useEffect, useState, type FormEvent } from "react";
import { analyticsFetch } from "../api/client";
import type { TrendsOut } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { periodLabel } from "../shared/format";
import { useChoiceParam, useTextParam } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

const INTERVALS = ["month", "week"] as const;
const PATTERNS = ["all", "failed", "passed", "na"] as const;
const VIEWS = ["chart", "table"] as const;
const PATTERN_LABELS: Record<(typeof PATTERNS)[number], string> = {
  all: "All",
  failed: "Failed",
  passed: "Passed",
  na: "Not applicable",
};

/** How often answer choices were picked per week or month, as a chart or a table (FR-007-12). */
const CHART_LINES = 10;

export function TrendsPage() {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const [interval, setIntervalChoice] = useChoiceParam("interval", INTERVALS, "month");
  const [pattern, setPattern] = useChoiceParam("pattern", PATTERNS, "all");
  const [view, setView] = useChoiceParam("view", VIEWS, "chart");
  const [choiceText, setChoiceText] = useTextParam("choiceText");
  const [draftText, setDraftText] = useState(choiceText);
  useEffect(() => setDraftText(choiceText), [choiceText]);
  const q = query({ interval, pattern, choiceText: choiceText || undefined });
  const result = useResource((signal) => analyticsFetch<TrendsOut>(apiClient, "/trends", { query: q, signal }), q);
  const d = result.data;
  // Label the data with the interval it was counted by, not the one just chosen, so a
  // response still loading is never shown under the wrong periods (CodeAnt review, PR #366).
  const shown: "month" | "week" = d?.interval === "week" ? "week" : "month";
  const labels = d ? d.periods.map((p) => periodLabel(p, shown)) : [];
  // The service draws the 10 most picked choices and adds Other only when more exist, so an
  // 11th line means the rest were grouped (CodeAnt review, PR #368).
  const grouped = d ? d.chart.length > CHART_LINES : false;

  const submitText = (e: FormEvent) => {
    e.preventDefault();
    setChoiceText(draftText);
  };

  return (
    <AnalyticsPage title="Trends" description="How often each answer was picked over time.">
      <div className="an-toolbar">
        <SelectField
          label="Interval"
          value={interval}
          options={[
            { value: "month", label: "Month" },
            { value: "week", label: "Week" },
          ]}
          onChange={(e) => setIntervalChoice(e.target.value as (typeof INTERVALS)[number])}
        />
        <SelectField
          label="Choice pattern"
          value={pattern}
          options={PATTERNS.map((p) => ({ value: p, label: PATTERN_LABELS[p] }))}
          onChange={(e) => setPattern(e.target.value as (typeof PATTERNS)[number])}
        />
        <form className="an-toolbar an-toolbar--inline" onSubmit={submitText} role="search" aria-label="Search choices">
          <TextField label="Choice text" value={draftText} maxLength={100} onChange={(e) => setDraftText(e.target.value)} />
          <Button type="submit">Search</Button>
        </form>
      </div>
      {/* The view switch sits on the card it changes (018 FR-018-11); the address keeps it. */}
      <Card
        title="Times picked"
        action={
          <Tabs
            label="View"
            idPrefix="an-trends-view"
            variant="segmented"
            tabs={[
              { key: "chart", label: "Chart" },
              { key: "table", label: "Table" },
            ]}
            value={view}
            onChange={setView}
          />
        }
      >
        <div {...tabPanelProps("an-trends-view", view)}>
          {result.status === "error" && !d ? (
            <ErrorPanel title="The trends could not be loaded" message={result.message} onRetry={result.reload} />
          ) : !d ? (
            <Spinner label="Loading the trends" />
          ) : d.series.length === 0 ? (
            <EmptyState title="No answers for these filters" />
          ) : view === "chart" ? (
            <>
              {grouped ? <p className="an-notice">The 10 most picked choices are drawn; the rest are grouped as Other.</p> : null}
              {d.truncated ? <p className="an-notice">Only the most picked choices are counted. Narrow the filters to see the rest.</p> : null}
              <LineChart
                title="Times picked"
                labels={labels}
                periodHeader={shown === "month" ? "Month" : "Week"}
                series={d.chart.map((s) => ({ name: s.label, points: s.counts }))}
              />
            </>
          ) : (
            <div className="an-table-wrap">
              <table className="ga-table">
                <caption className="ga-visually-hidden">Times each choice was picked per {shown}</caption>
                <thead>
                  <tr>
                    <th scope="col">Choice</th>
                    <th scope="col">{shown === "month" ? "Month" : "Week"}</th>
                    <th scope="col" className="an-num">Times picked</th>
                  </tr>
                </thead>
                <tbody>
                  {d.series.flatMap((s) =>
                    s.counts.map((count, i) => (
                      <tr key={`${s.label}-${d.periods[i]}`}>
                        <th scope="row">{s.label}</th>
                        <td>{labels[i]}</td>
                        <td className="an-num">{count}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </Card>
    </AnalyticsPage>
  );
}
