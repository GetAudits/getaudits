import { useCan } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  DataTable,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterButton,
  FilterSelect,
  PageHeader,
  Pagination,
  SearchBox,
  SelectField,
  Spinner,
  Status,
  Tabs,
  ViewSwitch,
  formatDate,
  rangeLabel,
  useListView,
  TextField,
  type Column,
} from "@getaudits/ui-kit";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { useMediaClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { facetsApiMediaFacetsGet, listItemsApiMediaItemsGet } from "../api/generated/media";
import type { Facets, MediaItem, MediaPage } from "../api/generated/media/types.gen";
import { MEDIA } from "../features";
import { useLookups } from "../shared/lookups";
import { KIND_LABEL, Thumb } from "../shared/Thumb";
import { inZone } from "../shared/time";
import { ACTION_STATUSES, activeCount, filtersUsed, NO_FILTERS, toQuery, type Filters, type Sort, type Tab, type ThumbSize } from "./query";
import { MAX_ITEMS, ReportDialog } from "./ReportDialog";

const PAGE_SIZE = 24;
const SIZES = [24, 48, 96];
const NO_FACETS: Facets = { checklists: [], companies: [], departmentIds: [], locations: [], people: [], questions: [], tagIds: [] };

const any = (label: string) => ({ value: "", label });
const named = (list: { id: string; name: string }[]) => list.map((n) => ({ value: n.id, label: n.name }));

/** Where the file came from, in words: the audit report number or the action title. */
function origin(item: MediaItem): string {
  if (item.source === "audit") return item.reportNo ? `Audit ${item.reportNo}` : "Audit";
  return item.recordTitle ? `Action ${item.recordTitle}` : "Action";
}

/**
 * The media gallery (FR-009-10, FR-009-11): every photo, video and document from audits and
 * actions in the person's scope, with tabs, search, filters, cards or a list, and a selection
 * that becomes a media report.
 */
export function GalleryPage({ root }: { root: string }) {
  const client = useMediaClient();
  const canCreate = useCan(MEDIA.create);
  const lookups = useLookups();
  const [tab, setTab] = useState<Tab>("all");
  const [sort, setSort] = useState<Sort>("newest");
  const [view, setView] = useListView("Media", "grid");
  const [thumb, setThumb] = useState<ThumbSize>("medium");
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(PAGE_SIZE);
  const [data, setData] = useState<MediaPage | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [facets, setFacets] = useState<Facets>(NO_FACETS);
  const [selected, setSelected] = useState<Map<string, MediaItem>>(new Map());
  const [making, setMaking] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    unwrap(facetsApiMediaFacetsGet({ client, signal: abort.signal })).then(setFacets, () => {
      // Without facets the pick lists are empty; search and the other filters still work.
    });
    return () => abort.abort();
  }, [client]);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    setLoading(true);
    unwrap(listItemsApiMediaItemsGet({ client, signal: abort.signal, query: toQuery(filters, tab, sort, page, size) })).then(
      (res) => {
        setData(res);
        setLoading(false);
      },
      (err: unknown) => {
        if (isAbort(err)) return;
        setError(problemOf(err));
        setLoading(false);
      },
    );
    return () => abort.abort();
  }, [client, filters, tab, sort, page, size, attempt]);

  function change(patch: Partial<Filters>) {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(1);
  }

  function toggle(item: MediaItem, on: boolean) {
    setSelected((s) => {
      const next = new Map(s);
      if (on) next.set(item.id, item);
      else next.delete(item.id);
      return next;
    });
  }

  const rows = data?.items ?? [];
  const allOnPage = rows.length > 0 && rows.every((r) => selected.has(r.id));
  function togglePage() {
    setSelected((s) => {
      const next = new Map(s);
      for (const r of rows) {
        if (allOnPage) next.delete(r.id);
        else next.set(r.id, r);
      }
      return next;
    });
  }

  const nameOf = useMemo(() => {
    const lists: Partial<Record<keyof Filters, { id: string; name: string }[]>> = {
      companyId: facets.companies,
      locationId: facets.locations,
      checklistId: facets.checklists,
      questionId: facets.questions,
      capturedBy: facets.people,
      auditorId: facets.people,
    };
    return (key: keyof Filters, value: string) => {
      if (key === "departmentId") return lookups.department(value);
      if (key === "tagId") return lookups.tag(value);
      return lists[key]?.find((n) => n.id === value)?.name ?? value;
    };
  }, [facets, lookups]);

  const pick = (key: keyof Filters, label: string, options: { value: string; label: string }[]) => (
    <SelectField
      id={`media-${key}`}
      label={label}
      options={[any("Any"), ...options]}
      value={String(filters[key])}
      onChange={(e) => change({ [key]: e.target.value } as Partial<Filters>)}
    />
  );
  const text = (key: keyof Filters, label: string, type = "text", extra: Record<string, string> = {}) => (
    <TextField
      id={`media-${key}`}
      label={label}
      type={type}
      value={String(filters[key])}
      onChange={(e) => change({ [key]: e.target.value } as Partial<Filters>)}
      {...extra}
    />
  );

  const columns: Column<MediaItem>[] = [
    {
      key: "select",
      header: "Select",
      render: (r) => <Checkbox label={`Select ${r.fileName}`} checked={selected.has(r.id)} onChange={(e) => toggle(r, e.target.checked)} />,
    },
    { key: "file", header: "File", render: (r) => (
        <Link className="ga-media-row" aria-label={r.fileName} to={`${root}items/${r.id}`}>
          <Thumb item={r} />
          {r.fileName}
        </Link>
      ) },
    { key: "kind", header: "Type", render: (r) => KIND_LABEL[r.kind] },
    { key: "from", header: "From", render: (r) => origin(r) },
    { key: "question", header: "Question", render: (r) => r.questionText ?? "None" },
    { key: "where", header: "Location", render: (r) => r.locationName ?? "None" },
    { key: "by", header: "Captured or uploaded by", render: (r) => r.capturedByName ?? "Unknown" },
    { key: "at", header: "Captured", render: (r) => inZone(r.capturedAt, r.timeZone) },
    { key: "failed", header: "Result", render: (r) => (r.failed ? <Status tone="bad">Failed</Status> : null) },
  ];

  const counts = data?.counts;
  return (
    <section className="ga-media">
      <PageHeader
        title="Media gallery"
        description="Photos, videos and documents from audits and actions you can see."
        actions={<Link className="ga-button ga-button--secondary" to={`${root}reports`}>Media reports</Link>}
      />
      <div className="ga-media-bar">
        <Tabs
          label="Media types"
          idPrefix="media"
          variant="segmented"
          tabs={[
            { key: "all", label: "All", count: counts?.all },
            { key: "photo", label: "Photos", count: counts?.photo },
            { key: "video", label: "Videos", count: counts?.video },
            { key: "document", label: "Documents", count: counts?.document },
          ]}
          value={tab}
          onChange={(t) => {
            setTab(t);
            setPage(1);
          }}
        />
        <ViewSwitch view={view} onChange={setView} />
      </div>
      <div id="media-panel" role="tabpanel" aria-labelledby={`media-tab-${tab}`}>
        <FilterBar
          label="Media filters"
          search={<SearchBox label="Search media" placeholder="File, question, comment or report number" defaultValue={filters.q} onSearch={(q) => change({ q })} />}
          resultCount={data?.total}
          resultLabel={(n) => `${n} ${n === 1 ? "file" : "files"}`}
          activeCount={activeCount(filters)}
          onClear={() => {
            setFilters((f) => ({ ...NO_FILTERS, q: f.q }));
            setPage(1);
          }}
          moreCount={activeCount({ ...filters, dateFrom: "", dateTo: "", locationId: "" })}
          more={
            <>
              {pick("source", "Source", [
                { value: "audit", label: "Audits" },
                { value: "action", label: "Actions" },
              ])}
              {text("reportNo", "Report number")}
              {pick("companyId", "Company", named(facets.companies))}
              {pick("checklistId", "Checklist", named(facets.checklists))}
              {pick(
                "departmentId",
                "Department",
                facets.departmentIds.map((id) => ({ value: id, label: lookups.department(id) })),
              )}
              {pick("questionId", "Question", named(facets.questions))}
              {pick(
                "tagId",
                "Question tag",
                facets.tagIds.map((id) => ({ value: id, label: lookups.tag(id) })),
              )}
              {pick("capturedBy", "Captured or uploaded by", named(facets.people))}
              {pick("auditorId", "Auditor", named(facets.people))}
              {pick("actionStatus", "Action status", ACTION_STATUSES.map((s) => ({ value: s.value, label: s.label })))}
              {text("scoreMin", "Lowest score (%)", "number", { min: "0", max: "100" })}
              {text("scoreMax", "Highest score (%)", "number", { min: "0", max: "100" })}
              {text("answer", "Answer")}
              <Checkbox label="Failed questions only" checked={filters.failedOnly} onChange={(e) => change({ failedOnly: e.target.checked })} />
              <Checkbox label="Has comments" checked={filters.hasComment} onChange={(e) => change({ hasComment: e.target.checked })} />
            </>
          }
        >
          <FilterButton label="Dates" summary={rangeLabel(filters.dateFrom, filters.dateTo, formatDate)}>
            {text("dateFrom", "From", "date")}
            {text("dateTo", "To", "date")}
          </FilterButton>
          <FilterSelect
            id="media-locationId"
            label="Location"
            options={[any("Any"), ...named(facets.locations)]}
            value={filters.locationId}
            onChange={(e) => change({ locationId: e.target.value })}
          />
          <FilterSelect
            id="media-sort"
            label="Sort"
            unsetValue="newest"
            options={[
              { value: "newest", label: "Newest first" },
              { value: "oldest", label: "Oldest first" },
            ]}
            value={sort}
            onChange={(e) => {
              setSort(e.target.value as Sort);
              setPage(1);
            }}
          />
          {view === "grid" ? (
            <FilterSelect
              id="media-thumb"
              label="Thumbnail size"
              unsetValue="medium"
              options={[
                { value: "small", label: "Small" },
                { value: "medium", label: "Medium" },
                { value: "large", label: "Large" },
              ]}
              value={thumb}
              onChange={(e) => setThumb(e.target.value as ThumbSize)}
            />
          ) : null}
        </FilterBar>
        <div className="ga-media-select-bar" data-none={selected.size === 0} aria-live="polite">
          <span>{selected.size === 1 ? "1 item selected" : `${selected.size} items selected`}</span>
          <Button variant="secondary" size="sm" onClick={togglePage} disabled={rows.length === 0}>
            {allOnPage ? "Clear this page" : "Select this page"}
          </Button>
          {selected.size > 0 ? (
            <Button variant="ghost" size="sm" onClick={() => setSelected(new Map())}>
              Clear selection
            </Button>
          ) : null}
          {canCreate ? (
            <Button size="sm" onClick={() => setMaking(true)} disabled={selected.size === 0 || selected.size > MAX_ITEMS}>
              Make media report
            </Button>
          ) : null}
          {selected.size > MAX_ITEMS ? <span role="alert">A media report holds at most {MAX_ITEMS} items.</span> : null}
        </div>
        {error ? (
          <ErrorPanel title="Could not load the media gallery" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
        ) : view === "list" ? (
          <DataTable
            caption="Media"
            views={false}
            columns={columns}
            rows={rows}
            getRowId={(r) => r.id}
            page={page}
            size={size}
            total={data?.total ?? 0}
            loading={loading}
            sizeOptions={SIZES}
            onChange={(q) => {
              setPage(q.page);
              setSize(q.size);
            }}
            emptyState={<p>No media matches these filters.</p>}
          />
        ) : loading && !data ? (
          <Spinner label="Loading media" />
        ) : rows.length === 0 ? (
          <EmptyState title="No media found" description="No media matches these filters." />
        ) : (
          <>
            <ul className={`ga-media-grid ga-media-grid--${thumb}`} aria-label="Media" aria-busy={loading}>
              {rows.map((r) => (
                <li key={r.id} className="ga-media-card" data-selected={selected.has(r.id)}>
                  <Link to={`${root}items/${r.id}`} aria-label={`Open ${r.fileName}`}>
                    <Thumb item={r} />
                    {r.failed ? (
                      <span className="ga-media-card__flag">
                        <Status tone="bad">Failed</Status>
                      </span>
                    ) : null}
                  </Link>
                  <span className="ga-media-card__title">{r.fileName}</span>
                  <p className="ga-media-card__meta">
                    {KIND_LABEL[r.kind]} from {origin(r)}
                    {r.failed ? ", failed question" : ""}
                  </p>
                  {r.questionText ? <p className="ga-media-card__meta">{r.questionText}</p> : null}
                  <p className="ga-media-card__meta">{inZone(r.capturedAt, r.timeZone)}</p>
                  <Checkbox label={`Select ${r.fileName}`} checked={selected.has(r.id)} onChange={(e) => toggle(r, e.target.checked)} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              size={size}
              total={data?.total ?? 0}
              sizeOptions={SIZES}
              label="Media pages"
              onChange={(p, s) => {
                setPage(p);
                setSize(s);
              }}
            />
          </>
        )}
      </div>
      <ReportDialog
        open={making}
        root={root}
        items={[...selected.values()]}
        filters={filtersUsed(filters, nameOf)}
        onClose={() => setMaking(false)}
        onMade={() => {
          setMaking(false);
          setSelected(new Map());
        }}
      />
    </section>
  );
}
