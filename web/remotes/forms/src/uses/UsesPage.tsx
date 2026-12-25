import { Button, EmptyState, PageHeader, Spinner } from "@getaudits/ui-kit";
import { ConnectionMap } from "@getaudits/ui-parts/connection-map";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { useFormsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import { getChecklistApiFormsChecklistsChecklistIdGet } from "../api/generated/forms/sdk.gen";
import type { ChecklistOut } from "../library/checklistsApi";
import { useUses, type UseKind } from "./usesApi";
import { ABOUT, MAIN, usesMap } from "./usesMap";

/** Where one checklist is used (028): what starts it, and what happens after it is submitted. */
export function UsesPage({ libraryPath, builderPath }: { libraryPath: string; builderPath: (id: string) => string }) {
  const { id = "" } = useParams();
  const client = useFormsClient();
  const [checklist, setChecklist] = useState<ChecklistOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState(MAIN);
  const { answers, retry } = useUses(id);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    unwrap(getChecklistApiFormsChecklistsChecklistIdGet({ client, signal: abort.signal, path: { checklist_id: id } })).then(setChecklist, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err).message);
    });
    return () => abort.abort();
  }, [client, id]);

  const map = useMemo(() => usesMap(checklist?.name ?? "", answers), [checklist, answers]);
  if (error) return <EmptyState title="Checklist not available" description={error} action={<Link to={libraryPath}>Back to the checklist builder</Link>} />;
  if (!checklist) return <Spinner label="Loading checklist" />;

  // A box that has gone, for example after trying again, gives way to the checklist itself.
  const node = map.columns.flatMap((c) => c.nodes).find((n) => n.id === selected);
  const on = node ? selected : MAIN;
  return (
    <>
      <PageHeader
        title={`Where ${checklist.name} is used`}
        description="What starts it, and what happens after someone submits it."
        actions={<Link className="ga-button" to={builderPath(id)}>Open the checklist</Link>}
      />
      <ConnectionMap label={`Uses of ${checklist.name}`} {...map} ordered selected={on} onSelect={setSelected} details={<Details id={on} checklist={checklist} title={node?.title ?? checklist.name} note={node?.note} retry={retry} />} />
    </>
  );
}

function Details({ id, checklist, title, note, retry }: { id: string; checklist: ChecklistOut; title: string; note?: string; retry: () => void }) {
  if (id === MAIN) {
    return (
      <>
        <h2>{checklist.name}</h2>
        <p>
          {checklist.publishedVersion ? `Version ${checklist.publishedVersion} is in use.` : "Not published yet, so nothing can start it."} {checklist.questionCount} {checklist.questionCount === 1 ? "question" : "questions"}.
        </p>
        <p>Choose a box to see what it does. A dashed box is something not set up, or that you cannot see.</p>
      </>
    );
  }
  const [kind, what] = id.split(":") as [UseKind, string];
  const about = ABOUT[kind];
  return (
    <>
      <h2>{title}</h2>
      {what === "none" ? (
        <>
          <p>{about.why}</p>
          <Link to={about.addTo}>{about.add}</Link>
        </>
      ) : what === "failed" ? (
        <Button size="sm" onClick={retry}>
          Try again
        </Button>
      ) : what === "hidden" ? (
        <p>These are outside your access. Ask an administrator if you need to know which they are.</p>
      ) : what === "loading" ? null : (
        <>
          {note ? <p>{note}</p> : null}
          <Link to={what === "more" ? about.page("").replace(/\/(edit)?$/, "") : about.page(what)}>Open {what === "more" ? `all ${about.many}` : `the ${about.one}`}</Link>
        </>
      )}
    </>
  );
}
