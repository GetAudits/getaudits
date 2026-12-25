import { useState, type ComponentType, type ReactNode } from "react";
import "./add.css";

/** The new item an exposed add dialog hands back (024 plan A1). */
export type AddedItem = {
  id: string;
  name: string;
  /** What a list shows or needs beside the name, for example a location's code and company. */
  detail?: Record<string, string>;
};

/** What every exposed add dialog takes, plus its own starting values. */
export type AddDialogProps = { onClose: () => void; onAdded: (item: AddedItem) => void };

/** The part of the host this needs; passed in, so this package stays free of the contract. */
export type ModuleLoader = { loadModule: (remote: string, exposed: string) => Promise<{ default: unknown }> };

type Form = ComponentType<AddDialogProps & Record<string, unknown>>;

/**
 * What a module exposes: the dialog, or a loader for it. The loader keeps the dialog out of that
 * module's own first load, and a failure to load it is caught here like any other.
 */
async function loadForm(source: () => Promise<{ default: unknown }>, name: string): Promise<Form> {
  let found = (await source()).default;
  const load = (found as { load?: unknown } | null | undefined)?.load;
  if (typeof load === "function") found = ((await load()) as { default: unknown }).default;
  if (typeof found !== "function") throw new Error(`${name} is not a dialog`);
  return found as Form;
}

export type AddInPlaceOptions = {
  /** Whether the person may create this kind of item; without it there is no button. */
  allowed: boolean;
  /** The module that owns the item, and the dialog it exposes. */
  remote: string;
  exposed: string;
  /** Loads the dialog itself, inside the module that owns it. */
  load?: () => Promise<{ default: unknown }>;
  /** The button's words, for example "Add location". */
  label: string;
  /** Starting values for the dialog, for example the company chosen on the page. */
  props?: Record<string, unknown>;
  onAdded: (item: AddedItem) => void;
};

/**
 * Keeps a dialog's submits from reaching a form around it: React passes events up through a
 * portal, so without this saving the dialog would also submit the page (024 research R4).
 */
export function AddLayer({ children }: { children: ReactNode }) {
  return <div onSubmit={(e) => e.stopPropagation()}>{children}</div>;
}

/** The add button on its own, for a dialog in the same module. */
export function AddButton({ label, busy = false, onClick }: { label: string; busy?: boolean; onClick: () => void }) {
  return (
    // Not disabled while busy: focus has to stay here, so the dialog can give it back.
    <button type="button" className="ga-button ga-button--secondary ga-button--sm ga-button--add" aria-busy={busy || undefined} onClick={onClick}>
      {label}
    </button>
  );
}

/**
 * Adds a missing choice without leaving the page (024 FR-024-01 to 04). `button` goes beside the
 * pick, `dialog` anywhere on the page. The dialog belongs to another module and is loaded through
 * the host when the button is pressed; if that fails the page says so and carries on.
 */
export function useAddInPlace(host: ModuleLoader, options: AddInPlaceOptions): { button: ReactNode; dialog: ReactNode } {
  const { allowed, remote, exposed, load, label, props, onAdded } = options;
  const [Form, setForm] = useState<Form | null>(null);
  const [state, setState] = useState<"closed" | "loading" | "open" | "failed">("closed");
  if (!allowed) return { button: null, dialog: null };

  const open = () => {
    if (state === "loading") return;
    if (Form) return setState("open");
    setState("loading");
    loadForm(load ?? (() => host.loadModule(remote, exposed)), `${remote}/${exposed}`).then(
      (form) => {
        setForm(() => form);
        setState("open");
      },
      () => setState("failed"),
    );
  };

  return {
    button: (
      <div className="ga-add-in-place">
        <AddButton label={label} busy={state === "loading"} onClick={open} />
        {state === "failed" ? (
          <p className="ga-field__error" role="alert">
            {`"${label}" could not be opened. Try again.`}
          </p>
        ) : null}
      </div>
    ),
    dialog:
      state === "open" && Form ? (
        <AddLayer>
          <Form
            {...props}
            onClose={() => setState("closed")}
            onAdded={(item: AddedItem) => {
              setState("closed");
              onAdded(item);
            }}
          />
        </AddLayer>
      ) : null,
  };
}
