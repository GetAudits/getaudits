import { loadRemote, registerRemotes } from "@module-federation/runtime";
import type { RemoteEntry } from "@getaudits/host-contract";
import type { ComponentType } from "react";

export type RemoteModule = { default: ComponentType };

/** Federation calls the host makes; tests pass a fake. */
export interface RemoteLoader {
  register(remotes: RemoteEntry[]): void;
  /** Loads the remote's exposed `./App`. */
  load(name: string): Promise<RemoteModule>;
}

/**
 * Real loader on the module federation runtime, as proven in the trial build: register the
 * manifest's entries with `force` (a new version replaces an old one), then load `<name>/App`.
 */
export const federationLoader: RemoteLoader = {
  register(remotes) {
    registerRemotes(
      remotes.map((r) => ({ name: r.name, entry: r.entry })),
      { force: true },
    );
  },
  async load(name) {
    const mod = await loadRemote<RemoteModule>(`${name}/App`);
    if (!mod || typeof mod.default !== "function") {
      throw new Error(`Module "${name}" did not provide an App component`);
    }
    return mod;
  },
};
