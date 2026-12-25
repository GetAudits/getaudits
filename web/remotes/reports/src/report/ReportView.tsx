import { DateTimeText, formatDate, Score } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import type { AnswerItem, ReportModel, SectionOut } from "../api/generated/reports/types.gen";

/** Turns a stored logo id into an image URL (a short-lived link), or null while unknown. */
export type LogoSource = (logoId: string) => string | null;

type Props = { model: ReportModel; logoSrc?: LogoSource };

const pct = (value: number | null | undefined) => (value == null ? "Not scored" : `${value}%`);
const num = (value: number) => (Number.isInteger(value) ? String(value) : value.toFixed(1));

/**
 * The report of a submitted audit (FR-006-25), its parts in the order the report settings
 * choose. The PDF draws the same model with the same parts in the same order (AC-006-07).
 * Every text is rendered as text, never as markup.
 */
export function ReportView({ model, logoSrc }: Props) {
  const parts: Record<string, () => ReactNode> = {
    header: () => <Header model={model} logoSrc={logoSrc} />,
    history: () => <History model={model} />,
    summary: () => (
      <section aria-labelledby="ga-report-summary" className="ga-report__part">
        <h2 id="ga-report-summary">Summary</h2>
        <p>{model.summary}</p>
      </section>
    ),
    sections: () => <Sections sections={model.sections} />,
    failed: () => (
      <section aria-labelledby="ga-report-failed" className="ga-report__part">
        <h2 id="ga-report-failed">Failed answers</h2>
        {model.failed.length ? (
          <ul className="ga-report__answers">
            {model.failed.map((item) => (
              <Answer key={item.questionId} item={item} />
            ))}
          </ul>
        ) : (
          <p>No failed answers.</p>
        )}
      </section>
    ),
    answers: () => (
      <section aria-labelledby="ga-report-answers" className="ga-report__part">
        <h2 id="ga-report-answers">Answers</h2>
        {model.answers.map((group) => (
          <div key={group.sectionId} className="ga-report__group">
            <h3>
              {group.pageTitle ? `${group.pageTitle}: ` : ""}
              {group.sectionTitle}
            </h3>
            <ul className="ga-report__answers">
              {group.items.map((item) => (
                <Answer key={item.questionId} item={item} />
              ))}
            </ul>
          </div>
        ))}
      </section>
    ),
    actions: () => (
      <section aria-labelledby="ga-report-actions" className="ga-report__part">
        <h2 id="ga-report-actions">Actions</h2>
        {model.actions.length ? (
          <table className="ga-report__table">
            <caption className="ga-visually-hidden">Actions raised</caption>
            <thead>
              <tr>
                <th scope="col">Action</th>
                <th scope="col">Title</th>
                <th scope="col">Status</th>
                <th scope="col">Priority</th>
                <th scope="col">Due</th>
                <th scope="col">Assignees</th>
              </tr>
            </thead>
            <tbody>
              {model.actions.map((a) => (
                <tr key={a.actionId}>
                  <td>{a.number}</td>
                  <td>{a.title}</td>
                  <td>{a.status.replace("_", " ")}</td>
                  <td>{a.priority ?? "None"}</td>
                  <td>{a.dueAt ? <DateTimeText value={a.dueAt} timeZone={model.header.timeZone} /> : "None"}</td>
                  <td>{a.assignees.join(", ") || "None"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p>No actions were raised.</p>
        )}
      </section>
    ),
    setup: () => (
      <section aria-labelledby="ga-report-setup" className="ga-report__part">
        <h2 id="ga-report-setup">Setup</h2>
        {model.setup.length ? (
          <dl className="ga-report__facts">
            {model.setup.map((s) => (
              <div key={s.name}>
                <dt>{s.name}</dt>
                <dd>{s.value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p>No setup answers.</p>
        )}
      </section>
    ),
    confidentiality: () =>
      model.confidentiality ? (
        <section aria-label="Confidentiality" className="ga-report__part ga-report__confidential">
          <p>{model.confidentiality}</p>
        </section>
      ) : null,
  };
  return (
    <article className="ga-report" aria-label={`${model.title} ${model.reportNo}`}>
      {model.parts.map((part) => (
        <div key={part}>{parts[part]?.()}</div>
      ))}
    </article>
  );
}

function Header({ model, logoSrc }: Props) {
  const h = model.header;
  const address = h.address
    ? [h.address.street, h.address.city, h.address.state, h.address.postcode, h.address.country]
        .filter(Boolean)
        .join(", ")
    : "";
  const logo = (which: "primary" | "secondary") => {
    const l = model.logos[which];
    const src = l && logoSrc ? logoSrc(l.logoId) : null;
    return l && src ? (
      <img
        className={`ga-report__logo ga-report__logo--${l.placement ?? "left"}`}
        src={src}
        alt={`${which === "primary" ? "Primary" : "Secondary"} logo`}
      />
    ) : null;
  };
  return (
    <header className="ga-report__part">
      <div className="ga-report__logos">
        {logo("primary")}
        {logo("secondary")}
      </div>
      <h1 className="ga-report__title">{model.title}</h1>
      {model.description ? <p>{model.description}</p> : null}
      <div className="ga-report__score">
        <Score
          size="lg"
          value={model.score.percentage}
          marks={model.marks}
          detail={`${num(model.score.score)} of ${num(model.score.maxScore)}, ${model.score.ratingLabel}`}
        />
      </div>
      <dl className="ga-report__facts">
        <Fact label="Report">{model.reportNo}</Fact>
        <Fact label="Checklist">
          {h.checklistName} (version {h.versionNumber})
        </Fact>
        <Fact label="Company">{h.companyName}</Fact>
        <Fact label="Location">
          {h.locationName}
          {h.locationCode ? ` (${h.locationCode})` : ""}
        </Fact>
        {address ? <Fact label="Address">{address}</Fact> : null}
        <Fact label="Audit date">{formatDate(h.auditDate)}</Fact>
        <Fact label="Submitted">
          <DateTimeText value={h.submittedAt} timeZone={h.timeZone} />
        </Fact>
        <Fact label="Auditor">{h.auditorName}</Fact>
        <Fact label="Failed">{model.score.failedCount}</Fact>
      </dl>
    </header>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function History({ model }: { model: ReportModel }) {
  return (
    <section aria-labelledby="ga-report-history" className="ga-report__part">
      <h2 id="ga-report-history">Score history</h2>
      <table className="ga-report__table">
        <caption className="ga-visually-hidden">Last scores of this checklist at this location</caption>
        <thead>
          <tr>
            <th scope="col">Report</th>
            <th scope="col">Audit date</th>
            <th scope="col">Score</th>
            <th scope="col">Rating</th>
          </tr>
        </thead>
        <tbody>
          {model.history.map((p) => (
            <tr key={p.auditId} aria-current={p.current ? "true" : undefined}>
              <td>
                {p.reportNo}
                {p.current ? " (this audit)" : ""}
              </td>
              <td>{formatDate(p.auditDate)}</td>
              <td>{pct(p.percentage)}</td>
              <td>{p.rating ? p.rating.replace("_", " ") : "None"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const CHART = { width: 560, height: 200, pad: 32 };

/** Score by section: a bar chart (decorative, hidden from screen readers) and the same numbers
 * in a table, so nothing is shown by the chart alone. */
function Sections({ sections }: { sections: SectionOut[] }) {
  const { width, height, pad } = CHART;
  const slot = sections.length ? (width - pad) / sections.length : 0;
  const bar = Math.min(48, slot * 0.6);
  const plot = height - pad;
  return (
    <section aria-labelledby="ga-report-sections" className="ga-report__part">
      <h2 id="ga-report-sections">Score by section</h2>
      {sections.length ? (
        <svg
          className="ga-report__chart"
          viewBox={`0 0 ${width} ${height}`}
          role="presentation"
          aria-hidden="true"
          focusable="false"
        >
          {[0, 50, 100].map((tick) => (
            <g key={tick}>
              <line x1={pad} x2={width} y1={plot - (plot * tick) / 100} y2={plot - (plot * tick) / 100} className="ga-report__grid" />
              <text x={pad - 4} y={plot - (plot * tick) / 100 + 4} textAnchor="end" className="ga-report__axis">
                {tick}
              </text>
            </g>
          ))}
          {sections.map((s, i) => {
            const value = s.percentage ?? 0;
            const h = (plot * value) / 100;
            const x = pad + slot * i + (slot - bar) / 2;
            return <rect key={s.sectionId} x={x} y={plot - h} width={bar} height={h} className="ga-report__bar" />;
          })}
        </svg>
      ) : null}
      <table className="ga-report__table">
        <caption className="ga-visually-hidden">Score by section</caption>
        <thead>
          <tr>
            <th scope="col">Section</th>
            <th scope="col">Actual</th>
            <th scope="col">Target</th>
            <th scope="col">Score</th>
          </tr>
        </thead>
        <tbody>
          {sections.map((s) => (
            <tr key={s.sectionId}>
              <td>{s.title}</td>
              <td>{num(s.score)}</td>
              <td>{num(s.maxScore)}</td>
              <td>{pct(s.percentage)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Answer({ item }: { item: AnswerItem }) {
  return (
    <li className={item.failed ? "ga-report__answer ga-report__answer--failed" : "ga-report__answer"}>
      <p className="ga-report__question">{item.text}</p>
      <p>
        {item.answer}
        {item.failed ? <span className="ga-report__flag"> (failed)</span> : null}
      </p>
      {item.note ? <p className="ga-report__note">Note: {item.note}</p> : null}
      {item.files.length ? (
        <ul className="ga-report__files">
          {item.files.map((f) =>
            f.kind === "photo" && f.url ? (
              <li key={f.id}>
                <img className="ga-report__photo" src={f.url} alt={`Photo: ${f.fileName}`} loading="lazy" />
              </li>
            ) : (
              <li key={f.id}>{f.url ? <a href={f.url}>{f.fileName}</a> : f.fileName}</li>
            ),
          )}
        </ul>
      ) : null}
    </li>
  );
}
