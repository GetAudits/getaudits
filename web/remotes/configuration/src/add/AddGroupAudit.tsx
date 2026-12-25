import "../configuration.css";
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { GroupAuditFormDialog } from "../people/GroupAuditFormDialog";
import { createGroup, useAuditsClient } from "../people/peopleApi";

/** Add a group audit from another screen (024). */
export default function AddGroupAudit({ onClose, onAdded }: AddDialogProps) {
  const client = useAuditsClient();
  return (
    <GroupAuditFormDialog
      onClose={onClose}
      onSave={async (body) => {
        const made = await createGroup(client, body);
        onAdded({ id: made.id, name: made.name });
      }}
    />
  );
}
