import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { MEDIA } from "../src/features";
import { activeCount, filtersUsed, NO_FILTERS, toQuery } from "../src/gallery/query";
import { openFile } from "../src/shared/openFile";
import { expectNoAxeViolations } from "./a11y";
import { COMPANY, hex, report } from "./fakeMedia";
import { setup } from "./render";

vi.mock("../src/shared/openFile", () => ({ openFile: vi.fn() }));

afterEach(() => {
  vi.mocked(openFile).mockClear();
  vi.useRealTimers();
});

const lastList = (calls: { method: string; path: string; query: URLSearchParams }[]) =>
  calls.filter((c) => c.method === "GET" && c.path === "/api/media/items").at(-1)!.query;

describe("gallery query", () => {
  it("sends only what is set and clamps scores", () => {
    const q = toQuery({ ...NO_FILTERS, q: "  door ", companyId: COMPANY.id, failedOnly: true, scoreMin: "150", scoreMax: "x" }, "photo", "oldest", 2, 24);
    expect(q).toMatchObject({ tab: "photo", sort: "oldest", page: 2, q: "door", companyId: [COMPANY.id], failedOnly: true, scoreMin: 100 });
    expect(q.scoreMax).toBeUndefined();
    expect(q.locationId).toBeUndefined();
    expect(q.hasComment).toBeUndefined();
  });

  it("counts filters without search and names them for the cover", () => {
    const f = { ...NO_FILTERS, q: "door", companyId: COMPANY.id, failedOnly: true, actionStatus: "closed" as const };
    expect(activeCount(f)).toBe(3);
    expect(filtersUsed(f, (_k, v) => (v === COMPANY.id ? COMPANY.name : v))).toEqual([
      { label: "Search", value: "door" },
      { label: "Company", value: COMPANY.name },
      { label: "Action status", value: "Closed" },
      { label: "Failed questions only", value: "Yes" },
    ]);
  });
});

describe("Media gallery (FR-009-10, FR-009-11)", () => {
  it("shows tabs with counts and cards that say what each file is", async () => {
    const { view } = setup(<App />);
    expect(await screen.findByRole("heading", { name: "Media gallery" })).toBeTruthy();
    // The tab renders before its count arrives; wait for the count, not just the tab.
    expect(await screen.findByRole("tab", { name: /All\D*3/ })).toBeTruthy();
    const grid = await screen.findByRole("list", { name: "Media" });
    const cards = within(grid).getAllByRole("listitem");
    expect(cards).toHaveLength(3);
    expect(cards[0]!.textContent).toContain("Photo from Audit R-1, failed question");
    expect(cards[1]!.textContent).toContain("Video from Audit R-2");
    expect(cards[2]!.textContent).toContain("Document from Action ACT-7 Fix the door");
    // The photo shows its picture through the owner's short-lived link.
    const img = await within(cards[0]!).findByRole("img");
    expect(img.getAttribute("src")).toBe("https://files.test/photo-1.png");
    expect(img.getAttribute("alt")).toBe("Photo for Is the fire door closed?");
    await expectNoAxeViolations(view.container);
  });

  it("asks the service for a tab, a sort and the filters", async () => {
    const { user, fake } = setup(<App />);
    await screen.findByRole("list", { name: "Media" });
    await user.click(screen.getByRole("tab", { name: /Videos/ }));
    await waitFor(() => expect(lastList(fake.calls).get("tab")).toBe("video"));
    await user.selectOptions(screen.getByLabelText("Sort"), "oldest");
    await waitFor(() => expect(lastList(fake.calls).get("sort")).toBe("oldest"));
    await user.click(screen.getByRole("tab", { name: /All/ }));
    await user.selectOptions(await screen.findByLabelText("Company"), COMPANY.name);
    await waitFor(() => expect(lastList(fake.calls).get("companyId")).toBe(COMPANY.id));
    await user.click(screen.getByLabelText("Failed questions only"));
    await waitFor(() => expect(lastList(fake.calls).get("failedOnly")).toBe("true"));
    // Department and tag names come from the platform.
    expect(within(screen.getByLabelText("Department")).getByText("Kitchen")).toBeTruthy();
    expect(within(screen.getByLabelText("Question tag")).getByText("Fire")).toBeTruthy();
    expect(await screen.findAllByRole("listitem")).toHaveLength(2);
  });

  it("searches", async () => {
    const { user, fake } = setup(<App />);
    await screen.findByRole("list", { name: "Media" });
    await user.type(screen.getByRole("searchbox", { name: "Search media" }), "invoice{Enter}");
    await waitFor(() => expect(lastList(fake.calls).get("q")).toBe("invoice"));
    await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(1));
  });

  it("shows a list with a column per fact and says when nothing matches", async () => {
    const { user } = setup(<App />, { items: [] });
    expect(await screen.findByText("No media found")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "List" }));
    expect(await screen.findByText("No media matches these filters.")).toBeTruthy();
    expect(screen.queryByLabelText("Thumbnail size")).toBeNull();
  });

  it("makes a media report of the selection with the filters on its cover (FR-009-12)", async () => {
    const { user, fake } = setup(<App />);
    await screen.findByRole("list", { name: "Media" });
    await user.selectOptions(screen.getByLabelText("Source"), "audit");
    await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(2));
    await user.click(screen.getByRole("button", { name: "Select this page" }));
    expect(screen.getByText("2 items selected")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Make media report" }));
    const dialog = await screen.findByRole("dialog", { name: "Make media report" });
    expect(dialog.textContent).toContain("Source: Audits");
    await user.click(within(dialog).getByRole("button", { name: "Make report" }));
    expect(within(dialog).getByText("Enter a title.")).toBeTruthy();
    await user.type(within(dialog).getByLabelText(/Title/), "Fire doors");
    await user.click(within(dialog).getByRole("button", { name: "Make report" }));
    expect(await screen.findByRole("heading", { name: "Media reports" })).toBeTruthy();
    const post = fake.calls.find((c) => c.method === "POST")!;
    expect(post.body).toEqual({ title: "Fire doors", itemIds: [hex(101), hex(102)], filters: [{ label: "Source", value: "Audits" }] });
    const row = (await screen.findByText("Fire doors")).closest("tr")!;
    expect(row.textContent).toContain("Being made");
  });

  it("explains a refused report in the dialog", async () => {
    const { user } = setup(<App />, { fail: { "POST /reports": { status: 422, code: "items_unavailable", message: "Some items are no longer in the gallery" } } });
    await screen.findByRole("list", { name: "Media" });
    await user.click(screen.getByLabelText("Select photo-1.png"));
    await user.click(screen.getByRole("button", { name: "Make media report" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/Title/), "One");
    await user.click(within(dialog).getByRole("button", { name: "Make report" }));
    expect(await within(dialog).findByText("Some items are no longer in the gallery")).toBeTruthy();
  });

  it("hides media reports from people who may only view", async () => {
    setup(<App />, { features: { "feat:media": [MEDIA.view] } });
    await screen.findByRole("list", { name: "Media" });
    expect(screen.queryByRole("button", { name: "Make media report" })).toBeNull();
  });

  it("tells people without the feature to ask for access", async () => {
    setup(<App />, { features: {} });
    expect(await screen.findByText("No access to the media gallery")).toBeTruthy();
  });

  it("offers a retry when the gallery fails to load", async () => {
    const { user, fake } = setup(<App />, { fail: { "GET /items": { status: 503, code: "unavailable", message: "Down" } } });
    expect(await screen.findByText("Could not load the media gallery")).toBeTruthy();
    const before = fake.calls.length;
    await user.click(screen.getByRole("button", { name: /Try again|Retry/ }));
    await waitFor(() => expect(fake.calls.length).toBeGreaterThan(before));
  });
});

