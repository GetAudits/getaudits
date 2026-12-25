import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { usePlatformClient } from "../api/client";
import "../configuration.css";
import { CustomFieldFormDialog } from "../custom-fields/CustomFieldFormDialog";
import { createCustomField } from "../custom-fields/customFieldsApi";

/** Add a custom field from another screen (024). */
export default function AddCustomField({ onClose, onAdded }: AddDialogProps) {
  const client = usePlatformClient();
  return (
    <CustomFieldFormDialog
      onClose={onClose}
      onSave={async (body) => {
        const made = await createCustomField(client, body);
        onAdded({ id: made.id, name: made.label, detail: { fieldType: made.fieldType } });
      }}
    />
  );
}
