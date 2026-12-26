import { Button, ConfirmDialog, DataTable, Dialog, EmptyState, ErrorPanel, FilterBar, formatDate, SearchBox, Status, TextField, Tabs, tabPanelProps, useToast, type Column, type StatusTone } from "@getaudits/ui-kit";
import { useCallback, useState, type ReactNode } from "react";
import { problemOf } from "../api/errors";
import type { InvitationOut, InvitationPage, LinkOut, SentOut } from "../api/generated/joining/types.gen";
import { personName, placesWords, roleWords } from "../shared/words";
import { usePagedList, type PagedQuery } from "../shared/usePagedList";

export type State = InvitationOut["state"];
export type ListQuery = PagedQuery & { q: string; state: "" | State; kind: "" | InvitationOut["kind"] };

/** The calls behind one list: a company's own invitations, or those GetAudits sends. */
export type InvitationCalls = {
  page: (query: ListQuery, signal: AbortSignal) => Promise<InvitationPage>;
  sendAgain: (id: string) => Promise<SentOut>;
  link: (id: string) => Promise<LinkOut>;
  withdraw: (id: string) => Promise<InvitationOut>;
  confirm?: (id: string) => Promise<SentOut>;
};

const STATES: { key: "" | State; label: string }[] = [
  { key: "", label: "All" },
  { key: "waiting", label: "Waiting" },
  { key: "to_confirm", label: "To confirm" },
  { key: "accepted", label: "Joined" },
  { key: "expired", label: "Expired" },
  { key: "withdrawn", label: "Withdrawn" },
];
const TONE: Record<State, StatusTone | undefined> = { waiting: "run", to_confirm: "wait", accepted: "ok", expired: "wait", withdrawn: undefined };
const LABEL = Object.fromEntries(STATES.map((s) => [s.key, s.label])) as Record<State, string>;

/** How far it has got, in words (FR-033-06). */
function progress(i: InvitationOut): string {
  if (i.acceptedAt) return `Joined ${formatDate(i.acceptedAt)}`;
  if (i.state === "withdrawn") return "Stopped";
  if (i.state === "to_confirm") return "Another product owner must agree";
  if (i.openedAt) return `Opened ${formatDate(i.openedAt)}`;
  if (i.sentAt) return `Sent ${formatDate(i.sentAt)}, not opened`;
  return "No email was sent";
}

const START: ListQuery = { page: 1, size: 20, q: "", state: "", kind: "" };
const nameOf = (i: InvitationOut) => (i.kind === "company" ? (i.companyName ?? i.email) : personName(i.firstName, i.lastName) || i.email);

type Props = {
  calls: InvitationCalls;
  /** The staff list also names companies, trials and who must confirm. */
  staff?: { me: string; canConfirm: boolean };
  empty: ReactNode;
};

