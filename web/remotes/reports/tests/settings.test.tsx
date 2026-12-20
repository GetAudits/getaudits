import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { REPORTS, REQUIRED_FEATURES } from "../src/features";
import { SettingsPage } from "../src/settings/SettingsPage";
import { draftOf, inputOf, problemsOf } from "../src/settings/settingsModel";
import { expectNoAxeViolations } from "./a11y";
import { CHECKLIST, fakeReports, hex, LOGO } from "./fakeReports";

function setup(features: Record<string, string[]> = REQUIRED_FEATURES) {
  const fake = fakeReports();
  const host = createFakeHost({ features, apiClient: fake.apiClient }).host();
  const user = userEvent.setup();
  const view = render(
    <MemoryRouter>
      <HostProvider value={host}>
        <ToastProvider>
          <SettingsPage />
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view };
}

const VIEW_ONLY = { "feat:reports": [REPORTS.view] };

afterEach(() => vi.restoreAllMocks());

describe("settings model", () => {
  it("keeps hidden parts at the end and refuses empty or long values", () => {
    const d = draftOf({ parts: ["summary", "header"] });
    expect(d.parts.filter((p) => p.shown).map((p) => p.key)).toEqual(["summary", "header"]);
    expect(inputOf(d).parts).toEqual(["summary", "header"]);
    expect(problemsOf({ ...d, title: " " }).title).toBe("Enter a title.");
    expect(problemsOf({ ...d, parts: d.parts.map((p) => ({ ...p, shown: false })) }).parts).toBe("Show at least one part.");
    expect(problemsOf({ ...d, confidentiality: { enabled: true, text: "" } }).confidentiality).toBe("Enter the text, or turn it off.");
  });
});

