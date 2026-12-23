// 016 T3 (FR-016-06, 07): the card with a header, and charts that say when
// they have nothing to draw.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BarChart, Card, LineChart } from "../src";
import { expectNoAxeViolations } from "./a11y";

describe("Card (FR-016-06)", () => {
  it("puts the title and its link in a header row", async () => {
    const { container } = render(
      <Card title="Trend" action={<a href="/analytics/trends">Open trends</a>}>
        <p>Body</p>
      </Card>,
    );
    const card = screen.getByRole("region", { name: "Trend" });
    const head = card.querySelector(".ga-card__head") as HTMLElement;
    expect(within(head).getByRole("heading", { name: "Trend" })).toBeTruthy();
    expect(within(head).getByRole("link", { name: "Open trends" })).toBeTruthy();
    expect(within(card).getByText("Body")).toBeTruthy();
    await expectNoAxeViolations(container);
  });

  it("renders no header without a title", () => {
    const { container } = render(<Card>Plain</Card>);
    expect(container.querySelector(".ga-card__head")).toBeNull();
    expect(container.querySelector(".ga-card")?.textContent).toBe("Plain");
  });
});

describe("chart empty line (FR-016-07)", () => {
  it("LineChart shows its title and the empty line when no point has a value", () => {
    const { container } = render(
      <LineChart title="Completed audits" labels={["Mon", "Tue"]} series={[{ name: "Audits", points: [null, null] }]} emptyText="No completed audits in this period." />,
    );
    expect(screen.getByText("Completed audits")).toBeTruthy();
    expect(screen.getByText("No completed audits in this period.")).toBeTruthy();
    expect(container.querySelector("svg.ga-line-chart__svg")).toBeNull();
  });

  it("LineChart still draws when any point has a value", () => {
    const { container } = render(
      <LineChart title="Completed audits" labels={["Mon", "Tue"]} series={[{ name: "Audits", points: [null, 3] }]} emptyText="Nothing" />,
    );
    expect(container.querySelector("svg.ga-line-chart__svg")).toBeTruthy();
    expect(screen.queryByText("Nothing")).toBeNull();
  });

  it("BarChart uses the given empty line", () => {
    render(<BarChart title="By site" labelHeader="Site" valueLabel="Average" data={[]} emptyText="No scored audits yet." />);
    expect(screen.getByText("No scored audits yet.")).toBeTruthy();
  });
});
