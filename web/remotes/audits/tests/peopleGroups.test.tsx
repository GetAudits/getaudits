import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { groupPersonSeen, mergeFields } from "../src/start/GroupStartPage";
import { GroupStartPage } from "../src/start/GroupStartPage";
import { personSeenProblem, todayIn } from "../src/start/startModel";
import { StartPage } from "../src/start/StartPage";
import { GroupRunPage } from "../src/view/GroupRunPage";
import { expectNoAxeViolations } from "./a11y";
import {
  ANA,
  BEN,
  CO_A,
  FOOD,
  fakeAudits,
  GROUP_REF,
  GROUPS,
  hex,
  LONDON,
  problem,
  ROUND,
  SAFETY,
  SETUP_FIELDS,
  SITE_FIELD,
  STARTABLE,
} from "./fakeAudits";

function Where() {
  const loc = useLocation();
  return <p data-testid="where">{loc.pathname}</p>;
}

/** Fire Safety asks for the person seen; Food Hygiene does not. */
const ASKING = STARTABLE.map((c) => ({ ...c, personSeen: c.id === SAFETY ? "required" : c.id === FOOD ? "off" : "optional" }));

function setup(entry: string, options: Parameters<typeof fakeAudits>[1] = {}) {
  const fake = fakeAudits([], { startable: ASKING, ...options });
  const host = createFakeHost({
    features: REQUIRED_FEATURES,
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter initialEntries={[entry]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/audits/start" element={<StartPage root="/audits/" />} />
            <Route path="/audits/start-group" element={<GroupStartPage root="/audits/" />} />
            <Route path="/audits/groups/:groupRef" element={<GroupRunPage root="/audits/" />} />
            <Route path="/audits/:id" element={<Where />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  const posted = (path: string) => fake.calls.filter((c) => c.method === "POST" && c.path === path).at(-1)?.body;
  return { fake, user, view, posted };
}

afterEach(() => sessionStorage.clear());

describe("person seen rules (FR-009-26)", () => {
  it("asks only when the checklist does, and only for someone offered", () => {
    expect(personSeenProblem("off", "", [])).toBeNull();
    expect(personSeenProblem(undefined, "", [])).toBeNull();
    expect(personSeenProblem("optional", "", [])).toBeNull();
    expect(personSeenProblem("required", "", [{ id: ANA }])).toBe("Choose the person seen");
    expect(personSeenProblem("optional", BEN, [{ id: ANA }])).toBe("Choose a person seen at this location");
    expect(personSeenProblem("required", ANA, [{ id: ANA }])).toBeNull();
  });

  it("takes the strictest setting in a group and each setup field once", () => {
    expect(groupPersonSeen(GROUPS[0])).toBe("optional");
    expect(groupPersonSeen(undefined)).toBe("off");
    const required = { ...GROUPS[0]!, checklists: [{ ...GROUPS[0]!.checklists[1]!, personSeen: "required" as const }] };
    expect(groupPersonSeen(required)).toBe("required");
    expect(mergeFields([SETUP_FIELDS, [SETUP_FIELDS[0]!]]).map((f) => f.id)).toEqual(SETUP_FIELDS.map((f) => f.id));
  });
});

describe("start with a person seen (FR-009-26)", () => {
  it("offers people seen at the location when the checklist asks, and sends the choice", async () => {
    const { user, posted, view } = setup("/audits/start");
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    await user.click(await screen.findByRole("radio", { name: /Fire Safety/ }));
    const person = await screen.findByRole("combobox", { name: /Person seen/ });
    expect(within(person).getByRole("option", { name: "Ana Diaz (Chef)" })).toBeTruthy();
    expect(within(person).getByRole("option", { name: "Ben Ross" })).toBeTruthy();
    await user.type(await screen.findByRole("textbox", { name: /Site manager/ }), "Ada");
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findAllByText("Choose the person seen")).not.toHaveLength(0);
    expect(posted("/api/audits/audits")).toBeUndefined();
    await expectNoAxeViolations(view.container);

    await user.selectOptions(person, "Ana Diaz (Chef)");
    await user.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`/audits/${hex(2001)}`));
    expect(posted("/api/audits/audits")).toMatchObject({ checklistId: SAFETY, personSeenId: ANA });
  });

  it("does not ask when the checklist does not, and sends no person", async () => {
    const { user, posted } = setup("/audits/start");
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    await user.click(await screen.findByRole("radio", { name: /Food Hygiene/ }));
    await user.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(posted("/api/audits/audits")).toBeDefined());
    expect(screen.queryByRole("combobox", { name: /Person seen/ })).toBeNull();
    expect(posted("/api/audits/audits")).toMatchObject({ checklistId: FOOD, personSeenId: null });
  });

  it("links to starting a group audit", async () => {
    setup("/audits/start");
    expect((await screen.findByRole("link", { name: "Start a group audit" })).getAttribute("href")).toBe("/audits/start-group");
  });
});

