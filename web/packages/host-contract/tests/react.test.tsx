import { act, cleanup, render, renderHook, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  HostProvider,
  can,
  createEventBus,
  hasAnyFeature,
  licenceAllowed,
  useCan,
  useCompany,
  useHost,
  useHostEvent,
  type Entitlement,
  type HostApi,
} from "../src";

afterEach(() => cleanup());

const scope = { hierarchyPaths: [], tags: [], exactEntityIds: [], departments: [] };

const entitlement: Entitlement = {
  policyCapsules: [],
  policies: {
    "feat:companies": { actionScopes: { "company:portal:view": scope } },
    "feat:empty": { actionScopes: {} },
  },
  flags: {},
  actionPlanLimit: null,
  userFlags: {},
};

function makeHost() {
  const bus = createEventBus();
  const company = { id: "a".repeat(32), name: "North Ltd", code: "C-001" };
  const host: HostApi = {
    session: { userId: "u".repeat(32), name: "Test User", tenantId: "t".repeat(32), licenceType: "FULL" },
    company,
    companies: [company],
    entitlement,
    apiClient: { fetch: vi.fn() },
    on: bus.on,
    loadModule: vi.fn(),
    notificationsChanged: vi.fn(),
  };
  return { host, bus };
}

describe("entitlement helpers", () => {
  it("can checks granted actions only", () => {
    expect(can(entitlement, "company:portal:view")).toBe(true);
    expect(can(entitlement, "company:portal:edit")).toBe(false);
  });

  it("hasAnyFeature needs a feature with actions; empty list needs none", () => {
    expect(hasAnyFeature(entitlement, ["feat:locations", "feat:companies"])).toBe(true);
    expect(hasAnyFeature(entitlement, ["feat:empty"])).toBe(false);
    expect(hasAnyFeature(entitlement, [])).toBe(true);
  });

  it("licenceAllowed treats an empty list as any licence", () => {
    expect(licenceAllowed("LITE", ["FULL"])).toBe(false);
    expect(licenceAllowed("FULL", ["FULL"])).toBe(true);
    expect(licenceAllowed("GUEST", [])).toBe(true);
    expect(licenceAllowed("GUEST")).toBe(true);
  });
});

describe("hooks", () => {
  it("useHost, useCompany and useCan read the host provider", () => {
    const { host } = makeHost();
    const wrapper = ({ children }: { children: React.ReactNode }) => (
      <HostProvider value={host}>{children}</HostProvider>
    );
    const { result } = renderHook(
      () => ({
        host: useHost(),
        company: useCompany(),
        view: useCan("company:portal:view"),
        edit: useCan("company:portal:edit"),
      }),
      { wrapper },
    );
    expect(result.current.host).toBe(host);
    expect(result.current.company.code).toBe("C-001");
    expect(result.current.view).toBe(true);
    expect(result.current.edit).toBe(false);
    expect("token" in result.current.host).toBe(false);
  });

  it("useHost outside the host throws a clear error", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => renderHook(() => useHost())).toThrow(/inside the GetAudits host/);
    spy.mockRestore();
  });

  it("useHostEvent subscribes for the component's life", () => {
    const { host, bus } = makeHost();
    const seen: string[] = [];
    function Listener() {
      useHostEvent("company-changed", (p) => seen.push(p.companyId));
      return <span>listening</span>;
    }
    const { unmount } = render(
      <HostProvider value={host}>
        <Listener />
      </HostProvider>,
    );
    expect(screen.getByText("listening")).toBeTruthy();
    act(() => bus.emit("company-changed", { companyId: "b".repeat(32) }));
    expect(seen).toEqual(["b".repeat(32)]);
    expect(bus.count("company-changed")).toBe(1);
    unmount();
    expect(bus.count("company-changed")).toBe(0);
  });
});
