import { loadRemote, registerRemotes } from "@module-federation/runtime";
import type { ExposedModule, RemoteEntry } from "@getaudits/host-contract";
import type { ComponentType } from "react";

export type RemoteModule = { default: ComponentType };

/** Federation calls the host makes; tests pass a fake. */
export interface RemoteLoader {
  register(remotes: RemoteEntry[]): void;
  /** Loads the remote's exposed `./App`. */
  load(name: string): Promise<RemoteModule>;
  /** Loads another exposed module, for `HostApi.loadModule` (006 T17). */
  loadExposed(name: string, exposed: string): Promise<ExposedModule>;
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
  async loadExposed(name, exposed) {
    const mod = await loadRemote<ExposedModule>(`${name}/${exposed}`);
    if (!mod || mod.default === undefined) {
      throw new Error(`Module "${name}" did not provide ${exposed}`);
    }
    return mod;
  },
};
