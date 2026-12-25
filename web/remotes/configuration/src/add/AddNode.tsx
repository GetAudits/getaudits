import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { Button, Dialog, FormErrors, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import "../configuration.css";
import { listNodes, listTypes, type HierarchyTypeOut, type NodeOut } from "../hierarchy/hierarchyApi";
import { NodeFormDialog } from "../hierarchy/NodeDialogs";

/** Add a hierarchy node from another screen (024): the page did not come from a parent, so it is chosen here. */
export default function AddNode({ onClose, onAdded }: AddDialogProps) {
  const client = usePlatformClient();
  const [tree, setTree] = useState<{ nodes: NodeOut[]; types: HierarchyTypeOut[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    Promise.all([listNodes(client, false, abort.signal), listTypes(client, abort.signal)]).then(
      ([nodes, types]) => setTree({ nodes, types }),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client]);

  if (!tree) {
    return (
      <Dialog open title="New hierarchy node" onClose={onClose} size="md" footer={<Button onClick={onClose}>Cancel</Button>}>
        {error ? <FormErrors title="Could not load the hierarchy" errors={[{ message: error }]} /> : <Spinner label="Loading the hierarchy" />}
      </Dialog>
    );
  }
  return (
    <NodeFormDialog
      parents={tree.nodes}
      types={tree.types}
      onClose={onClose}
      onSaved={(node) => onAdded({ id: node.id, name: node.name, detail: { hierarchyType: node.hierarchyTypeName } })}
    />
  );
}
