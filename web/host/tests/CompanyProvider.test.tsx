import { useHost, useHostEvent } from "@getaudits/host-contract";
import { dateFormat, setDateFormat, ThemeProvider, ToastProvider } from "@getaudits/ui-kit";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { RemotesProvider } from "../src/remotes/RemotesProvider";
import { CompanyProvider } from "../src/session/CompanyProvider";
import { SessionProvider, useSession } from "../src/session/SessionProvider";
import { HostShell } from "../src/shell/HostShell";
import { COMPANY_A, COMPANY_B, json, makeAuth, makeFetch, makeLoader, makeMe } from "./fixtures";

/** Stands in for a remote: local state, an event listener and an API call. */
function FakeRemote({ onEvent }: { onEvent: (id: string) => void }) {
  const host = useHost();
  const [clicks, setClicks] = useState(0);
  useHostEvent("company-changed", (p) => onEvent(p.companyId));
  return (
    <div>
      <p>Remote for {host.company.name}</p>
      <button onClick={() => setClicks((c) => c + 1)}>clicked {clicks}</button>
      <button onClick={() => void host.apiClient.fetch("/api/platform/companies")}>load</button>
    </div>
  );
}

function Ready({ children }: { children: React.ReactNode }) {
  const { state } = useSession();
  if (state.status !== "ready") return <p>waiting</p>;
  return (
    <CompanyProvider me={state.me} session={state.session}>
      {children}
    </CompanyProvider>
  );
}

async function renderShell(me = makeMe()) {
  const fetchImpl = makeFetch({ me });
  const onEvent = vi.fn();
  render(
    <MemoryRouter>
      {/* As HostApp: the shell's banners report errors through toasts; its Display menu sets the theme. */}
      <ThemeProvider>
      <ToastProvider>
      <RemotesProvider loader={makeLoader()} fetchImpl={fetchImpl as unknown as typeof fetch}>
        <SessionProvider auth={makeAuth()} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch}>
          <Ready>
            <Routes>
              <Route element={<HostShell />}>
                <Route index element={<FakeRemote onEvent={onEvent} />} />
              </Route>
            </Routes>
          </Ready>
        </SessionProvider>
      </RemotesProvider>
      </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>,
  );
  await screen.findByText("Remote for North Ltd");
  return { fetchImpl, onEvent };
}

function lastCompanyHeader(fetchImpl: ReturnType<typeof vi.fn>): string | null {
  const [, init] = fetchImpl.mock.calls.at(-1) as unknown as [string, RequestInit];
  return new Headers(init.headers).get("X-Company-Id");
}

describe("CompanyProvider and company switcher", () => {
  it("writes every kit date in the tenant's format from the session (009 T17; FR-009-20)", async () => {
    setDateFormat(undefined);
    await renderShell(
      makeMe({
        governance: {
          captureAtStart: "off",
          captureAtCompletion: "off",
          stampPhotos: false,
          galleryPhotoDetails: false,
          accuracyMeters: 100,
          dateFormat: "MM/DD/YYYY",
        },
      }),
    );
    expect(dateFormat()).toBe("MM/DD/YYYY");
    setDateFormat(undefined);
  });

  it("lists the user's companies and starts on the first", async () => {
    await renderShell();
    const select = screen.getByLabelText("Company") as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["North Ltd (C-001)", "South Ltd (C-002)"]);
    expect(select.value).toBe(COMPANY_A.id);
    expect(screen.getByText("Test Admin")).toBeTruthy();
  });

  it("switching emits company-changed, sends the new X-Company-Id and resets remote state", async () => {
    const user = userEvent.setup();
    const { fetchImpl, onEvent } = await renderShell();
    await user.click(screen.getByRole("button", { name: "clicked 0" }));
    expect(screen.getByRole("button", { name: "clicked 1" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "load" }));
    expect(lastCompanyHeader(fetchImpl)).toBe(COMPANY_A.id);

    await user.selectOptions(screen.getByLabelText("Company"), COMPANY_B.id);
    expect(onEvent).toHaveBeenCalledWith(COMPANY_B.id);
    expect(await screen.findByText("Remote for South Ltd")).toBeTruthy();
    expect(screen.queryByText("Remote for North Ltd")).toBeNull();
    // Re-mounted: local state is back to its start value.
    expect(screen.getByRole("button", { name: "clicked 0" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "load" }));
    expect(lastCompanyHeader(fetchImpl)).toBe(COMPANY_B.id);
    expect(sessionStorage.getItem(`ga.company.${makeMe().user.id}`)).toBe(COMPANY_B.id);
  });

  it("signed-out reaches remote listeners before the sign-in ends", async () => {
    const user = userEvent.setup();
    const order: string[] = [];
    const auth = makeAuth();
    auth.signOut = vi.fn(async () => {
      order.push("auth.signOut");
    });
    function Listener() {
      useHostEvent("signed-out", () => order.push("event"));
      return <p>remote listening</p>;
    }
    function SignOutButton() {
      const { signOut } = useSession();
      return <button onClick={() => void signOut()}>Sign out now</button>;
    }
    render(
      <MemoryRouter>
        <SessionProvider auth={auth} apiBase="" fetchImpl={vi.fn(async () => json(makeMe())) as unknown as typeof fetch}>
          <Ready>
            <Listener />
            <SignOutButton />
          </Ready>
        </SessionProvider>
      </MemoryRouter>,
    );
    await screen.findByText("remote listening");
    await user.click(screen.getByRole("button", { name: "Sign out now" }));
    expect(order).toEqual(["event", "auth.signOut"]);
  });

  it("loadModule loads an exposed module of a listed remote and refuses anything else", async () => {
    const loader = makeLoader();
    const fetchImpl = makeFetch();
    let host: ReturnType<typeof useHost> | null = null;
    function Probe() {
      host = useHost();
      return <p>probe ready</p>;
    }
    render(
      <MemoryRouter>
        <RemotesProvider loader={loader} fetchImpl={fetchImpl as unknown as typeof fetch}>
          <SessionProvider auth={makeAuth()} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch}>
            <Ready>
              <Probe />
            </Ready>
          </SessionProvider>
        </RemotesProvider>
      </MemoryRouter>,
    );
    await screen.findByText("probe ready");
    const api = host as unknown as ReturnType<typeof useHost>;
    await expect(api.loadModule("reports", "Widget")).resolves.toEqual({ default: "reports/Widget" });
    expect(loader.loadExposed).toHaveBeenCalledWith("reports", "Widget");
    await expect(api.loadModule("unknown", "Widget")).rejects.toThrow(/not available/);
    await expect(api.loadModule("reports", "../App")).rejects.toThrow(/not a module name/);
    await expect(api.loadModule("reports", "App")).rejects.toThrow(/not a module name/);
    expect(loader.loadExposed).toHaveBeenCalledTimes(1);
  });

  it("selecting the current company again does nothing", async () => {
    const { onEvent } = await renderShell();
    const select = screen.getByLabelText("Company") as HTMLSelectElement;
    act(() => {
      select.value = COMPANY_A.id;
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    expect(onEvent).not.toHaveBeenCalled();
  });
});
