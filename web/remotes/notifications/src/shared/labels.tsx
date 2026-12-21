import { Checkbox } from "@getaudits/ui-kit";

export const FEATURE_LABEL: Record<string, string> = { actions: "Actions", audits: "Audits", schedules: "Schedules", reports: "Reports", webhooks: "Webhooks", copilot: "AI" };

export type Channel = "in_app" | "email";
export const CHANNEL_LABEL: Record<string, string> = { in_app: "In-app", email: "Email" };
export const channelText = (cs: string[]) => cs.map((c) => CHANNEL_LABEL[c] ?? c).join(", ") || "None";

export function ChannelChoice({ value, onChange, error }: { value: Channel[]; onChange: (v: Channel[]) => void; error?: string }) {
  const set = (c: Channel, on: boolean) => onChange(on ? [...value.filter((x) => x !== c), c] : value.filter((x) => x !== c));
  return (
    <fieldset className="ga-picklist">
      <legend>Channels</legend>
      <Checkbox label="In-app" checked={value.includes("in_app")} onChange={(e) => set("in_app", e.target.checked)} />
      <Checkbox label="Email" checked={value.includes("email")} onChange={(e) => set("email", e.target.checked)} />
      {error ? (
        <p className="ga-field__error" role="alert">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}
