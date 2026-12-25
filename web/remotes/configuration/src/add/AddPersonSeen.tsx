import "../configuration.css";
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { PersonSeenFormDialog } from "../people/PersonSeenFormDialog";
import { createPerson, useAuditsClient } from "../people/peopleApi";

/** Add a person seen from another screen (024), at the location that screen has chosen. */
export default function AddPersonSeen({ locationId, onClose, onAdded }: AddDialogProps & { locationId?: string }) {
  const client = useAuditsClient();
  return (
    <PersonSeenFormDialog
      startLocationIds={locationId ? [locationId] : undefined}
      onClose={onClose}
      onSave={async (body) => {
        const made = await createPerson(client, body);
        onAdded({ id: made.id, name: made.name });
      }}
    />
  );
}
