import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import JoinEntry from "../src/join/JoinEntry";
import type { JoinPageProps } from "../src/join/JoinPage";
import { publicFetch } from "../src/join/publicApi";
import { expectNoAxeViolations } from "./a11y";

// 033 T4: the page behind the link in an invitation (FR-033-03, 16; AC-033-02, 04, 08, 15).
// Made-up values only.

const LINK = `${"a".repeat(32)}.made-up-secret`;
const RULES = [
  { code: "length", text: "At least 8 characters" },
  { code: "lower", text: "A small letter" },
  { code: "upper", text: "A capital letter" },
  { code: "number", text: "A number" },
  { code: "symbol", text: "A symbol, such as ! or #" },
];
const PERSON = {
  state: "waiting", kind: "person", companyName: "Harbour & Vale", invitedByName: "Amelia Hart",
  email: "ines@example.test", firstName: "Ines", lastName: "", role: "Auditor", licenceType: "LITE",
  locationNames: ["Alfama", "Kingsway"], trialDays: null, message: "Welcome Ines!", endsAt: "2027-01-02T10:00:00Z", passwordRules: RULES,
};
const GOOD = "Kitchen#2027";

type Answer = { status?: number; body: unknown };
const refusal = (status: number, code: string, message: string): Answer => ({ status, body: { error: { code, message } } });

let calls: { path: string; body: Record<string, unknown>; init: RequestInit }[];
let answers: { look: Answer; accept: Answer };

