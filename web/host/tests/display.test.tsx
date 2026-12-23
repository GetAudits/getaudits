// 014 T14 (FR-014-11): theme and density are chosen in the header, survive a reload, and
// belong to the user who chose them, on the same device.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";
import { HostApp } from "../src/App";
import { makeAuth, makeFetch, makeLoader, makeMe } from "./fixtures";

const ADA = "1".repeat(32);
const BEN = "2".repeat(32);

function renderAs(userId: string) {
  const me = makeMe();
  render(
    <MemoryRouter initialEntries={["/configuration/companies"]}>
      <HostApp auth={makeAuth()} apiBase="" fetchImpl={makeFetch({ me: makeMe({ user: { ...me.user, id: userId } }) }) as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
  return userEvent.setup();
}

const wrapper = () => document.querySelector<HTMLElement>(".ga-theme")!;

beforeEach(() => localStorage.clear());

describe("display preferences", () => {
  it("applies a theme and density at once and keeps them after a reload", async () => {
    const user = renderAs(ADA);
    await screen.findByRole("heading", { name: "configuration remote" });
    expect(wrapper().dataset.theme).toBe("light");
    await user.click(screen.getByRole("button", { name: /^Account, / }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Theme" }), "Dark");
    await user.selectOptions(screen.getByRole("combobox", { name: "Density" }), "Compact");
    expect(wrapper().dataset.theme).toBe("dark");
    expect(wrapper().dataset.density).toBe("compact");
    expect(JSON.parse(localStorage.getItem(`ga:prefs:${ADA}`)!)).toEqual({ theme: "dark", density: "compact" });

    cleanup();
    renderAs(ADA);
    await screen.findByRole("heading", { name: "configuration remote" });
    await waitFor(() => expect(wrapper().dataset.theme).toBe("dark"));
    expect(wrapper().dataset.density).toBe("compact");
  });

  it("keeps each user's choice apart on one device", async () => {
    localStorage.setItem(`ga:prefs:${ADA}`, JSON.stringify({ theme: "dark", density: "compact" }));
    renderAs(BEN);
    await screen.findByRole("heading", { name: "configuration remote" });
    expect(wrapper().dataset.theme).toBe("light");
    expect(wrapper().dataset.density).toBeUndefined();
  });

  it("follows the device when Match device is chosen", async () => {
    localStorage.setItem(`ga:prefs:${ADA}`, JSON.stringify({ theme: "system" }));
    const original = window.matchMedia;
    window.matchMedia = ((query: string) => ({ matches: query.includes("dark"), media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;
    try {
      renderAs(ADA);
      await screen.findByRole("heading", { name: "configuration remote" });
      await waitFor(() => expect(wrapper().dataset.theme).toBe("dark"));
    } finally {
      window.matchMedia = original;
    }
  });
});
