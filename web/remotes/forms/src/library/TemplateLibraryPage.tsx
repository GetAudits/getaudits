import { DataTable, EmptyState, ErrorPanel, FilterBar, PageHeader, Pagination, SearchBox, useListView, ViewSwitch } from "@getaudits/ui-kit";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useFormsClient } from "../api/client";
import { isAbort } from "../api/errors";
import { usePagedList } from "../shared/usePagedList";
import {
  countsOf,
  DEFAULT_TEMPLATE_QUERY,
  listIndustries,
  listTemplates,
  STANDARD_NOTE,
  type IndustryOut,
  type TemplateCard,
  type TemplateQuery,
} from "./templatesApi";

type Props = {
  /** Where one template opens, for example `/forms/templates/<id>`. */
  templatePath: (id: string) => string;
  /** Industry shown when the URL names none, for example the tenant's own (FR-008-04). */
  defaultIndustry?: string;
  /** Inside another page (get started): no page header of its own. */
  embedded?: boolean;
};

/**
 * Start from template: the read-only template library with an industry filter, search and
 * paging (FR-008-09, 10; AC-008-02). The industry comes from `?industry=`, so the get started
 * industry step can link straight to its templates and All industries clears it.
 */
export function TemplateLibraryPage({ templatePath, defaultIndustry = "", embedded = false }: Props) {
  const client = useFormsClient();
  const [params, setParams] = useSearchParams();
  const industry = params.get("industry") ?? defaultIndustry;
  const [industries, setIndustries] = useState<IndustryOut[]>([]);
  const [filterKey, setFilterKey] = useState(0);
  const [view, setView] = useListView("Template library", "grid");

  useEffect(() => {
    const abort = new AbortController();
    // The filter still works without the counts: a failed load leaves only "All industries".
    listIndustries(client, abort.signal).then(setIndustries, (err: unknown) => {
      if (!isAbort(err)) setIndustries([]);
    });
    return () => abort.abort();
  }, [client]);

  const initial = useMemo<TemplateQuery>(() => ({ ...DEFAULT_TEMPLATE_QUERY, industry }), [industry]);
  const load = useCallback((q: TemplateQuery, signal: AbortSignal) => listTemplates(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList<TemplateCard, TemplateQuery>(initial, load);

  // The URL is the source of the industry: keep the query in step when it changes (back button).
  useEffect(() => {
    if (query.industry !== industry) filter({ industry });
  }, [industry, query.industry, filter]);

  function chooseIndustry(next: string): void {
    const p = new URLSearchParams(params);
    // With a default industry, All industries is said in the URL as an empty value.
    if (next || defaultIndustry) p.set("industry", next);
    else p.delete("industry");
    setParams(p, { replace: true });
  }

  const rows = data?.items ?? [];
  const active = (query.search ? 1 : 0) + (query.industry ? 1 : 0);
  return (
    <>
      {embedded ? null : (
        <PageHeader title="Template library" description="Pick a ready made checklist for your industry, preview it, and make it your own." />
      )}
      <FilterBar
        activeCount={active}
        onClear={() => {
          setFilterKey((k) => k + 1);
          chooseIndustry("");
          reset();
        }}
        search={
          <SearchBox key={`search-${filterKey}`} label="Search templates" onSearch={(search) => filter({ search })} />
        }
      >
        <ViewSwitch view={view} onChange={setView} />
      </FilterBar>
      {/* Industries as chips (018 FR-018-12): one tap each; the row scrolls on a phone. */}
      <div className="ga-forms-industries" role="group" aria-label="Industry">
        <button type="button" className="ga-forms-industry" aria-pressed={!query.industry} onClick={() => chooseIndustry("")}>
          All industries
        </button>
        {industries.map((i) => (
          <button
            key={i.id}
            type="button"
            className="ga-forms-industry"
            aria-pressed={query.industry === i.id}
            onClick={() => chooseIndustry(i.id)}
          >
            {i.label} <span className="ga-forms-industry__count">{i.count}</span>
          </button>
        ))}
      </div>
      {error ? (
        <ErrorPanel title="Could not load the templates" message={error.message} onRetry={reload} />
      ) : view === "list" ? (
        <DataTable
          caption="Templates"
          views={false}
          columns={[
            { key: "name", header: "Name", render: (t) => <Link to={templatePath(t.id)}>{t.name}</Link> },
            { key: "industry", header: "Industry", render: (t) => t.industryLabel },
            { key: "description", header: "Description", render: (t) => t.description },
            { key: "contents", header: "Contents", render: countsOf },
          ]}
          rows={rows}
          getRowId={(t) => t.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          sizeOptions={[12, 24, 48]}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No templates match" description="Try another search or All industries." />}
        />
      ) : (
        <>
          <p className="ga-visually-hidden" role="status">
            {loading ? "Loading templates" : `${data?.total ?? 0} templates`}
          </p>
          <ul className="ga-forms-cards" aria-busy={loading}>
            {rows.map((t) => (
              <li key={t.id}>
                <TemplateCardView t={t} href={templatePath(t.id)} />
              </li>
            ))}
          </ul>
          {!loading && rows.length === 0 ? (
            <EmptyState title="No templates match" description="Try another search or All industries." />
          ) : null}
          <Pagination
            page={query.page}
            size={query.size}
            total={data?.total ?? 0}
            sizeOptions={[12, 24, 48]}
            label="Template pages"
            disabled={loading}
            onChange={setPage}
          />
        </>
      )}
    </>
  );
}

function TemplateCardView({ t, href }: { t: TemplateCard; href: string }) {
  return (
    <article className="ga-forms-card" aria-label={t.name}>
      <div className="ga-forms-card__head">
        <h2 className="ga-forms-card__title">
          <Link to={href}>{t.name}</Link>
        </h2>
      </div>
      <p className="ga-forms-card__meta">{t.industryLabel}</p>
      <p>{t.description}</p>
      <p className="ga-forms-card__meta">{countsOf(t)}</p>
      {t.standardNamed ? <p className="ga-forms-note">{STANDARD_NOTE}</p> : null}
    </article>
  );
}
