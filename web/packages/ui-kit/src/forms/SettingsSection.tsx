import type { ReactNode } from "react";

export type SettingsSectionProps = {
  title: string;
  /** One or two sentences under the title. */
  help?: ReactNode;
  disabled?: boolean;
  children: ReactNode;
};

/** One subject of a settings page (023): its name and help at the left, its fields at the right. */
export function SettingsSection({ title, help, disabled, children }: SettingsSectionProps) {
  return (
    <fieldset className="ga-setting" disabled={disabled}>
      <legend>{title}</legend>
      {help ? <div className="ga-setting__help">{help}</div> : null}
      <div className="ga-setting__fields">{children}</div>
    </fieldset>
  );
}
