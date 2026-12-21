import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type Governance } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import {
  available,
  choicesFromLink,
  groupByDepartment,
  setupErrors,
  todayIn,
} from "../src/start/startModel";
import { StartPage } from "../src/start/StartPage";
import { expectNoAxeViolations } from "./a11y";
import {
  CO_A,
  DEPT,
  fakeAudits,
  FOOD,
  GRACE,
  hex,
  KOLKATA,
  LOCKED,
  LONDON,
  ME,
  PICKS,
  problem,
  SAFETY,
  SETUP_FIELDS,
  SHIFT_FIELD,
  SITE_FIELD,
  STARTABLE,
} from "./fakeAudits";

function Where() {
  const loc = useLocation();
  return <p data-testid="where">{loc.pathname}</p>;
}

function setup(entry = "/audits/start", picks = PICKS, governance?: Governance) {
  const fake = fakeAudits([], { picks });
  const host = createFakeHost({
    features: REQUIRED_FEATURES,
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
    ...(governance ? { governance } : {}),
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[entry]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/audits/start" element={<StartPage root="/audits/" />} />
            <Route path="/audits/:id" element={<Where />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const started = () => fake.calls.find((c) => c.method === "POST" && c.path === "/api/audits/audits")?.body;
  return { fake, user, view, started };
}

afterEach(() => sessionStorage.clear());

describe("start screen, by location", () => {
  it("lists checklists available at the location by department with versions, then starts", async () => {
    const { user, started } = setup();
    const location = await screen.findByRole("combobox", { name: /Location/ });
    await user.selectOptions(location, "London site (LON-1)");
    const kitchen = await screen.findByRole("group", { name: "Kitchen" });
    expect(within(kitchen).getByText(/Fire Safety/).textContent).toContain("v2");
    expect(within(screen.getByRole("group", { name: "No department" })).getByText(/Food Hygiene/)).toBeTruthy();
    expect(screen.queryByText(/Kolkata only/)).toBeNull();
    expect((screen.getByLabelText(/^Date/) as HTMLInputElement).value).toBe(todayIn("Europe/London"));
    await user.click(within(screen.getByRole("group", { name: "No department" })).getByRole("radio", { name: /Food Hygiene/ }));
    await user.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/audits/${hex(2001)}`));
    expect(started()).toMatchObject({
      companyId: CO_A,
      companyName: "Company A",
      location: { id: LONDON, code: "LON-1", name: "London site", timeZone: "Europe/London" },
      checklistId: FOOD,
      auditorId: ME,
      auditorName: "Dev User",
      setup: [],
      occurrenceId: null,
    });
  });

  it("asks for mandatory setup fields before Start and sends them with their names", async () => {
    const { user, started } = setup();
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    await user.click(await screen.findByRole("radio", { name: /Fire Safety/ }));
    const manager = await screen.findByRole("textbox", { name: /Site manager/ });
    expect((screen.getByRole("combobox", { name: /shift/ }) as HTMLSelectElement).value).toBe("Day");
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findAllByText("Site manager is required")).not.toHaveLength(0);
    expect(started()).toBeUndefined();
    await user.type(manager, "Ada");
    await user.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(started()).toBeDefined());
    expect(started()!.setup).toEqual([
      { fieldId: SITE_FIELD, fieldName: "Site manager", fieldType: "text", value: "Ada" },
      { fieldId: SHIFT_FIELD, fieldName: "shift", fieldType: "single_choice", value: "Day" },
    ]);
  });

  it("names only the user as auditor without others", async () => {
    setup();
    const auditor = (await screen.findByRole("combobox", { name: /Auditor/ })) as HTMLSelectElement;
    expect(auditor.disabled).toBe(true);
    expect(auditor.value).toBe(ME);
  });

  it("offers other auditors when the platform lists them", async () => {
    const { user, started } = setup("/audits/start", {
      ...PICKS,
      users: [...PICKS.users, { id: GRACE, name: "Grace Hopper", email: null, tags: [] }],
    });
    await user.selectOptions(await screen.findByRole("combobox", { name: /Auditor/ }), "Grace Hopper");
    await user.selectOptions(screen.getByRole("combobox", { name: /Location/ }), "Kolkata site");
    await user.click(await screen.findByRole("radio", { name: /Kolkata only/ }));
    await user.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(started()).toMatchObject({ auditorId: GRACE, auditorName: "Grace Hopper", checklistId: LOCKED }));
  });

  it("shows the server's refusal", async () => {
    const { user, fake } = setup();
    fake.failNext("POST", "/api/audits/audits", () => problem(422, "checklist_not_available", "This checklist is no longer published"));
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    await user.click(await screen.findByRole("radio", { name: /Food Hygiene/ }));
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findByText("This checklist is no longer published")).toBeTruthy();
  });

  it("sends the position when the rules ask for one at start, and shows the service's refusal (009 T15)", async () => {
    const geo = { getCurrentPosition: vi.fn((ok: PositionCallback) => ok({ coords: { latitude: 22.57, longitude: 88.36, accuracy: 30 }, timestamp: Date.parse("2026-12-18T09:00:00Z") } as GeolocationPosition)) };
    Object.defineProperty(navigator, "geolocation", { value: geo, configurable: true });
    try {
      const governance: Governance = { captureAtStart: "required", captureAtCompletion: "off", stampPhotos: false, galleryPhotoDetails: false, accuracyMeters: 25, dateFormat: "D MMM YYYY" };
      const { user, fake, started } = setup("/audits/start", PICKS, governance);
      fake.failNext("POST", "/api/audits/audits", () =>
        problem(422, "location_not_accurate", "Your location is accurate to 30 m; this audit needs 25 m or better to start. Move to open sky and try again."),
      );
      await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
      await user.click(await screen.findByRole("radio", { name: /Food Hygiene/ }));
      await user.click(screen.getByRole("button", { name: "Start" }));
      expect(await screen.findByText(/Your location is accurate to 30 m/)).toBeTruthy();
      expect(started()).toMatchObject({ position: { latitude: 22.57, longitude: 88.36, accuracyMeters: 30, capturedAt: "2026-12-18T09:00:00.000Z" } });
    } finally {
      Reflect.deleteProperty(navigator, "geolocation");
    }
  });

  it("asks for no position when capture at start is off", async () => {
    const { user, started } = setup();
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    await user.click(await screen.findByRole("radio", { name: /Food Hygiene/ }));
    await user.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(started()).toBeTruthy());
    expect(started()).not.toHaveProperty("position");
  });

  it("has no accessibility violations", async () => {
    const { user, view } = setup();
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    await user.click(await screen.findByRole("radio", { name: /Fire Safety/ }));
    await screen.findByRole("textbox", { name: /Site manager/ });
    await expectNoAxeViolations(view.container);
  });
});

describe("start screen, by checklist", () => {
  it("offers only the locations where the checklist is available and keeps choices across modes", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "Start with checklist" }));
    await user.click(await screen.findByRole("radio", { name: /Kolkata only/ }));
    const location = screen.getByRole("combobox", { name: /Location/ });
    await waitFor(() => expect(within(location).queryByRole("option", { name: /London site/ })).toBeNull());
    await user.selectOptions(location, "Kolkata site");
    expect((screen.getByLabelText(/^Date/) as HTMLInputElement).value).toBe(todayIn("Asia/Kolkata"));
    await user.click(screen.getByRole("button", { name: "Start with location" }));
    expect((screen.getByRole("combobox", { name: /Location/ }) as HTMLSelectElement).value).toBe(KOLKATA);
    expect((screen.getByRole("radio", { name: /Kolkata only/ }) as HTMLInputElement).checked).toBe(true);
  });

  it("searches checklists by name", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: "Start with checklist" }));
    await user.type(screen.getByRole("searchbox", { name: "Search checklists" }), "food{Enter}");
    await waitFor(() => expect(screen.queryByRole("radio", { name: /Fire Safety/ })).toBeNull());
    expect(screen.getByRole("radio", { name: /Food Hygiene/ })).toBeTruthy();
  });
});

describe("start from a schedule occurrence", () => {
  it("fills in the occurrence's location, checklist and date and links the audit", async () => {
    const occurrence = hex(3001);
    const { user, started } = setup(
      `/audits/start?occurrence=${occurrence}&companyId=${CO_A}&locationId=${LONDON}&checklistId=${FOOD}&date=2027-01-11`,
    );
    expect(await screen.findByText(/linked to it/)).toBeTruthy();
    await waitFor(() => expect((screen.getByRole("combobox", { name: /Location/ }) as HTMLSelectElement).value).toBe(LONDON));
    expect((screen.getByLabelText(/^Date/) as HTMLInputElement).value).toBe("2027-01-11");
    await user.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(started()).toMatchObject({ occurrenceId: occurrence, checklistId: FOOD, auditDate: "2027-01-11" }));
  });
});

describe("start model", () => {
  const [safety, food, locked] = STARTABLE;
  const [london, kolkata] = PICKS.locations;

  it("applies association rules by checklist, department or tag, and company", () => {
    expect(available(locked!, kolkata!, PICKS.rules)).toBe(true);
    expect(available(locked!, london!, PICKS.rules)).toBe(false);
    expect(available(food!, london!, PICKS.rules)).toBe(true);
    const byDept = [{ ...PICKS.rules[0]!, checklistIds: [], departmentIds: [DEPT], companyId: "f".repeat(32) }];
    expect(available(safety!, kolkata!, byDept)).toBe(false);
  });

  it("groups by department name with No department last, and searches", () => {
    const groups = groupByDepartment(STARTABLE, (id) => (id === DEPT ? "Kitchen" : "Bar"));
    expect(groups.map((g) => g.name)).toEqual(["Bar", "Kitchen", "No department"]);
    expect(groupByDepartment(STARTABLE, () => "D", "fire").flatMap((g) => g.checklists.map((c) => c.id))).toEqual([SAFETY]);
  });

  it("works out today in a time zone", () => {
    const at = new Date("2027-01-10T20:00:00Z");
    expect(todayIn("Asia/Kolkata", at)).toBe("2027-01-11");
    expect(todayIn("Europe/London", at)).toBe("2027-01-10");
    expect(todayIn("Not/AZone", at)).toBe("2027-01-10");
  });

  it("checks mandatory, number and email setup fields", () => {
    const number = { ...SETUP_FIELDS[0]!, id: "n", fieldType: "number", mandatory: false, displayName: "Count" };
    const email = { ...SETUP_FIELDS[0]!, id: "e", fieldType: "email", mandatory: false, displayName: "Email" };
    expect(setupErrors([SETUP_FIELDS[0]!, number, email], { n: "x", e: "nope" })).toEqual({
      [SITE_FIELD]: "Site manager is required",
      n: "Count must be a number",
      e: "Email must be an email address",
    });
  });

  it("reads only well formed ids and dates from a link", () => {
    expect(choicesFromLink(new URLSearchParams("occurrence=xyz&locationId=" + LONDON + "&date=11-01-2027"))).toEqual({ locationId: LONDON });
  });
});
