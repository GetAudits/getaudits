import { useHost } from "@getaudits/host-contract";
import { Button, Dialog, ErrorPanel, Spinner, useToast } from "@getaudits/ui-kit";
import { ReorderList, moveItem } from "@getaudits/ui-parts/reorder";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { HomeOut, LayoutOut } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day } from "../shared/format";
import { useResource } from "../shared/useResource";
import { HomeFigures, Panel, titleOf } from "./panels";

const SERVICE_NAMES: Record<string, string> = { schedules: "Schedules", actions: "Actions", platform: "Locations" };

/** Hide, show and reorder home panels (FR-007-07). Only panels the user may see are offered. */
function Customise({ layout, onClose, onSaved }: { layout: LayoutOut; onClose: () => void; onSaved: (l: LayoutOut) => void }) {
  const { apiClient } = useHost();
  const toast = useToast();
  const [visible, setVisible] = useState(layout.visible);
  const [hidden, setHidden] = useState(layout.hidden);
  const [busy, setBusy] = useState<"save" | "reset" | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Hide and Show remove the pressed button: focus the button that now stands for the same panel,
  // so focus stays in the dialog (CodeAnt review, PR #363).
  const box = useRef<HTMLDivElement>(null);
  const [refocus, setRefocus] = useState<string | null>(null);
  useLayoutEffect(() => {
    if (!refocus || !box.current) return;
    const target = Array.from(box.current.querySelectorAll<HTMLButtonElement>("button")).find(
      (b) => b.getAttribute("aria-label") === refocus,
    );
    target?.focus();
    setRefocus(null);
  }, [refocus, visible, hidden]);

  async function run(kind: "save" | "reset") {
    setBusy(kind);
    setError(null);
    try {
      const saved =
        kind === "save"
          ? await analyticsFetch<LayoutOut>(apiClient, "/layout", { method: "PUT", body: { visible, hidden } })
          : await analyticsFetch<LayoutOut>(apiClient, "/layout/reset", { method: "POST" });
      onSaved(saved);
      toast.show({ message: kind === "save" ? "Home layout saved." : "Home layout reset." });
      onClose();
    } catch (e) {
      setError(e instanceof ApiFailure ? e.problem.message : "The layout could not be saved.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <Dialog
      open
      title="Customise home"
      description="Choose the panels to show and their order. The layout is kept for you."
      onClose={onClose}
      dismissDisabled={busy !== null}
      footer={
        <>
          <Button variant="ghost" onClick={() => run("reset")} loading={busy === "reset"} disabled={busy !== null}>
            Reset layout
          </Button>
          <Button variant="primary" onClick={() => run("save")} loading={busy === "save"} disabled={busy !== null}>
            Save
          </Button>
        </>
      }
    >
      <div ref={box}>
      {error ? <p className="ga-field__error" role="alert">{error}</p> : null}
      <h3 className="an-subhead">Shown</h3>
      {visible.length ? (
        <ReorderList
          label="Shown panels"
          items={visible}
          getKey={(id) => id}
          getLabel={titleOf}
          onMove={(from, to) => setVisible((v) => moveItem(v, from, to))}
          renderItem={(id) => (
            <span className="an-customise__row">
              {titleOf(id)}
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Hide ${titleOf(id)}`}
                onClick={() => {
                  setVisible((v) => v.filter((x) => x !== id));
                  setHidden((h) => [...h, id]);
                  setRefocus(`Show ${titleOf(id)}`);
                }}
              >
                Hide
              </Button>
            </span>
          )}
        />
      ) : (
        <p>No panels are shown.</p>
      )}
      <h3 className="an-subhead">Hidden</h3>
      {hidden.length ? (
        <ul className="an-list">
          {hidden.map((id) => (
            <li key={id} className="an-customise__row">
              {titleOf(id)}
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Show ${titleOf(id)}`}
                onClick={() => {
                  setHidden((h) => h.filter((x) => x !== id));
                  setVisible((v) => [...v, id]);
                  setRefocus(`Hide ${titleOf(id)}`);
                }}
              >
                Show
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <p>No panels are hidden.</p>
      )}
      </div>
    </Dialog>
  );
}

/** The analytics home (FR-007-06 to 08): the user's panels, with the filter bar's period. */
export function HomePage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query, search } = useFilters();
  const q = query();
  const home = useResource((signal) => analyticsFetch<HomeOut>(apiClient, "/home", { query: q, signal }), `home${q}`);
  const loaded = useResource((signal) => analyticsFetch<LayoutOut>(apiClient, "/layout", { signal }), "layout");
  const [layout, setLayout] = useState<LayoutOut | null>(null);
  const [customising, setCustomising] = useState(false);
  useEffect(() => {
    if (loaded.status === "ready") setLayout(loaded.data);
  }, [loaded.status, loaded.data]);

  const missing = (home.data?.unavailable ?? []).map((s) => SERVICE_NAMES[s] ?? s);
  return (
    <AnalyticsPage
      title="Home"
      description={
        home.data
          ? `${day(home.data.period.dateFrom)} to ${day(home.data.period.dateTo)}, across the locations you can see.`
          : "Across the locations you can see."
      }
      actions={
        layout ? (
          <>
            <Button onClick={() => setCustomising(true)}>Customise</Button>
            {layout.visible.includes("start") ? (
              <Link className="ga-button ga-button--primary an-start-link" to="/audits/start">
                Start audit
              </Link>
            ) : null}
          </>
        ) : null
      }
    >
      {missing.length ? (
        <p className="an-notice" role="status">
          Some figures are not available right now: {missing.join(", ")} could not be reached.
        </p>
      ) : null}
      {home.status === "error" ? <ErrorPanel title="Home could not be loaded" message={home.message} onRetry={home.reload} /> : null}
      {loaded.status === "error" ? <ErrorPanel title="Your layout could not be loaded" message={loaded.message} onRetry={loaded.reload} /> : null}
      {!home.data || !layout ? (
        home.status === "loading" || loaded.status === "loading" ? <Spinner label="Loading home" /> : null
      ) : (
        <div aria-busy={home.status === "loading"}>
          <HomeFigures home={home.data} />
          <div className="an-panels">
          {layout.visible.filter((id) => id !== "start").map((id) => (
            <Panel key={id} id={id} home={home.data!} root={root} search={search} />
          ))}
          </div>
        </div>
      )}
      {customising && layout ? <Customise layout={layout} onClose={() => setCustomising(false)} onSaved={setLayout} /> : null}
    </AnalyticsPage>
  );
}
