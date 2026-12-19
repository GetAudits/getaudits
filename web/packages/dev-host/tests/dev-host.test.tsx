import { useCan, useHost, useHostEvent } from "@getaudits/host-contract";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DEV_COMPANIES, DevHost, createFakeHost } from "../src";

afterEach(() => cleanup());

function Remote() {
  const host = useHost();
  const canEdit = useCan("company:portal:edit");
  const [clicks, setClicks] = useState(0);
  const [events, setEvents] = useState<string[]>([]);
  useHostEvent("signed-out", () => setEvents((e) => [...e, "signed-out"]));
  return (
    <div>
      <h1>{host.company.name}</h1>
      <p>{canEdit ? "can edit" : "read only"}</p>
      <button onClick={() => setClicks((c) => c + 1)}>clicked {clicks}</button>
      <p>{events.join(",")}</p>
    </div>
  );
}

describe("createFakeHost", () => {
  it("gives a fake session, two companies and the asked-for actions", () => {
    const fake = createFakeHost({ features: { "feat:companies": ["company:portal:view"] } });
    const host = fake.host();
    expect(host.session.name).toBe("Dev User");
    expect(host.companies).toHaveLength(2);
    expect(host.company).toEqual(DEV_COMPANIES[0]);
    expect(Object.keys(host.entitlement.policies["feat:companies"]!.actionScopes)).toEqual(["company:portal:view"]);
    for (const id of [host.session.userId, host.session.tenantId, ...host.companies.map((c) => c.id)]) {
      expect(id).toMatch(/^[0-9a-f]{32}$/);
    }
  });

  it("loadModule returns the modules given to it and refuses others", async () => {
    const Widget = () => null;
    const host = createFakeHost({ modules: { "actions/RaiseAction": { default: Widget } } }).host();
    await expect(host.loadModule("actions", "RaiseAction")).resolves.toEqual({ default: Widget });
    await expect(host.loadModule("actions", "Other")).rejects.toThrow(/not available/);
  });

  it("switching company emits company-changed and the API client sends the new company", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}"));
    const fake = createFakeHost({ apiBase: "http://localhost:8000/", token: "dev-token" });
    const seen: string[] = [];
    fake.host().on("company-changed", (p) => seen.push(p.companyId));
    fake.selectCompany(DEV_COMPANIES[1]!.id);
    expect(seen).toEqual([DEV_COMPANIES[1]!.id]);
    await fake.host().apiClient.fetch("/api/platform/companies");
    const [url, init] = fetchSpy.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://localhost:8000/api/platform/companies");
    expect(new Headers(init.headers).get("X-Company-Id")).toBe(DEV_COMPANIES[1]!.id);
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer dev-token");
    expect(() => fake.host().apiClient.fetch("https://elsewhere.example/x")).toThrow(/\/api\//);
    fetchSpy.mockRestore();
  });
});

describe("DevHost", () => {
  it("renders the remote with the fake session and switches company with a re-mount", async () => {
    const user = userEvent.setup();
    render(<DevHost app={Remote} name="Template" features={{ "feat:companies": ["company:portal:edit"] }} />);
    expect(screen.getByRole("heading", { name: "Dev Company North" })).toBeTruthy();
    expect(screen.getByText("can edit")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "clicked 0" }));
    await user.selectOptions(screen.getByLabelText("Company"), DEV_COMPANIES[1]!.id);
    expect(screen.getByRole("heading", { name: "Dev Company South" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "clicked 0" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Template" })).toBeTruthy();
  });

  it("without the action the remote is read only, and sign out emits signed-out", async () => {
    const user = userEvent.setup();
    const fake = createFakeHost();
    const seen: string[] = [];
    fake.host().on("signed-out", () => seen.push("signed-out"));
    render(<DevHost app={Remote} fakeHost={fake} />);
    expect(screen.getByText("read only")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(seen).toEqual(["signed-out"]);
    expect(screen.getByText(/Signed out \(stub host\)/)).toBeTruthy();
  });
});
