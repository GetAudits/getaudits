import { useHost } from "@getaudits/host-contract";
import { Button, PageHeader, SelectField, TextArea, TextField, useToast, type Column } from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { askApiPlatformHelpRequestsPost, listRequestsApiPlatformHelpRequestsGet } from "../api/generated/sdk.gen";
import type { HelpRequestIn, HelpRequestOut } from "../api/generated/types.gen";
import { FormDialog } from "../shared/FormDialog";
import { PagedTable, type ListQuery } from "../shared/PagedTable";
import { usePagedList } from "../shared/usePagedList";
import { KINDS, MyState, options, When } from "../shared/words";

const FIRST: ListQuery = { page: 1, size: 25, search: "" };

/** Help (027 FR-027-01): ask GetAudits, and follow what was asked before. */
export function HelpPage({ root }: { root: string }) {
  const client = usePlatformClient();
  const { session } = useHost();
  // The host's Help link says which page the person was on.
  const [params] = useSearchParams();
  const from = params.get("from");
  const [asking, setAsking] = useState(false);
  const load = useCallback(
    (q: ListQuery, signal: AbortSignal) => unwrap(listRequestsApiPlatformHelpRequestsGet({ client, signal, query: { page: q.page, size: q.size } })),
    [client],
  );
  const list = usePagedList<HelpRequestOut, ListQuery>(FIRST, load);
  const columns: Column<HelpRequestOut>[] = [
    {
      key: "title",
      header: "Request",
      render: (r) => (
        <>
          <Link to={`${root}requests/${r.id}`}>{r.title}</Link>
          <span className="sp-sub">
            HR-{r.number}, {KINDS[r.kind].toLowerCase()}
          </span>
        </>
      ),
    },
    ...(session.owner ? [{ key: "askedBy", header: "Asked by" }] : []),
    { key: "updatedAt", header: "Updated", nowrap: true, render: (r) => <When value={r.updatedAt} /> },
    { key: "status", header: "Status", render: (r) => <MyState status={r.status} /> },
  ];
  return (
    <>
      <PageHeader
        title="Help"
        description="Ask the GetAudits team. The answer comes here and to your email."
        actions={
          <Button variant="primary" onClick={() => setAsking(true)}>
            Ask support
          </Button>
        }
      />
      <h2 className="sp-heading">{session.owner ? "Your organisation's requests" : "Your requests"}</h2>
      <PagedTable
        caption={session.owner ? "Your organisation's requests" : "Your requests"}
        list={list}
        columns={columns}
        rowId={(r) => r.id}
        empty={{ title: "Nothing asked yet", description: "Press Ask support and tell us what you are trying to do." }}
      />
      {asking ? <AskDialog root={root} page={from} onClose={() => setAsking(false)} /> : null}
    </>
  );
}

function AskDialog({ root, page, onClose }: { root: string; page: string | null; onClose: () => void }) {
  const client = usePlatformClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [draft, setDraft] = useState<HelpRequestIn>({ kind: "how_to", title: "", body: "" });
  const [checked, setChecked] = useState(false);
  const set = (patch: Partial<HelpRequestIn>) => setDraft((d) => ({ ...d, ...patch }));
  const missing = (value: string, words: string) => (checked && !value.trim() ? words : undefined);
  async function save() {
    setChecked(true);
    if (!draft.title.trim() || !draft.body.trim()) return false;
    const made = await unwrap(askApiPlatformHelpRequestsPost({ client, body: { ...draft, page: page?.slice(0, 200) } }));
    toast.show({ message: `Sent. Your request is HR-${made.number}.`, tone: "success" });
    navigate(`${root}requests/${made.id}`);
  }
  return (
    <FormDialog title="Ask support" save="Send" onSave={save} onClose={onClose}>
      {(errorOf) => (
        <>
          <SelectField label="What is it about?" options={options(KINDS)} value={draft.kind} onChange={(e) => set({ kind: e.target.value as HelpRequestIn["kind"] })} />
          <TextField label="In a few words" required maxLength={120} value={draft.title} error={errorOf("title") ?? missing(draft.title, "Say what you need in a few words.")} onChange={(e) => set({ title: e.target.value })} />
          <TextArea
            label="Tell us more"
            hint="What were you trying to do, and what happened? Do not include passwords."
            required
            rows={6}
            maxLength={5000}
            value={draft.body}
            error={errorOf("body") ?? missing(draft.body, "Tell us a little more.")}
            onChange={(e) => set({ body: e.target.value })}
          />
          {page ? <p className="ga-hint">We also send the page you were on: {page}</p> : null}
        </>
      )}
    </FormDialog>
  );
}
