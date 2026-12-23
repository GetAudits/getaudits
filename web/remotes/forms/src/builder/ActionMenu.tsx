import { FilterButton } from "@getaudits/ui-kit";

export type MenuAction = { label: string; onSelect: () => void; tone?: "danger" };

/**
 * A small menu of actions behind one button, so the builder's bars keep one row (018 T7). Each
 * item closes the menu (`data-close`) and focus returns to the button.
 */
export function ActionMenu({ label, buttonLabel, items, align = "end" }: { label: string; buttonLabel: string; items: MenuAction[]; align?: "start" | "end" }) {
  if (items.length === 0) return null;
  return (
    <FilterButton label={label} buttonLabel={buttonLabel} align={align} done={false} content={<>{label} <span aria-hidden="true">▾</span></>}>
      <ul className="ga-more-menu__list">
        {items.map((item) => (
          <li key={item.label}>
            <button
              type="button"
              className={item.tone === "danger" ? "ga-more-menu__item ga-forms-menu__danger" : "ga-more-menu__item"}
              data-close
              onClick={item.onSelect}
            >
              {item.label}
            </button>
          </li>
        ))}
      </ul>
    </FilterButton>
  );
}