describe("report settings", () => {
  it("saves the tenant settings with the parts, texts and logo chosen", async () => {
    const { user, fake, view } = setup();
    const form = await screen.findByRole("form", { name: "Report settings: All checklists" });
    expect(within(form).getByText("Default settings: nothing saved yet.")).toBeTruthy();
    const title = within(form).getByRole("textbox", { name: /^Title/ });
    await user.clear(title);
    await user.type(title, "Site audit");
    await user.click(within(form).getByRole("checkbox", { name: "Show Setup" }));
    await user.click(within(form).getByRole("checkbox", { name: "Show the confidentiality text" }));
    await user.type(within(form).getByRole("textbox", { name: "Confidentiality text" }), "Internal");
    const primary = within(form).getByRole("group", { name: "Primary logo" });
    await user.selectOptions(within(primary).getByRole("combobox", { name: "Logo" }), LOGO);
    await user.selectOptions(within(primary).getByRole("combobox", { name: "Placement" }), "right");
    await user.click(within(form).getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(fake.last("PUT", "/api/reports/settings")).toBeTruthy());
    const body = fake.last("PUT", "/api/reports/settings")!.body as Record<string, unknown>;
    expect(body.title).toBe("Site audit");
    expect(body.parts).not.toContain("setup");
    expect(body.confidentiality).toEqual({ enabled: true, text: "Internal" });
    expect(body.logos).toEqual({ primary: { logoId: LOGO, placement: "right" }, secondary: null });
    expect(await within(form).findByText("Version 2.")).toBeTruthy();
    await expectNoAxeViolations(view.container);
  });

  it("shows problems on the form and sends nothing", async () => {
    const { user, fake } = setup();
    const form = await screen.findByRole("form", { name: "Report settings: All checklists" });
    await user.clear(within(form).getByRole("textbox", { name: /^Title/ }));
    await user.click(within(form).getByRole("button", { name: "Save settings" }));
    expect(await within(form).findByText("Enter a title.")).toBeTruthy();
    expect(fake.last("PUT", "/api/reports/settings")).toBeUndefined();
  });

  it("previews the draft on a sample audit", async () => {
    const { user, fake } = setup();
    const form = await screen.findByRole("form", { name: "Report settings: All checklists" });
    const title = within(form).getByRole("textbox", { name: /^Title/ });
    await user.clear(title);
    await user.type(title, "Draft title");
    await user.click(within(form).getByRole("button", { name: "Preview" }));
    const preview = await screen.findByRole("region", { name: "Preview on a sample audit" });
    expect(within(preview).getByRole("article", { name: "Draft title AUD-000005" })).toBeTruthy();
    expect(within(preview).getByText(/Sample checklist/)).toBeTruthy();
    expect(fake.last("PUT", "/api/reports/settings")).toBeUndefined();
  });

  it("adds a checklist's own settings and removes them again", async () => {
    const { user, fake } = setup();
    await screen.findByRole("form", { name: "Report settings: All checklists" });
    await user.selectOptions(screen.getByRole("combobox", { name: "Add settings for a checklist" }), CHECKLIST);
    await user.click(screen.getByRole("button", { name: "Add" }));
    const form = await screen.findByRole("form", { name: "Report settings: Fire" });
    expect(within(form).getByText("This checklist uses the settings for all checklists until you save its own.")).toBeTruthy();
    await user.click(within(form).getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(fake.last("PUT", `/api/reports/settings/checklists/${CHECKLIST}`)).toBeTruthy());
    expect(await within(form).findByText("Version 1.")).toBeTruthy();
    await user.click(within(form).getByRole("button", { name: "Use the settings for all checklists" }));
    const dialog = await screen.findByRole("dialog", { name: "Remove the settings of Fire?" });
    await user.click(within(dialog).getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(fake.last("POST", `/api/reports/settings/checklists/${CHECKLIST}/remove`)).toBeTruthy());
    expect(fake.state.overrides.size).toBe(0);
  });

  it("uploads a logo and refuses a file of the wrong type", async () => {
    const { user, fake } = setup();
    const store = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    await screen.findByRole("form", { name: "Report settings: All checklists" });
    const input = screen.getByLabelText("Add a logo (PNG or JPEG, at most 1 MB)");
    await user.upload(input, new File(["x"], "new.png", { type: "image/png" }));
    await waitFor(() => expect(fake.last("POST", `/api/reports/logos/${hex(40)}/complete`)).toBeTruthy());
    expect(store).toHaveBeenCalledWith("https://store.example.test/upload", expect.objectContaining({ method: "POST" }));
    expect(fake.last("POST", "/api/reports/logos")!.body).toEqual({ fileName: "new.png", contentType: "image/png", size: 1 });
    expect(await screen.findByRole("button", { name: "Archive new.png" })).toBeTruthy();
    await userEvent.setup({ applyAccept: false }).upload(input, new File(["x"], "doc.gif", { type: "image/gif" }));
    expect(await screen.findByText("Choose a PNG or JPEG image.")).toBeTruthy();
  });

  it("archives a logo, and explains when settings still use it", async () => {
    const { user, fake } = setup();
    fake.state.tenant.settings.logos = { primary: { logoId: LOGO, placement: "left" }, secondary: null } as never;
    await screen.findByRole("form", { name: "Report settings: All checklists" });
    await user.click(screen.getByRole("button", { name: "Archive brand.png" }));
    expect(await screen.findByText("Report settings still use this logo.")).toBeTruthy();
    fake.state.tenant.settings.logos = { primary: null, secondary: null };
    await user.click(screen.getByRole("button", { name: "Archive brand.png" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Archive brand.png" })).toBeNull());
  });

  it("is read only without edit access", async () => {
    const { view } = setup(VIEW_ONLY);
    const form = await screen.findByRole("form", { name: "Report settings: All checklists" });
    expect((within(form).getByRole("textbox", { name: /^Title/ }) as HTMLInputElement).readOnly).toBe(true);
    expect(within(form).queryByRole("button", { name: "Save settings" })).toBeNull();
    expect(within(form).queryByRole("button", { name: "Preview" })).toBeNull();
    expect(screen.queryByLabelText("Add a logo (PNG or JPEG, at most 1 MB)")).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Add settings for a checklist" })).toBeNull();
    await expectNoAxeViolations(view.container);
  });
});
