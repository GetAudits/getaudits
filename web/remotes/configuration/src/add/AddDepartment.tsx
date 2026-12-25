import "../configuration.css";
import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { usePlatformClient } from "../api/client";
import { DepartmentFormDialog } from "../departments/DepartmentFormDialog";
import { createDepartment } from "../departments/departmentsApi";

/** Add a department from another screen (024). */
export default function AddDepartment({ initialName, onClose, onAdded }: AddDialogProps & { initialName?: string }) {
  const client = usePlatformClient();
  return (
    <DepartmentFormDialog
      initialName={initialName}
      onClose={onClose}
      onSave={async (body) => {
        const made = await createDepartment(client, body);
        onAdded({ id: made.id, name: made.name });
      }}
    />
  );
}
