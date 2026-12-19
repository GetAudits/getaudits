import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Navigate, Route, Routes } from "react-router";
import { ACTIONS } from "./features";

// Each screen is its own chunk, loaded when first opened (plan A10 of feature 002).
const CompaniesPage = lazy(() =>
  import("./companies/CompaniesPage").then((m) => ({ default: m.CompaniesPage })),
);
const LocationsPage = lazy(() =>
  import("./locations/LocationsPage").then((m) => ({ default: m.LocationsPage })),
);

function Screen({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Spinner label="Loading" />}>{children}</Suspense>;
}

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
      <Route
        path="companies/*"
        element={
          <Screen>
            <CompaniesPage />
          </Screen>
        }
      />
      <Route
        path="locations/*"
        element={
          <Screen>
            <LocationsPage />
          </Screen>
        }
      />
      <Route
        path="*"
        element={<EmptyState title="Page not found" action={<Link to="companies">Go to companies</Link>} />}
      />
    </Routes>
  );
}
