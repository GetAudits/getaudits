import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { CrashScreen } from "../src/shell/CrashScreen";

it("shows a way back instead of an empty page when the frame fails", () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  const Broken = (): never => {
    throw new Error("broken");
  };
  render(
    <CrashScreen>
      <Broken />
    </CrashScreen>,
  );
  expect(screen.getByRole("alert").textContent).toContain("Something went wrong");
  expect(screen.getByRole("button", { name: "Reload" })).toBeTruthy();
});