export function InvitationList({ calls, staff, empty }: Props) {
  const toast = useToast();
  const [counts, setCounts] = useState<Record<string, number>>({});
  const load = useCallback(
    async (query: ListQuery, signal: AbortSignal) => {
      const page = await calls.page(query, signal);
      setCounts(page.counts);
      return page;
    },
    [calls],
  );
  const list = usePagedList<InvitationOut, ListQuery>(START, load);
  const [withdrawing, setWithdrawing] = useState<InvitationOut | null>(null);
  const [linking, setLinking] = useState<InvitationOut | null>(null);
  const [link, setLink] = useState<LinkOut | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(work: () => Promise<void>) {
    setBusy(true);
    try {
      await work();
      list.reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
    setBusy(false);
  }
  const told = (sent: boolean, i: InvitationOut) => {
    toast.show(sent ? { message: `Sent to ${i.email}. Earlier links no longer work.`, tone: "success" } : { message: "The email could not be sent. Copy a link and pass it on instead.", tone: "error" });
  };

  const columns: Column<InvitationOut>[] = [
    {
      key: "who",
      header: staff ? "Invited" : "Person",
      render: (i) => (
        <>
          <strong>{nameOf(i)}</strong>
          {nameOf(i) === i.email ? null : <span className="jn-sub">{i.kind === "company" ? `${personName(i.firstName, i.lastName)}, ${i.email}` : i.email}</span>}
        </>
      ),
    },
    ...(staff
      ? [{ key: "offer", header: "Offer", render: (i: InvitationOut) => (i.kind === "company" ? `Company, ${i.trialDays ?? 14} day trial` : `Colleague, ${roleWords("staff", i.role).toLowerCase()}`) }]
      : [
          { key: "role", header: "Role", render: (i: InvitationOut) => roleWords("person", i.role) },
          { key: "places", header: "Locations", render: (i: InvitationOut) => placesWords(i.locationNames) },
        ]),
    { key: "by", header: "Invited by", render: (i) => i.invitedByName },
    {
      key: "progress",
      header: "How far",
      render: (i) => (
        <>
          {progress(i)}
          {i.state === "waiting" ? <span className="jn-sub">Works until {formatDate(i.endsAt)}</span> : null}
        </>
      ),
    },
    { key: "state", header: "Status", render: (i) => <Status tone={TONE[i.state]}>{LABEL[i.state]}</Status> },
  ];

  const actions = (i: InvitationOut) => {
    if (i.state === "accepted" || i.state === "withdrawn") return null;
    const confirm = i.state === "to_confirm";
    return (
      <>
        {confirm && staff?.canConfirm && calls.confirm && i.invitedBy !== staff.me ? (
          <Button size="sm" disabled={busy} onClick={() => void act(async () => told((await calls.confirm!(i.id)).sent, i))}>
            Agree and send
          </Button>
        ) : null}
        {confirm ? null : (
          <>
            <Button size="sm" disabled={busy} onClick={() => void act(async () => told((await calls.sendAgain(i.id)).sent, i))}>
              Send again
            </Button>
            <Button size="sm" disabled={busy} onClick={() => setLinking(i)}>
              Copy a link
            </Button>
          </>
        )}
        <Button size="sm" disabled={busy} onClick={() => setWithdrawing(i)}>
          Withdraw
        </Button>
      </>
    );
  };

  const tabs = STATES.filter((s) => s.key !== "to_confirm" || (staff && (counts.to_confirm || list.query.state === "to_confirm"))).map((s) => ({ ...s, key: s.key || "all", count: s.key ? (counts[s.key] ?? 0) : Object.values(counts).reduce((a, b) => a + b, 0) }));
  const filtered = Boolean(list.query.q || list.query.state);
  return (
    <>
      <Tabs label="Invitations by status" idPrefix="jn-list" activation="manual" tabs={tabs} value={list.query.state || "all"} onChange={(key) => list.filter({ state: key === "all" ? "" : (key as State) })} />
      <div {...tabPanelProps("jn-list", list.query.state || "all")}>
        {list.error ? (
          <ErrorPanel title="Could not load invitations" message={list.error.message} onRetry={list.reload} />
        ) : (
          <DataTable
            caption="Invitations"
            columns={columns}
            rows={list.data?.items ?? []}
            getRowId={(i) => i.id}
            rowName={nameOf}
            rowActions={actions}
            page={list.query.page}
            size={list.query.size}
            total={list.data?.total ?? 0}
            loading={list.loading}
            onChange={(q) => list.setPage(q.page, q.size)}
            filters={<FilterBar search={<SearchBox label={staff ? "Search by company, name or email" : "Search by name or email"} defaultValue={list.query.q} onSearch={(q) => list.filter({ q })} />} />}
            emptyState={filtered ? <EmptyState title="Nothing matches" description="Try another status, or fewer words." /> : empty}
          />
        )}
      </div>
      <ConfirmDialog
        open={withdrawing !== null}
        title="Withdraw this invitation?"
        message={`The link sent to ${withdrawing?.email ?? ""} stops working. You can invite them again later.`}
        confirmLabel="Withdraw"
        tone="danger"
        busy={busy}
        onCancel={() => setWithdrawing(null)}
        onConfirm={() => {
          const i = withdrawing!;
          void act(async () => {
            await calls.withdraw(i.id);
            toast.show({ message: "Invitation withdrawn", tone: "success" });
          }).then(() => setWithdrawing(null));
        }}
      />
      <ConfirmDialog
        open={linking !== null}
        title="Make a new link?"
        message={`You can pass it to ${linking ? nameOf(linking) : ""} yourself. Any link they already have stops working. Give it to nobody else: whoever holds it can join as them.`}
        confirmLabel="Make a link"
        busy={busy}
        onCancel={() => setLinking(null)}
        onConfirm={() => {
          const i = linking!;
          void act(async () => setLink(await calls.link(i.id))).then(() => setLinking(null));
        }}
      />
      {link ? <LinkDialog link={link} onClose={() => setLink(null)} /> : null}
    </>
  );
}

function LinkDialog({ link, onClose }: { link: LinkOut; onClose: () => void }) {
  const [copied, setCopied] = useState<boolean | null>(null);
  async function copy() {
    try {
      await navigator.clipboard.writeText(link.link);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  return (
    <Dialog
      open
      title="The new link"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close</Button>
          <Button variant="primary" onClick={() => void copy()}>
            Copy
          </Button>
        </>
      }
    >
      <TextField label="Link" readOnly value={link.link} hint={`It works once, until ${formatDate(link.endsAt)}. It is not shown again.`} onFocus={(e) => e.target.select()} />
      <p role="status">{copied === null ? "" : copied ? "Copied" : "Your browser did not allow copying. Select the link and copy it."}</p>
    </Dialog>
  );
}
