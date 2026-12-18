import { useCan, useCompany, useHost } from "@getaudits/host-contract";
import { Button, EmptyState, PageHeader } from "@getaudits/ui-kit";
import { Route, Routes } from "react-router";
import { ACTIONS } from "./features";

function Home() {
  const company = useCompany();
  const { session } = useHost();
  const canEdit = useCan(ACTIONS.edit);
  return (
    <>
      <PageHeader
        title="Template module"
        description={`Company ${company.name} (${company.code}), signed in as ${session.name}`}
        actions={canEdit ? <Button variant="primary">Add item</Button> : null}
      />
      <EmptyState
        title="Nothing here yet"
        description="Replace this screen with the module's first list screen."
      />
    </>
  );
}

/**
 * The remote's exposed `./App`. Routes are relative: the host mounts it under `/<path>/*`
 * (from remotes.json) and the stub host under `/*`.
 */
export default function App() {
  return (
    <Routes>
      <Route index element={<Home />} />
      <Route
        path="*"
        element={<EmptyState title="Page not found" description="This page is not part of the module." />}
      />
    </Routes>
  );
}