describe("start a group audit (FR-009-28)", () => {
  it("starts every checklist of the group at the location with one person and setup, then shows the group", async () => {
    const { user, posted, view } = setup("/audits/start-group");
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    expect((screen.getByLabelText(/^Date/) as HTMLInputElement).value).toBe(todayIn("Europe/London"));
    await user.selectOptions(await screen.findByRole("combobox", { name: /Group audit/ }), "Morning round");
    const order = screen.getByRole("group", { name: "Checklists in this group" });
    expect(within(order).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Fire Safety", "Food Hygiene"]);
    const person = await screen.findByRole("combobox", { name: /Person seen/ });
    const manager = await screen.findByRole("textbox", { name: /Site manager/ });
    await user.click(screen.getByRole("button", { name: "Start group audit" }));
    expect(await screen.findAllByText("Site manager is required")).not.toHaveLength(0);
    expect(posted(`/api/audits/group-audits/${ROUND}/start`)).toBeUndefined();
    await expectNoAxeViolations(view.container);

    await user.type(manager, "Ada");
    await user.selectOptions(person, "Ben Ross");
    await user.click(screen.getByRole("button", { name: "Start group audit" }));
    expect(await screen.findByRole("heading", { name: "Morning round" })).toBeTruthy();
    expect(posted(`/api/audits/group-audits/${ROUND}/start`)).toMatchObject({
      companyId: CO_A,
      companyName: "Company A",
      location: { id: LONDON, code: "LON-1", name: "London site", timeZone: "Europe/London" },
      personSeenId: BEN,
      setup: [
        { fieldId: SITE_FIELD, fieldName: "Site manager", fieldType: "text", value: "Ada" },
        { fieldId: SETUP_FIELDS[1]!.id, fieldName: "shift", fieldType: "single_choice", value: "Day" },
      ],
    });
  });

  it("says when no group can start at the location", async () => {
    const { user } = setup("/audits/start-group");
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "Kolkata site");
    expect(await screen.findByText("No group audit can be started at this location. Ask an administrator to add one.")).toBeTruthy();
  });

  it("shows why the service refused the start", async () => {
    const { user, fake } = setup("/audits/start-group");
    fake.failNext("POST", "/api/audits/group-audits/", () =>
      problem(422, "group_not_at_location", "This group audit is not set up for this location"),
    );
    await user.selectOptions(await screen.findByRole("combobox", { name: /Location/ }), "London site (LON-1)");
    await user.selectOptions(await screen.findByRole("combobox", { name: /Group audit/ }), "Morning round");
    await user.type(await screen.findByRole("textbox", { name: /Site manager/ }), "Ada");
    await user.click(screen.getByRole("button", { name: "Start group audit" }));
    expect(await screen.findByText("This group audit is not set up for this location")).toBeTruthy();
  });
});

describe("group run (FR-009-28)", () => {
  it("lists the group's audits in order with links, and how many are submitted", async () => {
    const { view } = setup(`/audits/groups/${GROUP_REF}`, { submittedInRun: 1 });
    const table = await screen.findByRole("table", { name: "Audits in this group" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual(["Fire SafetyR-0101Submitted92.4%", "Food HygieneR-0102In progress"]);
    expect(within(rows[1]!).getByRole("link", { name: "Food Hygiene" }).getAttribute("href")).toBe(`/audits/${hex(2102)}`);
    expect(screen.getByText("1 of 2 submitted")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("shows the group as done once every audit is submitted", async () => {
    setup(`/audits/groups/${GROUP_REF}`, { submittedInRun: 2 });
    expect(await screen.findByText("Done: all audits submitted")).toBeTruthy();
  });

  it("shows an error with a retry when the group cannot load", async () => {
    const { user, fake } = setup(`/audits/groups/${GROUP_REF}`);
    fake.failNext("GET", "/api/audits/group-runs/", () => problem(404, "not_found", "Group start not found"));
    await user.click(await screen.findByRole("button", { name: /Retry|Try again/ }));
    expect(await screen.findByRole("table", { name: "Audits in this group" })).toBeTruthy();
  });
});
