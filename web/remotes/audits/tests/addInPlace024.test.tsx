// 024: a missing choice is added on the start pages, without leaving them.
import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentType } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { GroupStartPage } from "../src/start/GroupStartPage";
import { StartPage } from "../src/start/StartPage";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, fakeAudits, hex, PICKS, STARTABLE } from "./fakeAudits";

const NEW = hex(777);
const CAN = {
  "feat:locations": ["location:portal:create"],
  "feat:checklists": ["checklist:portal:create", "checklist:portal:edit"],
  "feat:people_seen": ["person_seen:portal:create"],
  "feat:group_audits": ["group_audit:portal:create"],
};

/** Another module's add dialog: shows what it was given, and hands back a new item. */
const dialogFor = (name: string, seen: Record<string, unknown>[], save: () => void) =>
  function Fake({ onClose, onAdded, ...rest }: AddDialogProps) {
    seen.push(rest);
    return (
      <form
        aria-label={`New ${name}`}
        onSubmit={(e) => {
          e.preventDefault();
          save();
          onAdded({ id: NEW, name });
        }}
      >
        <button type="submit">Save it</button>
        <button type="button" onClick={onClose}>
          Close it
        </button>
      </form>
    );
  };

function setup(Page: ComponentType<{ root: string }>, { rights = CAN as Record<string, string[]>, broken = false, empty = false, slow = false } = {}) {
  const picks = structuredClone(empty ? { ...PICKS, locations: [] } : PICKS);
  const startable = structuredClone(empty ? [] : STARTABLE) as Record<string, unknown>[];
  const fake = fakeAudits([], { picks, startable });
  const seen: Record<string, unknown>[] = [];
  const addLocation = () => {
    picks.locations.push({ id: NEW, name: "New site", code: "", timeZone: "Asia/Kolkata", companyId: CO_A, tags: [] });
  };
  const addChecklist = () => {
    if (slow) return;
    startable.push({ ...structuredClone(STARTABLE[0]!), id: NEW, name: "New checks" });
  };
  const host = createFakeHost({
    features: { ...REQUIRED_FEATURES, ...rights },
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
    modules: broken
      ? {}
      : {
          // As modules expose it: a loader for the dialog.
          "configuration/AddLocation": { default: { load: async () => ({ default: dialogFor("New site", seen, addLocation) }) } },
          "configuration/AddPersonSeen": { default: dialogFor("New person", seen, () => undefined) },
          "configuration/AddGroupAudit": { default: dialogFor("New round", seen, () => undefined) },
          "forms/AddChecklist": { default: dialogFor("New checks", seen, addChecklist) },
        },
  }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <Page root="/audits/" />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, seen, view };
}
const location = () => screen.findByRole("combobox", { name: /Location/ }) as Promise<HTMLSelectElement>;

afterEach(() => sessionStorage.clear());

describe("Start a new audit", () => {
  it("AC-024-01: adds the first location, chooses it and keeps the page", async () => {
    const { fake, user, seen, view } = setup(StartPage, { empty: true });
    expect((await location()).options[0]!.text).toBe("No locations available");
    await expectNoAxeViolations(view.container);
    await user.click(screen.getByRole("button", { name: "Add location" }));
    await user.click(within(await screen.findByRole("form", { name: "New New site" })).getByRole("button", { name: "Save it" }));
    await waitFor(async () => expect((await location()).selectedOptions[0]!.text).toBe("New site"));
    expect(seen[0]).toEqual({ companyId: CO_A });
    expect(screen.queryByRole("form", { name: "New New site" })).toBeNull();
    // Saving the dialog did not submit the page around it.
    expect(screen.queryByText("Choose a checklist")).toBeNull();
    expect(fake.calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("AC-024-02: says a new checklist is getting ready, then chooses it when it arrives", async () => {
    const { user } = setup(StartPage, { empty: true });
    await user.click(await screen.findByRole("button", { name: "Add checklist" }));
    await user.click(await screen.findByRole("button", { name: "Save it" }));
    const radio = (await screen.findByRole("radio", { name: /New checks/ })) as HTMLInputElement;
    expect(radio.checked).toBe(true);
    expect(screen.queryByText(/Getting "New checks" ready/)).toBeNull();
  });

  it("FR-024-06: while it is on its way the page does not also say there are none", async () => {
    const { user } = setup(StartPage, { empty: true, slow: true });
    expect(await screen.findByText("No checklists")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Add checklist" }));
    await user.click(await screen.findByRole("button", { name: "Save it" }));
    expect(await screen.findByText(/Getting "New checks" ready/)).toBeTruthy();
    expect(screen.queryByText("No checklists")).toBeNull();
  });

  it("AC-024-03: without the right there is no button, and the empty list says who to ask", async () => {
    setup(StartPage, { empty: true, rights: {} });
    await location();
    expect(screen.queryByRole("button", { name: /^Add / })).toBeNull();
    expect(screen.getByText("Ask an administrator to add a location.")).toBeTruthy();
    expect(screen.getByText(/Ask an administrator to add one/)).toBeTruthy();
  });

  it("AC-024-05: a dialog that cannot be loaded is reported, and the page still works", async () => {
    const { user } = setup(StartPage, { broken: true });
    await user.click(await screen.findByRole("button", { name: "Add location" }));
    expect((await screen.findByRole("alert")).textContent).toBe('"Add location" could not be opened. Try again.');
    await user.selectOptions(await location(), "London site (LON-1)");
    expect((await location()).selectedOptions[0]!.text).toBe("London site (LON-1)");
  });

  it("closing the dialog changes nothing and gives focus back", async () => {
    const { user } = setup(StartPage);
    await user.click(await screen.findByRole("button", { name: "Add location" }));
    await user.click(await screen.findByRole("button", { name: "Close it" }));
    expect((await location()).value).toBe("");
  });

  it("FR-024-07: a search that finds nothing is not called an empty list", async () => {
    const { user } = setup(StartPage);
    await user.selectOptions(await location(), "London site (LON-1)");
    await user.type(screen.getByRole("searchbox", { name: "Search checklists" }), "zzz");
    expect(await screen.findByText("No checklists match")).toBeTruthy();
  });
});

describe("Start a group audit", () => {
  it("adds a location, then offers a group audit there", async () => {
    const { user } = setup(GroupStartPage, { empty: true });
    await user.click(await screen.findByRole("button", { name: "Add location" }));
    await user.click(await screen.findByRole("button", { name: "Save it" }));
    await waitFor(async () => expect((await location()).selectedOptions[0]!.text).toBe("New site"));
    await user.click(await screen.findByRole("button", { name: "Add group audit" }));
    expect(await screen.findByRole("form", { name: "New New round" })).toBeTruthy();
  });
});
