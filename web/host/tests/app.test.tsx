import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter, useLocation } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { HostApp } from "../src/App";
import { GET_STARTED_SHOWN } from "../src/shell/pages";
import { CONFIG_REMOTE, json, makeAuth, makeFetch, makeLoader, makeMe } from "./fixtures";

function renderHost({
  auth = makeAuth(),
  fetchImpl = makeFetch(),
  loader = makeLoader(),
  path = "/",
}: {
  auth?: ReturnType<typeof makeAuth>;
  fetchImpl?: ReturnType<typeof vi.fn>;
  loader?: ReturnType<typeof makeLoader>;
  path?: string;
} = {}) {
  const utils = render(
    <MemoryRouter initialEntries={[path]}>
      <HostApp auth={auth} apiBase="" fetchImpl={fetchImpl as unknown as typeof fetch} loader={loader} />
    </MemoryRouter>,
  );
  return { ...utils, auth, fetchImpl, loader };
}

function callTo(fetchImpl: ReturnType<typeof vi.fn>, suffix: string): [string, RequestInit] {
  return fetchImpl.mock.calls.find(([url]) => String(url).endsWith(suffix)) as unknown as [string, RequestInit];
}

describe("host app", () => {
  it("loads /me with the token, then opens the first allowed module", async () => {
    const { fetchImpl, loader } = renderHost();
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
    const [, init] = callTo(fetchImpl, "/api/platform/me");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer test-token");
    expect(new Headers(init.headers).get("X-Company-Id")).toBeNull();
    expect(callTo(fetchImpl, "/remotes.json")[1]).toEqual({ cache: "no-store" });
    expect(loader.register).toHaveBeenCalledTimes(1);
    expect(loader.load).toHaveBeenCalledWith("configuration");
  });

  it("sends a signed-out user to sign in, then back to where they were", async () => {
    const user = userEvent.setup();
    renderHost({ auth: makeAuth(false), path: "/not-allowed" });
    const subject = await screen.findByLabelText(/Test user subject/);
    await user.type(subject, "admin");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
  });

  it("signing out returns to the sign-in page", async () => {
    const user = userEvent.setup();
    const { auth } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    // 016 T2: Sign out sits in the account menu.
    await user.click(screen.getByRole("button", { name: "Account, Test Admin, TA" }));
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(auth.signOut).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("heading", { name: "Sign in to GetAudits" })).toBeTruthy();
  });

  it("shows the shield brand mark and copyright in the shell and on sign-in", async () => {
    const user = userEvent.setup();
    renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    const year = new Date().getFullYear();
    expect(document.querySelector(".ga-menu__mark .ga-brand svg")).toBeTruthy();
    expect(document.querySelector(".ga-menu__mark .ga-brand")!.textContent).toBe("GetAudits");
    expect(screen.getByRole("contentinfo").textContent).toContain(`\u00a9 ${year} GetAudits`);
    await user.click(screen.getByRole("button", { name: "Account, Test Admin, TA" }));
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    await screen.findByRole("heading", { name: "Sign in to GetAudits" });
    expect(document.querySelector(".ga-signin__panel .ga-brand svg")).toBeTruthy();
    expect(screen.getByText(`\u00a9 ${year} GetAudits. All rights reserved.`)).toBeTruthy();
  });

  it("explains an unknown user instead of a blank page", async () => {
    const fetchImpl = vi.fn(async (url: string | URL | Request) =>
      String(url).endsWith("/remotes.json")
        ? json({ schema: 1, remotes: [] })
        : json({ error: { code: "unknown_user", message: "No user", details: null, requestId: "r" } }, 403),
    );
    renderHost({ fetchImpl });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("no GetAudits user");
    expect(alert.textContent).toContain("Code: unknown_user");
  });

  it("a user with no companies sees an empty state", async () => {
    renderHost({ fetchImpl: makeFetch({ me: makeMe({ companies: [] }) }) });
    expect(await screen.findByText("No companies")).toBeTruthy();
  });

  it("an unknown route shows not found inside the shell", async () => {
    renderHost({ path: "/nowhere" });
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeTruthy();
  });

  it("the shell has no axe violations", async () => {
    const { container } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("default fetch (as main.tsx renders the host)", () => {
  it("loads /me once and settles, with no fetchImpl prop", async () => {
    const stub = makeFetch();
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(stub as unknown as typeof fetch);
    render(
      <MemoryRouter>
        <HostApp auth={makeAuth()} apiBase="" loader={makeLoader()} />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
    await new Promise((r) => setTimeout(r, 100));
    const meCalls = spy.mock.calls.filter(([url]) => String(url).endsWith("/api/platform/me"));
    expect(meCalls).toHaveLength(1);
    spy.mockRestore();
  });
});

describe("menu and route guard (AC-001-02)", () => {
  it("lists only modules the user may open and marks the active one", async () => {
    renderHost({ path: "/configuration/companies" });
    await screen.findByRole("heading", { name: "configuration remote" });
    const nav = screen.getByRole("navigation", { name: "Main" });
    const links = [...nav.querySelectorAll("a")].map((a) => a.textContent);
    // The account page is everyone's, so Today is always there; Setup holds the module's page.
    expect(links).toEqual(["GetAudits home", "Today", "Setup", "Configuration"]);
    expect(within(nav).getByRole("link", { name: "Setup" }).getAttribute("aria-current")).toBe("true");
    expect(within(nav).getByRole("link", { name: "Configuration" }).getAttribute("aria-current")).toBe("page");
    // Below the module's page, the breadcrumb leads back to it (023).
    const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByRole("link", { name: "Configuration" })).toBeTruthy();
  });

  it("a module the user may not open goes to not allowed, without loading it", async () => {
    const { loader } = renderHost({ path: "/reports" });
    expect(await screen.findByRole("heading", { name: "Not allowed" })).toBeTruthy();
    expect(loader.load).not.toHaveBeenCalledWith("reports");
  });

  it("a LITE user does not get a FULL-only module", async () => {
    const me = makeMe();
    renderHost({ fetchImpl: makeFetch({ me: makeMe({ user: { ...me.user, licenseType: "LITE" } }) }) });
    expect(await screen.findByText(/No modules are available to you yet/)).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Configuration" })).toBeNull();
  });
});

describe("remote failures (FR-001-05)", () => {
  it("a module that fails to load shows an error panel and the menu keeps working", async () => {
    const user = userEvent.setup();
    const loader = makeLoader();
    loader.load.mockRejectedValueOnce(new Error("RUNTIME-003 module unavailable"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    renderHost({ loader, path: "/configuration" });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Configuration is not available right now");
    expect(screen.getByLabelText("Company")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Configuration" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
    expect(loader.load).toHaveBeenCalledTimes(2);
  });

  it("an invalid module list shows an error instead of modules", async () => {
    renderHost({ fetchImpl: makeFetch({ manifest: { schema: 9, remotes: [] } }), path: "/configuration" });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Modules could not be loaded");
  });
});

describe("first sign in goes to get started (008 AC-008-01, plan A8)", () => {
  const FORMS_REMOTE = {
    name: "forms",
    version: "1.0.0",
    entry: "https://app.example.test/remotes/forms/1.0.0/mf-manifest.json",
    label: "Forms",
    path: "forms",
  };
  const manifest = { schema: 1 as const, remotes: [CONFIG_REMOTE, FORMS_REMOTE] };
  const required = makeMe({ getStarted: { required: true, industry: null } });

  it("opens get started once per session, then home opens the first module again", async () => {
    const first = renderHost({ fetchImpl: makeFetch({ me: required, manifest }) });
    expect(await screen.findByRole("heading", { name: "forms remote" })).toBeTruthy();
    expect(first.loader.load).not.toHaveBeenCalledWith("configuration");
    expect(sessionStorage.getItem(GET_STARTED_SHOWN)).toBe("1");
    first.unmount();
    renderHost({ fetchImpl: makeFetch({ me: required, manifest }) });
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
  });

  it("does not open get started when it is not required", async () => {
    const { loader } = renderHost({
      fetchImpl: makeFetch({ me: makeMe({ getStarted: { required: false, industry: "retail" } }), manifest }),
    });
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
    expect(loader.load).not.toHaveBeenCalledWith("forms");
    expect(sessionStorage.getItem(GET_STARTED_SHOWN)).toBeNull();
  });

  it("leaves a deep link alone", async () => {
    renderHost({ fetchImpl: makeFetch({ me: required, manifest }), path: "/configuration" });
    expect(await screen.findByRole("heading", { name: "configuration remote" })).toBeTruthy();
    expect(sessionStorage.getItem(GET_STARTED_SHOWN)).toBeNull();
  });
});

describe("landing on the Brief (015 AC-015-01, plan A5)", () => {
  const ANALYTICS_REMOTE = {
    name: "analytics",
    version: "1.0.0",
    entry: "https://app.example.test/remotes/analytics/1.0.0/mf-manifest.json",
    label: "Analytics",
    path: "analytics",
    requires: { anyFeature: ["feat:analytics"] },
  };
  const manifest = { schema: 1 as const, remotes: [CONFIG_REMOTE, ANALYTICS_REMOTE] };
  const withAnalytics = (over = {}) => {
    const me = makeMe(over);
    const view = me.entitlement.policies["feat:companies"]!.actionScopes["company:portal:view"]!;
    return {
      ...me,
      entitlement: {
        ...me.entitlement,
        policies: { ...me.entitlement.policies, "feat:analytics": { actionScopes: { "analytics:portal:view": view } } },
      },
    };
  };
  function whereLoader() {
    const loader = makeLoader();
    loader.load.mockImplementation(async (name: string) => ({
      default: function StubRemote() {
        return <h1>{`${name} remote at ${useLocation().pathname}`}</h1>;
      },
    }));
    return loader;
  }

  it("a user who may view analytics lands on the Brief, even when another module comes first", async () => {
    renderHost({ fetchImpl: makeFetch({ me: withAnalytics(), manifest }), loader: whereLoader() });
    expect(await screen.findByRole("heading", { name: "analytics remote at /analytics/brief" })).toBeTruthy();
  });

  it("a user without analytics lands on the first module, as before", async () => {
    renderHost({ fetchImpl: makeFetch({ me: makeMe(), manifest }), loader: whereLoader() });
    expect(await screen.findByRole("heading", { name: "configuration remote at /configuration" })).toBeTruthy();
  });

  it("get started still comes first", async () => {
    const FORMS_REMOTE = { ...CONFIG_REMOTE, name: "forms", label: "Forms", path: "forms", requires: undefined };
    const me = withAnalytics({ getStarted: { required: true, industry: null } });
    renderHost({ fetchImpl: makeFetch({ me, manifest: { schema: 1 as const, remotes: [...manifest.remotes, FORMS_REMOTE] } }), loader: whereLoader() });
    expect(await screen.findByRole("heading", { name: "forms remote at /forms/get-started" })).toBeTruthy();
  });

  it("a new organisation is asked for its team once, by someone who may invite, then gets started", async () => {
    const forms = { ...CONFIG_REMOTE, name: "forms", label: "Forms", path: "forms", requires: undefined };
    const joining = {
      ...CONFIG_REMOTE, name: "joining", label: "Invitations", path: "joining", requires: undefined,
      pages: [{ id: "invitations", label: "Invitations", path: "invitations", requires: { feature: "feat:users", action: "user:portal:create" } }],
    };
    const base = makeMe({ getStarted: { required: true, industry: null } });
    const view = base.entitlement.policies["feat:companies"]!.actionScopes["company:portal:view"]!;
    const show = (...actions: string[]) =>
      renderHost({
        fetchImpl: makeFetch({ me: { ...base, entitlement: { ...base.entitlement, policies: { ...base.entitlement.policies, "feat:users": { actionScopes: Object.fromEntries(actions.map((a) => [a, view])) } } } }, manifest: { schema: 1 as const, remotes: [...manifest.remotes, forms, joining] } }),
        loader: whereLoader(),
      });
    const team = () => screen.findByRole("heading", { name: "joining remote at /joining/team" });
    const start = () => screen.findByRole("heading", { name: "forms remote at /forms/get-started" });
    sessionStorage.clear();
    localStorage.removeItem("ga.teamOffered");
    show("user:portal:view");
    expect(await start()).toBeTruthy();
    cleanup();
    sessionStorage.clear();
    show("user:portal:view", "user:portal:create");
    expect(await team()).toBeTruthy();
    cleanup();
    sessionStorage.clear();
    show("user:portal:view", "user:portal:create");
    expect(await start()).toBeTruthy();
  });
});
