import { useId, useState, type ReactNode } from "react";
import "./plans.css";

export type PlanCycle = "monthly" | "yearly";
export type PlanCard = {
  code: string;
  name: string;
  /** Lite and Guest licences the plan includes; null is no limit. */
  liteSeats: number | null;
  guestSeats: number | null;
  /** One Full licence for the cycle, in paise, before tax. */
  prices: { cycle: PlanCycle; amountPaise: number }[];
};

export type PlanCardsProps = {
  plans: PlanCard[];
  /** What each card ends with, for example a "Choose Starter" button. */
  action?: (plan: PlanCard, cycle: PlanCycle) => ReactNode;
  /** A card before the plans, for example the free trial. */
  lead?: { name: string; price: string; note: string; points: string[] };
};

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2, trailingZeroDisplay: "stripIfInteger" } as Intl.NumberFormatOptions);
const money = (paise: number) => rupees.format(paise / 100);

function included(plan: PlanCard): string {
  const { liteSeats: lite, guestSeats: guest } = plan;
  if (lite === null && guest === null) return "As many Lite and Guest licences as you need";
  const count = (n: number | null, name: string) => (n === null ? `unlimited ${name}` : `${n} ${name}`);
  return `${count(lite, "Lite")} and ${count(guest, "Guest")} licences included`;
}

/** The paid plans side by side, with one Monthly or Yearly switch for all of them (022). */
export function PlanCards({ plans, action, lead }: PlanCardsProps) {
  const [cycle, setCycle] = useState<PlanCycle>("monthly");
  const id = useId();
  const cycles = (["monthly", "yearly"] as const).filter((c) => plans.some((p) => p.prices.some((x) => x.cycle === c)));
  return (
    <div className="ga-plans">
      {cycles.length > 1 ? (
        <div className="ga-switch" role="group" aria-label="Billing cycle">
          {cycles.map((c) => (
            <button key={c} type="button" aria-pressed={c === cycle} onClick={() => setCycle(c)}>
              {c === "monthly" ? "Monthly" : "Yearly"}
            </button>
          ))}
        </div>
      ) : null}
      <ul className="ga-plans__list">
        {lead ? (
          <li>
            <h3>{lead.name}</h3>
            <p className="ga-plans__price">{lead.price}</p>
            <p className="ga-plans__note">{lead.note}</p>
            <ul className="ga-plans__points">
              {lead.points.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </li>
        ) : null}
        {plans.map((plan) => {
          const price = plan.prices.find((p) => p.cycle === cycle) ?? plan.prices[0];
          if (!price) return null;
          const yearly = price.cycle === "yearly";
          return (
            <li key={plan.code} aria-labelledby={`${id}-${plan.code}`}>
              <h3 id={`${id}-${plan.code}`}>{plan.name}</h3>
              <p className="ga-plans__price">{money(yearly ? price.amountPaise / 12 : price.amountPaise)}</p>
              <p className="ga-plans__note">
                a month for each Full licence, plus GST
                {yearly ? <span>{`${money(price.amountPaise)} billed once a year`}</span> : null}
              </p>
              <ul className="ga-plans__points">
                <li>Every feature</li>
                <li>{included(plan)}</li>
              </ul>
              {action?.(plan, price.cycle)}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
