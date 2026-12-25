import "../configuration.css";
import { useHost } from "@getaudits/host-contract";
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { usePlatformClient } from "../api/client";
import { LocationFormDialog } from "../locations/LocationFormDialog";
import { createLocation } from "../locations/locationsApi";

/** Add a location from another screen (024 FR-024-01), in the company that screen has chosen. */
export default function AddLocation({ companyId, onClose, onAdded }: AddDialogProps & { companyId?: string }) {
  const client = usePlatformClient();
  const { companies } = useHost();
  return (
    <LocationFormDialog
      client={client}
      companyId={companyId}
      onClose={onClose}
      onSubmit={async (body) => {
        const made = await createLocation(client, body);
        const companyName = companies.find((c) => c.id === made.companyId)?.name ?? "";
        onAdded({ id: made.id, name: made.name, detail: { code: made.code, companyId: made.companyId, companyName } });
      }}
    />
  );
}
