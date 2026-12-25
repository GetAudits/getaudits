import { createFakeHost, DEV_COMPANIES } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { ACTIONS } from "../src/features";
import { LocationsPage } from "../src/locations/LocationsPage";
import { allTimeZones, defaultTimeZone, isValidTimeZone } from "../src/locations/timeZones";
import { createFakePlatform, makeLocation, makeNode, problemResponse, type FakePlatform } from "./fakePlatform";

const ALL = Object.values(ACTIONS.location);

function setup(options: { actions?: string[]; count?: number; platform?: FakePlatform } = {}) {
  const platform =
    options.platform ??
    createFakePlatform([], {
      locations: Array.from({ length: options.count ?? 3 }, (_, i) => makeLocation(i + 1)),
      nodes: [makeNode(2, { name: "South" }), makeNode(1, { name: "North" })],
    });
  const host = createFakeHost({
    features: { "feat:locations": options.actions ?? ALL },
    apiClient: platform.apiClient,
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <LocationsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { platform, user, ...view };
}

function lastList(platform: FakePlatform) {
  return platform.calls.filter((c) => c.method === "GET" && c.path === "/api/platform/locations").at(-1)!.query;
}

async function openCreate(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByText("Location 01");
  await user.click(screen.getByRole("button", { name: "Add location" }));
  return screen.getByRole("dialog", { name: "Add location" });
}

function field(dialog: HTMLElement, name: RegExp) {
  return within(dialog).getByLabelText(name) as HTMLInputElement | HTMLSelectElement;
}

describe("time zone helpers", () => {
  it("offers UTC first and current names for renamed zones", () => {
    const zones = allTimeZones();
    expect(zones[0]).toBe("UTC");
    expect(zones).toContain("Asia/Kolkata");
    expect(zones).not.toContain("Asia/Calcutta");
    expect(zones).toContain("Europe/London");
  });

  it("accepts exact names only", () => {
    expect(isValidTimeZone("Europe/London")).toBe(true);
    expect(isValidTimeZone("europe/london")).toBe(false);
    expect(isValidTimeZone("Mars/Olympus")).toBe(false);
    expect(isValidTimeZone("")).toBe(false);
    expect(allTimeZones()).toContain(defaultTimeZone());
  });
});

describe("Locations list", () => {
  it("loads active locations and shows their time zone", async () => {
    const { platform } = setup();
    expect(await screen.findByText("Location 01")).toBeTruthy();
    expect(lastList(platform).get("status")).toBe("1");
    expect(screen.getAllByText("Europe/London").length).toBe(3);
    expect(screen.getByRole("heading", { name: "Locations" })).toBeTruthy();
  });

  it("filters by search, code and tag, each back to page 1", async () => {
    const platform = createFakePlatform([], {
      locations: [
        ...Array.from({ length: 22 }, (_, i) => makeLocation(i + 1)),
        makeLocation(40, { name: "Kitchen A", tags: ["kitchen"] }),
      ],
    });
    const { user } = setup({ platform });
    await screen.findByText("Location 01");
    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(lastList(platform).get("page")).toBe("2"));
    await user.click(screen.getByRole("button", { name: "More filters" }));
    await user.type(screen.getByRole("searchbox", { name: "Tag" }), "kitchen{Enter}");
    await waitFor(() => expect(lastList(platform).getAll("tags")).toEqual(["kitchen"]));
    expect(lastList(platform).get("page")).toBe("1");
    expect(await screen.findByText("Kitchen A")).toBeTruthy();
    await user.type(screen.getByRole("searchbox", { name: "Code" }), "L040{Enter}");
    await waitFor(() => expect(lastList(platform).get("code")).toBe("L040"));
    await user.type(screen.getByRole("searchbox", { name: "Search locations" }), "Kit{Enter}");
    await waitFor(() => expect(lastList(platform).get("search")).toBe("Kit"));
  });

  it("show archived asks for status 2", async () => {
    const { platform, user } = setup();
    await screen.findByText("Location 01");
    await user.click(screen.getByRole("button", { name: "Archived" }));
    await waitFor(() => expect(lastList(platform).get("status")).toBe("2"));
    expect(await screen.findByText("No locations found")).toBeTruthy();
  });

  it("shows a 403 out_of_scope as an error panel", async () => {
    const platform = createFakePlatform([], { locations: [makeLocation(1)] });
    platform.failNext("GET", "/api/platform/locations", () =>
      problemResponse(403, "out_of_scope", "Company is outside your entitlement"),
    );
    setup({ platform });
    const panel = await screen.findByRole("alert");
    expect(within(panel).getByText("Could not load locations")).toBeTruthy();
    expect(within(panel).getByText("This is outside the companies and locations you can access.")).toBeTruthy();
    expect(within(panel).getByText("Code: out_of_scope")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("view only: no create, edit or archive buttons", async () => {
    setup({ actions: [ACTIONS.location.view] });
    await screen.findByText("Location 01");
    expect(screen.queryByRole("button", { name: "Add location" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Edit / })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Archive / })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Actions for / })).toBeNull();
  });

  it("has no accessibility violations", async () => {
    const { container } = setup();
    await screen.findByText("Location 01");
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("Location form", () => {
  it("creates a location with tags, address, coordinates, time zone and hierarchy node", async () => {
    const { platform, user } = setup();
    const dialog = await openCreate(user);
    expect((field(dialog, /^Company/) as HTMLSelectElement).value).toBe(DEV_COMPANIES[0]!.id);
    await user.type(field(dialog, /^Name/), "Harbour Kitchen");
    const tags = within(dialog).getByRole("combobox", { name: /Tags/ });
    // Tags come from the catalogue: a name outside it is not added.
    await waitFor(() => expect(dialog.querySelectorAll("datalist option").length).toBeGreaterThan(0));
    await user.type(tags, "kitchen{Enter}spare{Enter}");
    expect(within(dialog).getByText('"spare" is not in the list')).toBeTruthy();
    await user.clear(tags);
    await user.type(tags, "night{Enter}");
    await user.type(field(dialog, /^Street/), "1 Quay Road");
    await user.type(field(dialog, /^City/), "Bristol");
    await user.type(field(dialog, /^Latitude/), "51.45");
    await user.type(field(dialog, /^Longitude/), "-2.59");
    await user.selectOptions(field(dialog, /^Time zone/), "Europe/London");
    const nodeSelect = field(dialog, /^Hierarchy node/) as HTMLSelectElement;
    await waitFor(() => expect(nodeSelect.options.length).toBe(3));
    // Sorted by name, after the "None" option.
    expect([...nodeSelect.options].map((o) => o.text)).toEqual(["None", "North (Region)", "South (Region)"]);
    await user.selectOptions(nodeSelect, makeNode(1).id);
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(platform.calls.find((c) => c.method === "POST")?.body).toEqual({
      name: "Harbour Kitchen",
      code: null,
      companyId: DEV_COMPANIES[0]!.id,
      tags: ["kitchen", "night"],
      street: "1 Quay Road",
      city: "Bristol",
      state: null,
      postcode: null,
      country: null,
      latitude: 51.45,
      longitude: -2.59,
      timeZone: "Europe/London",
      hierarchyNodeId: makeNode(1).id,
    });
    expect(await screen.findByText("Location created")).toBeTruthy();
    expect(await screen.findByText("Harbour Kitchen")).toBeTruthy();
  });

  it("shows validation messages and sends nothing", async () => {
    const { platform, user } = setup();
    const dialog = await openCreate(user);
    await user.selectOptions(field(dialog, /^Time zone/), "");
    await user.type(field(dialog, /^Latitude/), "91");
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    expect(within(dialog).getAllByText("Enter a name.")).toHaveLength(2);
    expect(within(dialog).getAllByText("Choose a time zone.")).toHaveLength(2);
    expect(within(dialog).getAllByText("Enter a latitude between -90 and 90.")).toHaveLength(2);
    expect(field(dialog, /^Latitude/).getAttribute("aria-invalid")).toBe("true");
    expect(platform.calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("checks coordinates: numbers, ranges, and both or neither", async () => {
    const { user } = setup();
    const dialog = await openCreate(user);
    await user.type(field(dialog, /^Name/), "Somewhere");
    await user.type(field(dialog, /^Longitude/), "abc");
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    expect(within(dialog).getAllByText("Enter a longitude between -180 and 180.")).toHaveLength(2);
    await user.clear(field(dialog, /^Longitude/));
    await user.type(field(dialog, /^Longitude/), "-181");
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    expect(within(dialog).getAllByText("Enter a longitude between -180 and 180.")).toHaveLength(2);
    await user.clear(field(dialog, /^Longitude/));
    await user.type(field(dialog, /^Longitude/), "180");
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    expect(within(dialog).getAllByText("Enter both latitude and longitude, or neither.")).toHaveLength(2);
    expect(field(dialog, /^Latitude/).getAttribute("aria-invalid")).toBe("true");
  });

  it("shows a time zone the server refuses on the time zone field", async () => {
    const { user } = setup();
    const dialog = await openCreate(user);
    await user.type(field(dialog, /^Name/), "Chicago Store");
    await user.selectOptions(field(dialog, /^Time zone/), "America/Chicago");
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    expect((await within(dialog).findAllByText(/unknown time zone/)).length).toBe(2);
    expect(field(dialog, /^Time zone/).getAttribute("aria-invalid")).toBe("true");
  });

  it("shows an unknown hierarchy node on the hierarchy node field", async () => {
    const { platform, user } = setup();
    const dialog = await openCreate(user);
    await user.type(field(dialog, /^Name/), "Somewhere");
    const nodeSelect = field(dialog, /^Hierarchy node/) as HTMLSelectElement;
    await waitFor(() => expect(nodeSelect.options.length).toBe(3));
    await user.selectOptions(nodeSelect, makeNode(2).id);
    platform.nodes.splice(0, platform.nodes.length); // removed meanwhile
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    expect((await within(dialog).findAllByText("Hierarchy node does not exist")).length).toBe(2);
  });

  it("still allows saving without a node when nodes fail to load", async () => {
    const platform = createFakePlatform([], { locations: [makeLocation(1)] });
    platform.failNext("GET", "/api/platform/hierarchy-nodes", () => problemResponse(500, "internal_error", "x"));
    const { user } = setup({ platform });
    const dialog = await openCreate(user);
    const nodeSelect = field(dialog, /^Hierarchy node/) as HTMLSelectElement;
    expect(await within(dialog).findByText("Could not load hierarchy nodes. You can save without one.")).toBeTruthy();
    expect(nodeSelect.disabled).toBe(true);
    await user.type(field(dialog, /^Name/), "No Node");
    await user.click(within(dialog).getByRole("button", { name: "Create location" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("edits with current values, keeps an unlisted saved zone, and saves", async () => {
    const platform = createFakePlatform([], {
      locations: [
        makeLocation(1, {
          tags: ["kitchen"],
          latitude: 12.5,
          longitude: 77.5,
          timeZone: "Asia/Kolkata",
          hierarchyNodeId: makeNode(1).id,
        }),
      ],
      nodes: [makeNode(1, { name: "North" })],
    });
    const { user } = setup({ platform });
    await screen.findByText("Location 01");
    await user.click(await screen.findByRole("button", { name: "Actions for Location 01" }));
    await user.click(screen.getByRole("button", { name: "Edit Location 01" }));
    const dialog = screen.getByRole("dialog", { name: "Edit location" });
    expect(field(dialog, /^Name/).value).toBe("Location 01");
    expect(field(dialog, /^Latitude/).value).toBe("12.5");
    expect(field(dialog, /^Time zone/).value).toBe("Asia/Kolkata");
    expect(within(dialog).getByText("kitchen")).toBeTruthy();
    await waitFor(() => expect(field(dialog, /^Hierarchy node/).value).toBe(makeNode(1).id));
    await user.clear(field(dialog, /^City/));
    await user.type(field(dialog, /^City/), "Bengaluru");
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const put = platform.calls.find((c) => c.method === "PUT")!;
    expect(put.path).toBe(`/api/platform/locations/${makeLocation(1).id}`);
    expect(put.body).toMatchObject({
      code: "L001",
      city: "Bengaluru",
      tags: ["kitchen"],
      latitude: 12.5,
      timeZone: "Asia/Kolkata",
      hierarchyNodeId: makeNode(1).id,
    });
    expect(await screen.findByText("Location updated")).toBeTruthy();
  });

  it("archives after confirming", async () => {
    const { platform, user } = setup();
    await screen.findByText("Location 01");
    await user.click(await screen.findByRole("button", { name: "Actions for Location 01" }));
    await user.click(screen.getByRole("button", { name: "Archive Location 01" }));
    await user.click(within(screen.getByRole("dialog", { name: "Archive location?" })).getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(screen.queryByText("Location 01")).toBeNull());
    expect(platform.calls.some((c) => c.path === `/api/platform/locations/${makeLocation(1).id}/archive`)).toBe(true);
    expect(await screen.findByText("Location archived")).toBeTruthy();
  });
});
