import { HostProvider } from "@getaudits/host-contract";
import {
  AppShell,
  AreaMenu,
  BrandMark,
  Button,
  Header,
  SelectField,
  ThemeProvider,
  ToastProvider,
  useTheme,
} from "@getaudits/ui-kit";
import { useState, type ComponentType } from "react";
import { createFakeHost, type FakeHost, type FakeHostOptions } from "./fakeHost";

export type DevHostProps = FakeHostOptions & {
  /** The remote's exposed component (its `./App`), imported directly (plan A17). */
  app: ComponentType;
  /** Remote name, shown in the menu. */
  name?: string;
  /** Pass a fake host to control it from a test. */
  fakeHost?: FakeHost;
};

function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  return (
    <Button size="sm" onClick={() => setTheme(theme === "light" ? "dark" : "light")}>
      {theme === "light" ? "Dark theme" : "Light theme"}
    </Button>
  );
}

function Frame({ app: App, name = "Remote", fakeHost }: Required<Pick<DevHostProps, "app" | "fakeHost">> & { name?: string }) {
  const [host, setHost] = useState(() => fakeHost.host());
  const [signedOut, setSignedOut] = useState(false);
  return (
    <AppShell
      header={
        <Header title={<BrandMark suffix="stub host" />}>
          <SelectField
            label="Company"
            value={host.company.id}
            options={host.companies.map((c) => ({ value: c.id, label: `${c.name} (${c.code})` }))}
            onChange={(e) => {
              fakeHost.selectCompany(e.target.value);
              setHost(fakeHost.host());
            }}
          />
          <ThemeToggle />
          <Button
            size="sm"
            onClick={() => {
              fakeHost.signOut();
              setSignedOut(true);
            }}
          >
            Sign out
          </Button>
        </Header>
      }
      sidebar={
        <AreaMenu
          label="Main"
          areas={[{ id: "remote", label: name, icon: "grid", href: "/", sections: [] }]}
          activeArea="remote"
          expanded={false}
        />
      }
    >
      {signedOut ? (
        <p>Signed out (stub host). Reload the page to start again.</p>
      ) : (
        <HostProvider value={host}>
          <div key={host.company.id} data-company-id={host.company.id}>
            <App />
          </div>
        </HostProvider>
      )}
    </AppShell>
  );
}

/**
 * Runs a remote on its own with a fake session and two fake companies (FR-001-09). The company
 * switcher re-mounts the remote and emits `company-changed`, like the real host.
 */
export function DevHost({ app, name, fakeHost, ...options }: DevHostProps) {
  const [host] = useState(() => fakeHost ?? createFakeHost(options));
  return (
    <ThemeProvider defaultTheme="light">
      <ToastProvider>
        <Frame app={app} name={name} fakeHost={host} />
      </ToastProvider>
    </ThemeProvider>
  );
}
