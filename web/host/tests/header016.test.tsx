// 016 T2 (FR-016-01 to 03; AC-016-01, AC-016-02): the composed header. Go to drawn as a search
// field with its key hint, the company switcher without a visible label, and one account menu
// holding the name, Theme, Density, My account and Sign out.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";
import { HostApp } from "../src/App";
import { accountInitials } from "../src/shell/HostShell";
import { makeAuth, makeFetch, makeLoader, makeMe } from "./fixtures";

function renderHost() {
  const auth = makeAuth();
  render(
    <MemoryRouter initialEntries={["/configuration/companies"]}>
      <HostApp auth={auth} apiBase="" fetchImpl={makeFetch({ me: makeMe() }) as unknown as typeof fetch} loader={makeLoader()} />
    </MemoryRouter>,
  );
  return { auth, user: userEvent.setup() };
}

beforeEach(() => localStorage.clear());

describe("the composed header", () => {
  it("draws Go to as a search field with the Ctrl K hint, and opens the palette", async () => {
    const { user } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    const banner = screen.getByRole("banner");
    const goTo = within(banner).getByRole("button", { name: "Search or go to" });
    expect(goTo.className).toContain("ga-goto");
    expect(goTo.getAttribute("aria-keyshortcuts")).toContain("Control+K");
    expect(goTo.querySelector(".ga-kbd")?.textContent).toBe("Ctrl K");
    await user.click(goTo);
    expect(await screen.findByRole("dialog", { name: "Go to" })).toBeTruthy();
  });

  it("names the company switcher Company without showing the word", async () => {
    renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    const banner = screen.getByRole("banner");
    within(banner).getByRole("combobox", { name: "Company" });
    expect(within(banner).getByText("Company").className).toContain("ga-visually-hidden");
  });

  it("puts the name, Theme, Density, My account and Sign out in one account menu", async () => {
    const { auth, user } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    const banner = screen.getByRole("banner");
    expect(within(banner).queryByRole("button", { name: "Display" })).toBeNull();
    const account = within(banner).getByRole("button", { name: "Account, Test Admin, TA" });
    expect(account.querySelector(".ga-avatar")?.textContent).toBe("TA");
    await user.click(account);
    expect(within(banner).getByText("Test Admin", { selector: ".ga-account__name" })).toBeTruthy();
    await user.selectOptions(within(banner).getByRole("combobox", { name: "Theme" }), "Dark");
    expect(document.querySelector<HTMLElement>(".ga-theme")!.dataset.theme).toBe("dark");
    expect(within(banner).getByRole("link", { name: "My account" }).getAttribute("href")).toBe("/account");
    await user.click(within(banner).getByRole("button", { name: "Sign out" }));
    expect(auth.signOut).toHaveBeenCalledTimes(1);
  });

  it("closes the account menu when My account is followed", async () => {
    const { user } = renderHost();
    await screen.findByRole("heading", { name: "configuration remote" });
    const account = screen.getByRole("button", { name: "Account, Test Admin, TA" });
    await user.click(account);
    await user.click(screen.getByRole("link", { name: "My account" }));
    await waitFor(() => expect(account.getAttribute("aria-expanded")).toBe("false"));
  });
});

describe("accountInitials", () => {
  it("takes the first letters of the first and last words", () => {
    expect(accountInitials("Test Admin")).toBe("TA");
    expect(accountInitials("  ada  mary  lovelace ")).toBe("AL");
    expect(accountInitials("Ada")).toBe("A");
    expect(accountInitials("   ")).toBe("");
  });
});
