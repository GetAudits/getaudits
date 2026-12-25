import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { expectNoAxeViolations } from "./a11y";
import { renderBuilder } from "./renderBuilder";

// 009 T20 (FR-009-26, plan A13): the checklist's person seen setting in the builder.

describe("Person seen setting", () => {
  it("starts at Do not ask for content saved before it, and saves each choice", async () => {
    const { user, view, lastContent } = renderBuilder();
    await user.click(await screen.findByRole("tab", { name: "Settings" }));
    const setting = await screen.findByRole("combobox", { name: /Person seen/ });
    expect((setting as HTMLSelectElement).value).toBe("off");
    await user.selectOptions(setting, "required");
    await waitFor(() => expect((lastContent() as unknown as { personSeen?: string })?.personSeen).toBe("required"));
    await user.selectOptions(setting, "optional");
    await waitFor(() => expect((lastContent() as unknown as { personSeen?: string })?.personSeen).toBe("optional"));
    await expectNoAxeViolations(view.container);
  });
});
