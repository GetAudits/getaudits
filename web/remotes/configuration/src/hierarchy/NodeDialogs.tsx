import { Button, Dialog, FormErrors, SelectField, TextField } from "@getaudits/ui-kit";
import { useHost } from "@getaudits/host-contract";
import { AddHere, useMore } from "@getaudits/ui-parts/add-here";
import { useId, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { TagPicker } from "../shared/TagPicker";
import { createNode, moveNode, trail, updateNode, type HierarchyTypeOut, type NodeOut } from "./hierarchyApi";

type FormProps = {
  /** Set when editing; otherwise a new node goes under `parent`. */
  node?: NodeOut;
  parent?: NodeOut;
  /** Offered to choose from when the page has no parent in hand (024). */
  parents?: NodeOut[];
  types: HierarchyTypeOut[];
  onClose: () => void;
  onSaved: (node: NodeOut) => void;
};

/** Create a node under a parent, or edit a node's name, code and tags (FR-002-44, A14). */
export function NodeFormDialog({ node, parent, parents, types, onClose, onSaved }: FormProps) {
  const host = useHost();
  const client = usePlatformClient();
  const formId = `node-form-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [activeTypes, addType] = useMore(types.filter((t) => t.status === 1).map((t) => ({ id: t.id, name: t.name })));
  const [parentId, setParentId] = useState(parent?.id ?? parents?.find((p) => p.parentId === null)?.id ?? "");
  const [typeId, setTypeId] = useState(node?.hierarchyTypeId ?? "");
  const [name, setName] = useState(node?.name ?? "");
  const [code, setCode] = useState(node?.code ?? "");
  const [tags, setTags] = useState<string[]>(node?.tags ?? []);
  const [errors, setErrors] = useState<Partial<Record<"parent" | "type" | "name" | "code", string>>>({});
  const [formErrors, setFormErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const found: typeof errors = {};
    if (!node && !parentId) found.parent = "Choose where it sits";
    if (!node && !typeId) found.type = "Choose a type";
    if (!name.trim()) found.name = "Enter a name";
    if (!code.trim()) found.code = "Enter a code";
    setErrors(found);
    setFormErrors([]);
    if (Object.keys(found).length) return;
    setSaving(true);
    try {
      const saved = node
        ? await updateNode(client, node.id, { name: name.trim(), code: code.trim(), tags })
        : await createNode(client, {
            hierarchyTypeId: typeId,
            parentId,
            name: name.trim(),
            code: code.trim(),
            tags,
          });
      onSaved(saved);
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "duplicate_code") setErrors({ code: problem.message });
      else setFormErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title={node ? `Edit ${node.name}` : parent ? `New node under ${parent.name}` : "New hierarchy node"}
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            {node ? "Save changes" : "Create node"}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={formErrors} />
        {node || parent ? null : (
          <SelectField
            label="Under"
            required
            placeholder="Choose a node"
            value={parentId}
            error={errors.parent}
            options={(parents ?? []).map((p) => ({ value: p.id, label: trail(p, new Map((parents ?? []).map((n) => [n.id, n]))) }))}
            onChange={(e) => setParentId(e.target.value)}
          />
        )}
        {node ? null : (
          <>
          <SelectField
            label="Type"
            required
            placeholder="Choose a type"
            value={typeId}
            error={errors.type}
            options={activeTypes.map((t) => ({ value: t.id, label: t.name }))}
            onChange={(e) => setTypeId(e.target.value)}
          />
          <AddHere
            host={host}
            kind="hierarchyType"
            load={() => import("../add/AddType")}
            onAdded={(item) => {
              addType({ id: item.id, name: item.name });
              setTypeId(item.id);
            }}
          />
          </>
        )}
        <TextField label="Name" required maxLength={120} value={name} error={errors.name} onChange={(e) => setName(e.target.value)} />
        <TextField
          label="Code"
          required
          maxLength={40}
          hint="Unique in your organization."
          value={code}
          error={errors.code}
          onChange={(e) => setCode(e.target.value)}
        />
        <TagPicker label="Tags" value={tags} onChange={setTags} maxTags={50} />
      </form>
    </Dialog>
  );
}

type MoveProps = { node: NodeOut; nodes: NodeOut[]; onClose: () => void; onMoved: (node: NodeOut) => void };

/** Move a node and everything under it; its own subtree is never offered as a parent (A14). */
export function MoveNodeDialog({ node, nodes, onClose, onMoved }: MoveProps) {
  const client = usePlatformClient();
  const formId = `move-form-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const choices = nodes
    .filter((n) => n.status === 1 && !n.path.startsWith(node.path) && n.id !== node.parentId)
    .map((n) => ({ value: n.id, label: trail(n, byId) }))
    .sort((a, b) => a.label.localeCompare(b.label));
  const [parentId, setParentId] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [saving, setSaving] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!parentId) {
      setError("Choose the new parent");
      return;
    }
    setSaving(true);
    try {
      onMoved(await moveNode(client, node.id, parentId));
    } catch (err) {
      setError(problemOf(err).message);
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title={`Move ${node.name}`}
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            Move node
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <SelectField
          label="New parent"
          required
          placeholder="Choose a node"
          hint="Everything under this node moves with it."
          value={parentId}
          error={error}
          options={choices}
          onChange={(e) => setParentId(e.target.value)}
        />
      </form>
    </Dialog>
  );
}