describe("Media item (FR-009-11)", () => {
  it("shows the file large with its question, answer, comment and record", async () => {
    const { view } = setup(<App />, { path: `/media/items/${hex(101)}` });
    expect(await screen.findByRole("heading", { name: "photo-1.png" })).toBeTruthy();
    expect((await screen.findByRole("img")).getAttribute("src")).toBe("https://files.test/photo-1.png");
    const facts = view.container.querySelector("dl")!;
    expect(facts.textContent).toContain("Is the fire door closed?");
    expect(facts.textContent).toContain("Wedged open");
    expect(facts.textContent).toContain("Failed question");
    expect(facts.textContent).toContain("Kitchen");
    expect(facts.textContent).toContain("(Europe/London)");
    expect(screen.getByRole("link", { name: "Open audit R-1" }).getAttribute("href")).toBe(`/audits/${hex(201)}`);
    expect(screen.getByRole("link", { name: "Download" }).getAttribute("href")).toBe("https://files.test/photo-1.png");
    await expectNoAxeViolations(view.container);
  });

  it("links an action's file to the action and plays nothing for a document", async () => {
    setup(<App />, { path: `/media/items/${hex(103)}` });
    expect(await screen.findByRole("link", { name: "Open action ACT-7 Fix the door" })).toBeTruthy();
    expect(await screen.findByText(/Use Download to open it/)).toBeTruthy();
    expect(screen.getByText("Open")).toBeTruthy();
  });

  it("says a removed or out-of-scope file is not found", async () => {
    setup(<App />, { path: `/media/items/${hex(999)}` });
    expect(await screen.findByText("File not found")).toBeTruthy();
  });
});

describe("Media reports (FR-009-12)", () => {
  it("lists reports with status in words and downloads a ready one", async () => {
    const { user, view } = setup(<App />, {
      path: "/media/reports",
      reports: [report(1), report(2, { status: "expired" }), report(3, { status: "failed", error: "A photo could not be read", pages: null, size: null })],
    });
    const table = await screen.findByRole("table", { name: "Media reports" });
    await within(table).findByRole("row", { name: /Ready/ });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]!.textContent).toContain("Ready");
    expect(rows[1]!.textContent).toContain("Expired");
    expect(rows[2]!.textContent).toContain("FailedA photo could not be read");
    expect(within(rows[1]!).queryByRole("button")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Download Report 1" }));
    await waitFor(() => expect(openFile).toHaveBeenCalledWith(`https://files.test/${hex(301)}.pdf`));
    await expectNoAxeViolations(view.container);
  });

  it("reads the list again while a report is being made", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { fake } = setup(<App />, { path: "/media/reports", reports: [report(1, { status: "queued", pages: null, size: null, finishedAt: null })] });
    expect(await screen.findByText("Being made")).toBeTruthy();
    const reads = () => fake.calls.filter((c) => c.path === "/api/media/reports").length;
    const first = reads();
    fake.reports[0] = report(1);
    await vi.advanceTimersByTimeAsync(5000);
    await waitFor(() => expect(reads()).toBeGreaterThan(first));
    expect(await screen.findByText("Ready")).toBeTruthy();
  });

  it("points to the gallery when there are none", async () => {
    setup(<App />, { path: "/media/reports" });
    expect(await screen.findByText(/No media reports yet/)).toBeTruthy();
  });
});
