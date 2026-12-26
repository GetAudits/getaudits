import { can, useHost } from "@getaudits/host-contract";
import { AuditStrip, formatDate } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { buildAreas, pagesOf } from "../menu/areas";
import { useMenu } from "../menu/useMenu";
import "./areasPage.css";

/** What each screen is for, by its menu id (025 FR-025-02). A test names any screen missing here. */
export const ABOUT: Record<string, string> = {
  "analytics/brief": "What needs you today",
  "actions/mine": "Assigned to you",
  "notifications/": "Read and unread",
  "copilot/": "Ask about your audits",
  "notifications/preferences": "What reaches you, and how",
  account: "Your details and password",
  "support/": "Ask the GetAudits team",
  "support/overview": "What needs a decision",
  "support/customers": "Plans, people and health",
  "joining/staff": "Companies and colleagues",
  "joining/invitations": "Who has been asked to join",
  "joining/settings": "How long links work, and who may be asked",
  "support/inbox": "Questions from customers",
  "support/people": "Someone cannot sign in",
  "support/announcements": "Messages to customers",
  "support/team": "Who can open these pages",
  "support/log": "What our staff did",
  audits: "Each with its strip",
  schedules: "Who audits what, and when",
  "workflows/approvals": "Waiting for a decision",
  "configuration/group-audits": "Several checklists, one visit",
  "media/": "Photos, videos and documents",
  "reports/": "Tables to download",
  "media/reports": "PDFs from the gallery",
  "reports/settings": "Logo, parts and wording",
  "actions/": "What was raised, and by whom",
  "actions/extensions": "More time, yes or no",
  "actions/schedules": "Tasks that repeat",
  "actions/assignees": "Who gets what",
  "actions/settings": "Priorities, evidence and review",
  "forms/get-started": "Three ways to begin",
  "forms/": "Drafts and published",
  "forms/checklists": "Departments, tags and owner",
  "forms/templates": "Ready made, by industry",
  "forms/get-started/learn": "Short reads",
  "forms/get-started/requests": "Checklists you asked for",
  "workflows/": "Who signs off",
  "analytics/performance": "Locations by week",
  "analytics/": "The last 30 days",
  "analytics/dashboard": "Question by question",
  "analytics/summary": "By location or checklist",
  "analytics/trends": "Answers over time",
  "analytics/performance/auditors": "Auditor by auditor",
  "analytics/management": "Managers and their teams",
  "analytics/actions": "Every action raised",
  "analytics/incidents": "Type and severity",
  "analytics/incidents/summary": "Incident counts",
  "analytics/insights": "Module by module",
  "analytics/search": "Audits by condition",
  "analytics/search/answers": "Answers by words",
  "analytics/export": "Excel or CSV",
  "analytics/settings": "Targets and scoring",
  "configuration/locations": "Where audits happen",
  "configuration/companies": "The legal entities",
  "configuration/hierarchy": "Regions and areas",
  "configuration/departments": "Who the work is for",
  "configuration/users": "People and licences",
  "configuration/roles": "What a job may do",
  "configuration/permissions": "Which places and checklists",
  "configuration/people-seen": "Met on site",
  "configuration/custom-fields": "Extra details to record",
  "configuration/associations": "Which fields go where",
  "configuration/tags": "Shared labels",
  "notifications/system": "Sent by GetAudits",
  "notifications/custom": "Your own triggers",
  "notifications/templates": "The words in each email",
  "notifications/rules": "Who gets a report",
  "notifications/channels": "Email and other routes",
  "notifications/broadcasts": "A message to everyone",
  "notifications/deliveries": "Sent and failed",
  "configuration/governance": "Sign-in, dates and privacy",
  "configuration/sessions": "End a lost phone's session",
  "configuration/past-changes": "Undo a change to many",
  "configuration/audit-trail": "Every change",
  "analytics/configuration-health": "Gaps to fix",
  "configuration/billing": "Plan and invoices",
  "copilot/settings": "On, off and usage",
  "configuration/api-keys": "For other systems",
  "configuration/api-reference": "How to call it",
  "notifications/webhooks": "Tell another system",
};

