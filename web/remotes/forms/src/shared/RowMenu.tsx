import { RowMenu as KitRowMenu } from "@getaudits/ui-kit";

export type MenuItem = { label: string; onSelect: () => void; tone?: "danger" };

/** The kit's "..." menu from a list of actions, so every menu here looks and works the same. */
export function RowMenu({ label, items }: { label: string; items: MenuItem[] }) {
  return (
    <KitRowMenu
      label={label}
      items={items.map((item) => (
        <button key={item.label} type="button" className={item.tone === "danger" ? "ga-forms-menu__danger" : undefined} onClick={item.onSelect}>
          {item.label}
        </button>
      ))}
    />
  );
}
