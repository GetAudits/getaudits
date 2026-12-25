import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readPrefs, writePrefs } from "../src/session/prefs";
import { stepsFor } from "../src/tour/steps";
import { screenOf, TOUR_EVENT, TourGate } from "../src/tour/TourGate";

const USER = "u1";

function Screen({ pathname = "/schedules", loading = false }: { pathname?: string; loading?: boolean }) {
  return (
    <>
      <main id="ga-main" tabIndex={-1}>
        <div className="ga-page-header">
          <h1>Schedules</h1>
          <p className="ga-page-header__description">What runs, where and when.</p>
        </div>
        {loading ? <p className="ga-skeleton">Loading</p> : null}
        <div className="ga-filter-bar">Search</div>
        <section>
          <h2>Coming up</h2>
          <p className="ga-hint">The next seven days.</p>
        </section>
      </main>
      <TourGate userId={USER} pathname={pathname} />
    </>
  );
}

beforeEach(() => {
  localStorage.clear();
  Object.defineProperty(navigator, "webdriver", { value: false, configurable: true });
  // jsdom lays nothing out: every element is there and has a size.
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ left: 10, top: 10, width: 200, height: 40, right: 210, bottom: 50 } as DOMRect);
});
afterEach(() => vi.restoreAllMocks());

const card = () => screen.findByRole("dialog", {}, { timeout: 4000 });

describe("the tour of a screen (030)", () => {
  it("starts the first time, goes part by part, and does not come back", async () => {
    const user = userEvent.setup();
    const { container, unmount } = render(<Screen />);
    const tour = await card();
    expect(tour.textContent).toContain("What runs, where and when.");
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("dialog", { name: "Find what you need" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("dialog", { name: "Coming up" }).textContent).toContain("The next seven days.");
    await user.click(screen.getByRole("button", { name: "Back" }));
    await user.click(screen.getByRole("button", { name: "Next" }));
    await user.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(readPrefs(USER).toursSeen).toEqual(["/schedules"]);
    unmount();
    render(<Screen />);
    await new Promise((r) => setTimeout(r, 900));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it.each(["Skip", "Close the tour", "Escape"])("ends with %s, for this screen only", async (way) => {
    const user = userEvent.setup();
    render(<Screen />);
    await card();
    if (way === "Escape") await user.keyboard("{Escape}");
    else await user.click(screen.getByRole("button", { name: way }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(readPrefs(USER)).toMatchObject({ toursSeen: ["/schedules"] });
    expect(readPrefs(USER).toursOff).toBeUndefined();
  });

  it("can be turned off for every screen, and still shown when asked for", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<Screen />);
    await card();
    await user.click(screen.getByRole("button", { name: "Do not show tours on other screens" }));
    rerender(<Screen pathname="/audits" />);
    await new Promise((r) => setTimeout(r, 900));
    expect(screen.queryByRole("dialog")).toBeNull();
    window.dispatchEvent(new Event(TOUR_EVENT));
    expect(await card()).toBeTruthy();
  });

  it("waits for the screen to load", async () => {
    const { rerender } = render(<Screen loading />);
    await new Promise((r) => setTimeout(r, 900));
    expect(screen.queryByRole("dialog")).toBeNull();
    rerender(<Screen />);
    expect(await card()).toBeTruthy();
  });

  it("does not greet a browser driven by a script", async () => {
    Object.defineProperty(navigator, "webdriver", { value: true, configurable: true });
    render(<Screen />);
    await new Promise((r) => setTimeout(r, 900));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("treats two records of one screen as the same screen", () => {
    expect(screenOf(`/audits/${"a1".repeat(16)}/report/`)).toBe("/audits/:id/report");
    expect(screenOf("/")).toBe("/");
  });

  it("keeps what is stored when another preference changes", () => {
    writePrefs(USER, { toursSeen: ["/audits"], toursOff: true });
    writePrefs(USER, { menuCollapsed: true });
    expect(readPrefs(USER)).toEqual({ toursSeen: ["/audits"], toursOff: true, menuCollapsed: true });
  });

  it("has no stop for a part the screen does not have", async () => {
    render(<main id="ga-main"><h1>Empty</h1></main>);
    await waitFor(() => expect(stepsFor("/x", false).map((s) => s.title)).toEqual(["Empty"]));
  });

  it("goes on to the next stop when the screen takes this one away", async () => {
    render(<Screen />);
    const first = await card();
    const heading = () => within(first).getByRole("heading").textContent;
    // The first tour starts with the frame; go on until a stop on the screen itself.
    while (heading() !== "Schedules" && within(first).queryByRole("button", { name: "Next" })) await userEvent.click(within(first).getByRole("button", { name: "Next" }));
    const was = heading();
    document.querySelector(".ga-page-header")!.remove();
    window.dispatchEvent(new Event("resize"));
    await waitFor(() => expect(heading()).not.toBe(was));
  });
});
