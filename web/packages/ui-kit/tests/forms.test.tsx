import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  Button,
  Checkbox,
  FormErrors,
  FormRow,
  SelectField,
  TagField,
  TextArea,
  TextField,
} from "../src";
import { expectNoAxeViolations } from "./a11y";

function describedText(el: HTMLElement): string {
  const ids = (el.getAttribute("aria-describedby") ?? "").split(" ").filter(Boolean);
  return ids.map((id) => document.getElementById(id)?.textContent ?? "").join(" | ");
}

describe("TextField and TextArea", () => {
  it("label, hint and error are tied to the control", () => {
    render(<TextField label="Name" hint="As shown on reports" error="Name is required" required />);
    const input = screen.getByLabelText(/Name/);
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input.hasAttribute("required")).toBe(true);
    expect(describedText(input)).toBe("As shown on reports | Name is required");
  });

  it("is valid and undescribed without hint or error, and accepts typing", async () => {
    const user = userEvent.setup();
    render(<TextField label="Code" />);
    const input = screen.getByLabelText("Code");
    expect(input.getAttribute("aria-invalid")).toBeNull();
    expect(input.getAttribute("aria-describedby")).toBeNull();
    await user.type(input, "C-001");
    expect((input as HTMLInputElement).value).toBe("C-001");
  });

  it("text area links its error", () => {
    render(<TextArea label="Notes" error="Too long" />);
    expect(describedText(screen.getByLabelText("Notes"))).toBe("Too long");
  });
});

describe("SelectField", () => {
  it("selects with the keyboard and links its error", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <SelectField
        label="Time zone"
        placeholder="Choose a time zone"
        error="Pick a time zone"
        options={[
          { value: "Europe/London", label: "London" },
          { value: "Asia/Kolkata", label: "Kolkata" },
        ]}
        onChange={(e) => onChange(e.target.value)}
      />,
    );
    const select = screen.getByLabelText("Time zone");
    expect(describedText(select)).toBe("Pick a time zone");
    await user.selectOptions(select, "Asia/Kolkata");
    expect(onChange).toHaveBeenCalledWith("Asia/Kolkata");
    expect(screen.getByRole("option", { name: "Choose a time zone" })).toBeTruthy();
  });
});

describe("Checkbox", () => {
  it("toggles with Space and keeps its label", async () => {
    const user = userEvent.setup();
    render(<Checkbox label="Show archived" hint="Includes archived rows" />);
    const box = screen.getByRole("checkbox", { name: "Show archived" });
    box.focus();
    await user.keyboard(" ");
    expect((box as HTMLInputElement).checked).toBe(true);
    expect(describedText(box)).toBe("Includes archived rows");
  });
});

function Tags({ initial = [] as string[] }) {
  const [tags, setTags] = useState(initial);
  return <TagField label="Tags" value={tags} onChange={setTags} error={tags.length > 3 ? "Too many" : undefined} />;
}

describe("TagField", () => {
  it("adds with Enter and comma, skips duplicates, removes with Backspace", async () => {
    const user = userEvent.setup();
    render(<Tags />);
    const input = screen.getByLabelText("Tags");
    await user.type(input, "north{Enter}South,");
    await user.type(input, "NORTH{Enter}");
    const list = () => screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(list()).toEqual(["north×", "South×"]);
    await user.type(input, "{Backspace}");
    expect(list()).toEqual(["north×"]);
  });

  it("removes a tag with its button and links the error", async () => {
    const user = userEvent.setup();
    render(<Tags initial={["a", "b", "c", "d"]} />);
    expect(describedText(screen.getByLabelText("Tags"))).toBe("Too many");
    await user.click(screen.getByRole("button", { name: "Remove b" }));
    expect(screen.queryByRole("button", { name: "Remove b" })).toBeNull();
    expect(screen.getByLabelText("Tags").getAttribute("aria-invalid")).toBeNull();
  });

  it("with options, adds only listed tags in their listed spelling and explains a miss", async () => {
    function Picker() {
      const [tags, setTags] = useState<string[]>([]);
      return <TagField label="Tags" value={tags} onChange={setTags} options={["Region: North", "night"]} />;
    }
    const user = userEvent.setup();
    const { container } = render(<Picker />);
    const input = screen.getByLabelText("Tags");
    expect(input.getAttribute("list")).toBeTruthy();
    expect(container.querySelectorAll("datalist option")).toHaveLength(2);
    await user.type(input, "region: north{Enter}");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Region: North×"]);
    expect(container.querySelectorAll("datalist option")).toHaveLength(1);
    await user.type(input, "south{Enter}");
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(describedText(input)).toBe('"south" is not in the list');
    expect((input as HTMLInputElement).value).toBe("south");
    expect(input.getAttribute("aria-invalid")).toBe("true");
    await expectNoAxeViolations(container);
  });
});

describe("Button", () => {
  it("defaults to type button and runs with Enter", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Save</Button>);
    const button = screen.getByRole("button", { name: "Save" });
    expect(button.getAttribute("type")).toBe("button");
    button.focus();
    await user.keyboard("{Enter}");
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("keeps the keyboard's place while loading, and does not submit its form again", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn((e: { preventDefault: () => void }) => e.preventDefault());
    const form = (loading: boolean) => (
      <form aria-label="Name" onSubmit={onSubmit}>
        <input aria-label="Name" />
        <Button type="submit" loading={loading}>
          Save
        </Button>
      </form>
    );
    const { rerender } = render(form(false));
    const save = screen.getByRole("button", { name: "Save" });
    await user.click(save);
    expect(onSubmit).toHaveBeenCalledTimes(1);
    rerender(form(true));
    expect(document.activeElement).toBe(save);
    await user.click(save);
    await user.type(screen.getByRole("textbox"), "x{Enter}");
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("blocks clicks while loading", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        Save
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Save" });
    expect(button.getAttribute("aria-busy")).toBe("true");
    await user.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe("FormErrors", () => {
  it("lists errors and moves focus to the field", async () => {
    const user = userEvent.setup();
    render(
      <>
        <FormErrors errors={[{ message: "Name is required", field: "f-name" }, { message: "Server said no" }]} />
        <TextField id="f-name" label="Name" />
      </>,
    );
    expect(screen.getByRole("alert").textContent).toContain("Server said no");
    await user.click(screen.getByRole("link", { name: "Name is required" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Name"));
  });

  it("renders nothing with no errors", () => {
    const { container } = render(<FormErrors errors={[]} />);
    expect(container.innerHTML).toBe("");
  });
});

describe("form set accessibility", () => {
  it("has no axe violations", async () => {
    const { container } = render(
      <form>
        <FormErrors errors={[{ message: "Name is required", field: "a-name" }]} />
        <FormRow>
          <TextField id="a-name" label="Name" required error="Name is required" />
          <SelectField label="Status" options={[{ value: "1", label: "Active" }]} />
        </FormRow>
        <TextArea label="Notes" hint="Optional" />
        <Checkbox label="Archived" />
        <TagField label="Tags" value={["north"]} onChange={() => {}} />
        <Button variant="primary" type="submit">
          Save
        </Button>
      </form>,
    );
    await expectNoAxeViolations(container);
  });
});