type Entry = { id: string; label: string; href: string; about?: string };

/** Things to start, beside the screens of the Audits area (FR-025-04). */
const STARTS: (Entry & { module: string; action: string })[] = [
  { id: "start", module: "audits", action: "audit:portal:create", label: "Start an audit", href: "/audits/start", about: "Location or checklist first" },
  { id: "start-group", module: "audits", action: "audit:portal:create", label: "Start a group audit", href: "/audits/start-group", about: "All its checklists together" },
  { id: "new-schedule", module: "schedules", action: "schedule:portal:create", label: "New schedule", href: "/schedules/new", about: "Four steps" },
];

/** An example for people with no submitted audit yet: 44 questions, three of them failed. */
const EXAMPLE = "ppppfppppppp.pppppfppppnppp.pppppfpppp.ppppnppp";

type Latest = { id: string; marks: string; checklistName: string; locationName: string; auditDate: string };

/** The latest submitted audit the person may see; null when there is none or it cannot be read. */
function useLatestAudit(allowed: boolean): Latest | null | undefined {
  const { apiClient, company } = useHost();
  const [latest, setLatest] = useState<Latest | null>();
  useEffect(() => {
    if (!allowed) return setLatest(null);
    const abort = new AbortController();
    const query = new URLSearchParams({ status: "submitted", sort: "updatedAt", direction: "desc", size: "1", companyId: company.id });
    apiClient
      .fetch(`/api/audits/audits?${query.toString()}`, { signal: abort.signal })
      .then(async (res) => (res.ok ? ((await res.json()) as { items?: Latest[] }).items?.[0] : undefined))
      .catch(() => undefined)
      .then((row) => {
        if (!abort.signal.aborted) setLatest(row?.marks ? row : null);
      });
    return () => abort.abort();
  }, [apiClient, company.id, allowed]);
  return latest;
}

/** The home page (025): one audit drawn large, then every screen the person may open, by area. */
export default function AreasPage() {
  const { entitlement } = useHost();
  const { items } = useMenu();
  const areas = buildAreas(items);
  const has = (module: string) => items.some((m) => m.id === module);
  const latest = useLatestAudit(has("audits"));
  const starts = STARTS.filter((s) => has(s.module) && can(entitlement, s.action));
  const entries = (id: string, pages: Entry[]) => (id === "audits" ? [...starts, ...pages] : pages);
  const total = areas.reduce((n, a) => n + entries(a.id, pagesOf(a)).length, 0);

  return (
    <div className="ga-areas">
      <h1>GetAudits</h1>
      <p className="ga-areas__lead">
        {total
          ? `Everything you can open: ${total} screens in ${areas.length} areas.`
          : "No screens are available to you yet. Ask an administrator if you need access."}
      </p>
      <div className="ga-areas__strip">
        {latest === undefined ? null : (
          <>
            <AuditStrip marks={latest?.marks ?? EXAMPLE} size="lg" decorative={!latest} />
            <ul className="ga-areas__key" aria-label="What the marks mean">
              <li data-mark="p">Passed</li>
              <li data-mark="f">Failed</li>
              <li data-mark="n">Not applicable</li>
            </ul>
            <p>
              {latest ? (
                <>
                  The latest audit, one mark per question:{" "}
                  <Link to={`/audits/${latest.id}`}>
                    {latest.checklistName} at {latest.locationName}
                  </Link>
                  , {formatDate(latest.auditDate)}.
                </>
              ) : (
                "An example audit, one mark per question. Your latest audit shows here once one is submitted."
              )}
            </p>
          </>
        )}
      </div>
      <nav aria-label="All screens">
        {areas.map((area) => {
          const list = entries(area.id, pagesOf(area));
          return (
            <section key={area.id} className="ga-areas__area" aria-labelledby={`area-${area.id}`}>
              <h2 id={`area-${area.id}`}>
                {area.label} <span>{list.length}</span>
              </h2>
              <ul>
                {list.map((p) => (
                  <li key={p.id}>
                    <Link to={p.href}>
                      <strong>{p.label}</strong> <span>{p.about ?? ABOUT[p.id]}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </nav>
    </div>
  );
}
