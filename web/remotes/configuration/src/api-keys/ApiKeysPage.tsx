import { useCan } from "@getaudits/host-contract";
import {
  Button,
  ConfirmDialog,
  DataTable,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  FilterBar,
  PageHeader,
  SearchBox,
  Status,
  Switch,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import { VIEWER_ZONE } from "../users/ActivityDialog";
import { ApiKeyFormDialog } from "./ApiKeyFormDialog";
import {
  createApiKey,
  downloadReference,
  getReference,
  listApiKeys,
  PERMISSION_LABEL,
  revokeApiKey,
  rotateApiKey,
  STATUS_LABEL,
  type ApiKeyList,
  type ApiKeyOut,
} from "./apiKeysApi";
import { SecretDialog } from "./SecretDialog";

const when = (value: string | null, fallback: string) =>
  value ? <DateTimeText value={value} timeZone={VIEWER_ZONE} /> : fallback;

type View = "all" | "active" | "ended";
const VIEWS: { value: View; label: string }[] = [
  { value: "all", label: "All" },
  { value: "active", label: "Active" },
  { value: "ended", label: "Ended" },
];

const COLUMNS: Column<ApiKeyOut>[] = [
  {
    key: "name",
    header: "Name",
    render: (k) => (
      <>
        {k.name}
        <span className="ga-sub">
          <code>{k.prefix}</code>
        </span>
      </>
    ),
  },
  {
    key: "created",
    header: "Created",
    render: (k) => (
      <>
        {when(k.createdAt, "")} by {k.createdByName}
      </>
    ),
  },
  { key: "lastUsed", header: "Last used", render: (k) => when(k.lastUsedAt, "Never") },
  { key: "expires", header: "Expires", render: (k) => when(k.expiresAt, "Never") },
  {
    key: "permissions",
    header: "Permissions",
    render: (k) => k.permissions.map((p) => PERMISSION_LABEL[p] ?? p).join(", "),
  },
  {
    key: "scope",
    header: "Limited to",
    render: (k) =>
      k.companyIds.length || k.locationIds.length
        ? [
            k.companyIds.length ? `${k.companyIds.length} companies` : "",
            k.locationIds.length ? `${k.locationIds.length} locations` : "",
          ]
            .filter(Boolean)
            .join(", ")
        : "Whole organisation",
  },
  {
    key: "status",
    header: "Status",
    render: (k) => (
        <>
          <Status tone={k.status === "active" ? "ok" : "quiet"}>{STATUS_LABEL[k.status]}</Status>
          {k.previousSecretUntil && k.status === "active" ? (
            <span className="ga-sub">
              Old secret works until <DateTimeText value={k.previousSecretUntil} timeZone={VIEWER_ZONE} />
            </span>
          ) : null}
        </>
    ),
  },
];

type Shown = { title: string; secret: string; note?: string };

/**
 * Public API keys (feature 011 T11; FR-011-01, 02, 05; AC-011-09): the list, the limits every
 * key has, create (the secret is shown once), rotate (the old secret works for 24 hours) and
 * revoke (refused at once).
 */
export function ApiKeysPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.apiKey.create);
  const canRotate = useCan(ACTIONS.apiKey.edit);
  const canRevoke = useCan(ACTIONS.apiKey.archive);
  const [data, setData] = useState<ApiKeyList | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);
  const [view, setView] = useState<View>("all");
  const [text, setText] = useState("");
  const [creating, setCreating] = useState(false);
  const [shown, setShown] = useState<Shown | null>(null);
  const [rotating, setRotating] = useState<ApiKeyOut | null>(null);
  const [revoking, setRevoking] = useState<ApiKeyOut | null>(null);
  const [busy, setBusy] = useState(false);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const { pathname } = useLocation();
  const referencePath = pathname.replace(/api-keys(\/.*)?$/, "api-reference");
  const [downloading, setDownloading] = useState(false);

  async function download() {
    setDownloading(true);
    try {
      downloadReference(await getReference(client));
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setDownloading(false);
    }
  }

  useEffect(() => {
    const abort = new AbortController();
    setLoading(true);
    listApiKeys(client, abort.signal)
      .then((out) => {
        setData(out);
        setError(null);
      })
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setError(new Error(problemOf(err).message));
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [client, version]);

  const visible = (data?.items ?? []).filter(
    (k) => (view === "all" || (k.status === "active") === (view === "active")) && k.name.toLowerCase().includes(text.trim().toLowerCase()),
  );
  const limits = data?.limits;
  const active = data?.items.filter((k) => k.status === "active").length ?? 0;
  const full = limits ? active >= limits.maxActiveKeys : false;

  async function confirm(run: () => Promise<void>) {
    setBusy(true);
    try {
      await run();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
      setRotating(null);
      setRevoking(null);
      reload();
    }
  }

  return (
    <>
      <PageHeader
        title="API keys"
        description="Let another system read or write your data. A key acts as itself, not as a person, and the activity log names it."
        actions={
          <>
            <Link to={referencePath}>API reference</Link>
            {canCreate ? (
              <Button variant="primary" className="ga-button--add" disabled={full} onClick={() => setCreating(true)}>
                Add API key
              </Button>
            ) : null}
          </>
        }
        more={[{ label: "Download OpenAPI document", onSelect: () => void download(), disabled: downloading }]}
      />
      {error ? (
        <ErrorPanel title="Could not load API keys" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="API keys"
          columns={COLUMNS}
          rows={visible}
          getRowId={(k) => k.id}
          page={1}
          size={Math.max(visible.length, 1)}
          total={visible.length}
          loading={loading}
          onChange={() => undefined}
          emptyState={data?.items.length ? <EmptyState title="No keys match" /> : <EmptyState title="No API keys yet" description="Create a key to connect another system." />}
          filters={
            <FilterBar
              resultCount={data ? visible.length : undefined}
              resultLabel={(n) => `${n} ${n === 1 ? "key" : "keys"}`}
              search={<SearchBox label="Search keys" onSearch={setText} />}
            >
              <Switch label="Status" options={VIEWS} value={view} onChange={setView} />
            </FilterBar>
          }
          rowActions={(k) =>
            k.status === "active" ? (
              <>
                {canRotate ? (
                  <Button size="sm" aria-label={`Rotate ${k.name}`} onClick={() => setRotating(k)}>
                    Rotate
                  </Button>
                ) : null}
                {canRevoke ? (
                  <Button size="sm" variant="danger" aria-label={`Revoke ${k.name}`} onClick={() => setRevoking(k)}>
                    Revoke
                  </Button>
                ) : null}
              </>
            ) : null
          }
        />
      )}
      {limits ? (
        <p className="ga-hint">
          Each key may make {limits.perSecond} requests a second, with bursts of {limits.burst}, and{" "}
          {limits.perDay.toLocaleString("en-GB")} requests a day; above that the API answers 429.
          {limits.bestEffort ? " These limits are applied on a best-effort basis." : ""} You can have{" "}
          {limits.maxActiveKeys} active keys{full ? "; revoke one to make another" : ""}.
        </p>
      ) : null}
      {creating ? (
        <ApiKeyFormDialog
          onClose={() => setCreating(false)}
          onSave={async (body) => {
            const made = await createApiKey(client, body);
            setCreating(false);
            setShown({ title: `Key ${made.key.name} created`, secret: made.secret });
            reload();
          }}
        />
      ) : null}
      {shown ? <SecretDialog {...shown} onClose={() => setShown(null)} /> : null}
      <ConfirmDialog
        open={rotating !== null}
        title="Rotate key?"
        message={
          rotating
            ? `${rotating.name} gets a new secret. The old one keeps working for 24 hours, so you can update your integration.`
            : ""
        }
        confirmLabel="Rotate"
        busy={busy}
        onCancel={() => setRotating(null)}
        onConfirm={() => {
          const key = rotating;
          if (!key) return;
          void confirm(async () => {
            const out = await rotateApiKey(client, key.id);
            setShown({
              title: `New secret for ${key.name}`,
              secret: out.secret,
              note: "The old secret keeps working for 24 hours.",
            });
          });
        }}
      />
      <ConfirmDialog
        open={revoking !== null}
        title="Revoke key?"
        message={
          revoking ? `${revoking.name} stops working at once, on its next request. This cannot be undone.` : ""
        }
        confirmLabel="Revoke"
        tone="danger"
        busy={busy}
        onCancel={() => setRevoking(null)}
        onConfirm={() => {
          const key = revoking;
          if (!key) return;
          void confirm(async () => {
            await revokeApiKey(client, key.id);
            toast.show({ message: `${key.name} revoked`, tone: "success" });
          });
        }}
      />
    </>
  );
}
