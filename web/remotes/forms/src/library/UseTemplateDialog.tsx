import { useToast } from "@getaudits/ui-kit";
import { useNavigate } from "react-router";
import { useFormsClient } from "../api/client";
import { useLookups } from "../shared/useLookups";
import { ChecklistDetailsDialog } from "./ChecklistDetailsDialog";
import { useTemplate, type TemplateCard } from "./templatesApi";

type Props = {
  template: Pick<TemplateCard, "id" | "name" | "description">;
  builderPath: (id: string) => string;
  onClose: () => void;
};

/** Makes a draft checklist from a template and opens it in the builder (FR-008-12). */
export function UseTemplateDialog({ template, builderPath, onClose }: Props) {
  const client = useFormsClient();
  const lookups = useLookups();
  const navigate = useNavigate();
  const toast = useToast();
  return (
    <ChecklistDetailsDialog
      lookups={lookups}
      title="Use this template"
      initialName={template.name}
      submitLabel="Create and open"
      onClose={onClose}
      onSave={async (body) => {
        const made = await useTemplate(client, template.id, { ...body, description: body.description || template.description });
        toast.show({ tone: "success", message: `${made.name} created from the template. Review it, then publish.` });
        navigate(builderPath(made.id));
      }}
    />
  );
}
