import { useCan } from "@getaudits/host-contract";
import { EmptyState } from "@getaudits/ui-kit";
import { Link, Navigate, Route, Routes } from "react-router";
import { CompaniesPage } from "./companies/CompaniesPage";
import { ACTIONS } from "./features";
import { LocationsPage } from "./locations/LocationsPage";

function Index() {
  const canCompanies = useCan(ACTIONS.company.view);
  const canLocations = useCan(ACTIONS.location.view);
  if (canCompanies) return <Navigate to="companies" replace />;
  if (canLocations) return <Navigate to="locations" replace />;
  return <EmptyState title="Nothing to configure" description="You have no configuration access." />;
}

/** Exposed `./App`. Routes are relative to the host's `/configuration/*`. */
export default function App() {
  return (
    <Routes>
      <Route index element={<Index />} />
      <Route path="companies/*" element={<CompaniesPage />} />
      <Route path="locations/*" element={<LocationsPage />} />
      <Route
        path="*"
        element={<EmptyState title="Page not found" action={<Link to="companies">Go to companies</Link>} />}
      />
    </Routes>
  );
}