beforeEach(() => {
  calls = [];
  answers = { look: { body: PERSON }, accept: { body: { kind: "person", email: "ines@example.test", companyCode: "HV" } } };
  window.location.hash = `#${LINK}`;
  vi.stubGlobal("fetch", vi.fn(async (input: string, init: RequestInit) => {
    const path = String(input).split("/").at(-1)! as "look" | "accept";
    calls.push({ path, body: JSON.parse(String(init.body)), init });
    return new Response(JSON.stringify(answers[path].body), { status: answers[path].status ?? 200, headers: { "Content-Type": "application/json" } });
  }));
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function open(props: JoinPageProps = {}) {
  const user = userEvent.setup();
  return { user, ...render(<JoinEntry {...props} />) };
}

describe("an invitation from a company", () => {
  it("shows who asked, for what and where, and joins with the password they chose", async () => {
    const onJoined = vi.fn();
    const { user, container } = open({ onJoined });
    expect(await screen.findByRole("heading", { name: "Amelia Hart invited you to Harbour & Vale" })).toBeTruthy();
    const pass = within(screen.getByRole("article", { name: "Invitation" }));
    expect(pass.getByText("Auditor")).toBeTruthy();
    expect(pass.getByText("Alfama and Kingsway")).toBeTruthy();
    expect(screen.getByText("Welcome Ines!")).toBeTruthy();
    await expectNoAxeViolations(container);

    await user.type(screen.getByLabelText(/^Last name/), "Sousa");
    await user.type(screen.getByLabelText(/^Password/), GOOD);
    await user.click(screen.getByLabelText(/^I accept the terms/));
    await user.click(screen.getByRole("button", { name: "Join Harbour & Vale" }));

    await waitFor(() => expect(onJoined).toHaveBeenCalledWith({ email: "ines@example.test", password: GOOD, kind: "person" }));
    expect(calls.at(-1)!.body).toEqual({ link: LINK, firstName: "Ines", lastName: "Sousa", password: GOOD, acceptTerms: true });
    expect(screen.getByText("Active")).toBeTruthy();
  });

  it("ticks off each password rule while typing, and can show what was typed", async () => {
    const { user } = open();
    const box = await screen.findByLabelText(/^Password/);
    const rules = within(screen.getByRole("list", { name: "Rules for the password" }));
    await user.type(box, "kitchen1");
    expect(rules.getAllByText(", done")).toHaveLength(3);
    await user.type(box, "A!");
    expect(rules.queryByText(", still needed")).toBeNull();
    expect(box.getAttribute("type")).toBe("password");
    await user.click(screen.getByRole("button", { name: "Show password" }));
    expect(box.getAttribute("type")).toBe("text");
  });

  it("sends nothing until every field is right", async () => {
    const { user } = open();
    await user.type(await screen.findByLabelText(/^Password/), "short");
    await user.click(screen.getByRole("button", { name: "Join Harbour & Vale" }));
    expect(screen.getByText("Enter your last name.")).toBeTruthy();
    expect(screen.getByText("Choose a password that meets every rule.")).toBeTruthy();
    expect(screen.getByText("Accept the terms to join.")).toBeTruthy();
    expect(calls.map((c) => c.path)).toEqual(["look"]);
  });

  it("keeps the form when there is no free licence, so they can try again", async () => {
    answers.accept = refusal(409, "no_seats", "No free licence");
    const { user } = open();
    await user.type(await screen.findByLabelText(/^Last name/), "Sousa");
    await user.type(screen.getByLabelText(/^Password/), GOOD);
    await user.click(screen.getByLabelText(/^I accept the terms/));
    await user.click(screen.getByRole("button", { name: "Join Harbour & Vale" }));
    expect(await screen.findByText("There is no free licence yet")).toBeTruthy();
    expect(screen.getByLabelText<HTMLInputElement>(/^Password/).value).toBe(GOOD);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Join Harbour & Vale" }).disabled).toBe(false);
  });
});

describe("an invitation from GetAudits", () => {
  it("sets up a company for its Owner", async () => {
    answers.look = { body: { ...PERSON, kind: "company", companyName: "Saffron Table", role: null, trialDays: 30, invitedByName: "Noor Haddad" } };
    open();
    expect(await screen.findByRole("heading", { name: "Set up Saffron Table on GetAudits" })).toBeTruthy();
    expect(screen.getByText(/30 day trial/)).toBeTruthy();
    expect(screen.getByText("Owner")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Set up Saffron Table" })).toBeTruthy();
  });

  it("welcomes a colleague in words, not codes", async () => {
    answers.look = { body: { ...PERSON, kind: "staff", companyName: "GetAudits", role: "support_lead", locationNames: [] } };
    open();
    expect(await screen.findByText("Support lead")).toBeTruthy();
    expect(screen.getByText("Staff pages")).toBeTruthy();
  });
});

describe("a link that cannot be used", () => {
  it.each([
    ["expired", "This invitation has expired"],
    ["withdrawn", "This invitation was withdrawn"],
    ["accepted", "You have already joined"],
  ])("says that it is %s and offers the way on", async (state, title) => {
    answers.look = { body: { state, kind: "person", companyName: "Harbour & Vale", invitedByName: "Amelia Hart" } };
    const { container } = open();
    expect(await screen.findByRole("heading", { name: title })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Go to sign in" }).getAttribute("href")).toBe("/login");
    expect(screen.queryByLabelText(/^Password/)).toBeNull();
    await expectNoAxeViolations(container);
  });

  it("says when the link is not recognised, also without one", async () => {
    window.location.hash = "";
    answers.look = refusal(404, "not_recognised", "We do not recognise this link");
    open();
    expect(await screen.findByRole("heading", { name: "We do not recognise this link" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("asks someone signed in as another person to sign out first", async () => {
    const onSignOut = vi.fn();
    const { user } = open({ signedInAs: "tomas@example.test", onSignOut });
    expect(await screen.findByRole("heading", { name: "You are signed in as someone else" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Sign out and carry on" }));
    expect(onSignOut).toHaveBeenCalled();
  });
});

describe("what the page sends", () => {
  it("calls only its two routes, on this site, without cookies", async () => {
    open();
    await screen.findByLabelText(/^Password/);
    expect(calls[0]!.init.credentials).toBe("omit");
    const send = vi.fn();
    const guarded = publicFetch("https://app.example.test", send);
    await expect(guarded("https://app.example.test/api/joining/invitations")).rejects.toThrow("only calls");
    await expect(guarded("https://other.example.test/api/joining/join/look")).rejects.toThrow("only calls");
    expect(send).not.toHaveBeenCalled();
  });
});
