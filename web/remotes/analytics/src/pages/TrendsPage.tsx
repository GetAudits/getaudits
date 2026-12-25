import { useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, FilterSelect, Spinner, Switch, tabPanelProps, Tabs } from "@getaudits/ui-kit";
import { Card } from "@getaudits/ui-parts/card";
import { LineChart } from "../shared/LineChart";
import { useEffect, useState, type FormEvent } from "react";
import { Stat } from "../shared/Stat";
import { analyticsFetch } from "../api/client";
import type { TrendsOut } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { pct, periodLabel } from "../shared/format";
import { useChoiceParam, useTextParam } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

const INTERVALS = ["month", "week"] as const;
const PATTERNS = ["all", "failed", "passed", "na"] as const;
const VIEWS = ["chart", "table"] as const;
const MEASURES = ["share", "count"] as const;
const MEASURE_TITLES: Record<(typeof MEASURES)[number], string> = { share: "Share of answers", count: "Times picked" };
const PATTERN_LABELS: Record<(typeof PATTERNS)[number], string> = {
  all: "All",
  failed: "Failed",
  passed: "Passed",
  na: "Not applicable",
};

const CHART_LINES = 10;
const LEADING = 4;

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);
/** One decimal at most; null when nothing was answered, so the line breaks instead of touching 0. */
const shareOf = (count: number, total: number) => (total > 0 ? Number(((count / total) * 100).toFixed(1)) : null);

/** How often answer choices were picked per week or month, as a chart or a table (FR-007-12). */
export function TrendsPage() {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const [interval, setIntervalChoice] = useChoiceParam("interval", INTERVALS, "month");
  const [pattern, setPattern] = useChoiceParam("pattern", PATTERNS, "all");
  const [view, setView] = useChoiceParam("view", VIEWS, "chart");
  const [measure, setMeasure] = useChoiceParam("measure", MEASURES, "share");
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

  // Shares are of the answers counted here, so with a pattern or a search they add up to 100%.
  const totals = d ? d.periods.map((_, i) => sum(d.chart.map((s) => s.counts[i] ?? 0))) : [];
  const allPicked = sum(totals);

  const submitText = (e: FormEvent) => {
    e.preventDefault();
    setChoiceText(draftText);
  };

  return (
    <AnalyticsPage title="Trends" description="How often each answer was picked over time.">
      <div className="an-toolbar">
        <Switch
          label="Interval"
          options={[
            { value: "month", label: "By month" },
            { value: "week", label: "By week" },
          ]}
          value={interval}
          onChange={setIntervalChoice}
        />
        <FilterSelect
          label="Choice pattern"
          unsetValue={PATTERNS[0]}
          value={pattern}
          options={PATTERNS.map((p) => ({ value: p, label: PATTERN_LABELS[p] }))}
          onChange={(e) => setPattern(e.target.value as (typeof PATTERNS)[number])}
        />
        <form className="an-toolbar an-toolbar--inline" onSubmit={submitText} role="search" aria-label="Search choices">
          <input
            className="ga-input"
            type="search"
            aria-label="Choice text"
            placeholder="Find an answer"
            value={draftText}
            maxLength={100}
            onChange={(e) => setDraftText(e.target.value)}
          />
          <Button type="submit" variant="secondary">Search</Button>
        </form>
      </div>
      {d && allPicked ? (
        <div className="an-stats">
          {d.series.slice(0, LEADING).map((s) => {
            const picked = sum(s.counts);
            return <Stat key={s.label} label={s.label} value={`${shareOf(picked, allPicked)}%`} change={`${picked} ${picked === 1 ? "time" : "times"}`} />;
          })}
        </div>
      ) : null}
      {/* The view switch sits on the card it changes (018 FR-018-11); the address keeps it. */}
      <Card
        title={`${MEASURE_TITLES[measure]} by ${shown}`}
        action={
          <div className="an-toolbar an-toolbar--inline">
          {view === "chart" ? (
            <Switch
              label="Measure"
              options={[
                { value: "share", label: "Share" },
                { value: "count", label: "Count" },
              ]}
              value={measure}
              onChange={setMeasure}
            />
          ) : null}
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
          </div>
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
                title={MEASURE_TITLES[measure]}
                titleHidden
                tableToggle={false}
                labels={labels}
                periodHeader={shown === "month" ? "Month" : "Week"}
                format={(v) => (measure === "share" ? `${v}%` : String(v))}
                max={measure === "share" ? 100 : undefined}
                series={d.chart.map((s) => ({
                  name: s.label,
                  points: measure === "share" ? s.counts.map((c, i) => shareOf(c, totals[i] ?? 0)) : s.counts,
                }))}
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
                    <th scope="col" className="an-num">Share</th>
                  </tr>
                </thead>
                <tbody>
                  {d.series.flatMap((s) =>
                    s.counts.map((count, i) => (
                      <tr key={`${s.label}-${d.periods[i]}`}>
                        <th scope="row">{s.label}</th>
                        <td>{labels[i]}</td>
                        <td className="an-num">{count}</td>
                        <td className="an-num">{pct(shareOf(count, totals[i] ?? 0))}</td>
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
