import type { FsLike, Hasher } from "../src/fsStore";

/** A file system held in a Map, with Node-style ENOENT errors. */
export function memoryFs(initial: Record<string, string> = {}): FsLike & { files: Map<string, string> } {
  const files = new Map(Object.entries(initial));
  const missing = (path: string) => Object.assign(new Error(`ENOENT: ${path}`), { code: "ENOENT" });
  return {
    files,
    async readFile(path) {
      const text = files.get(path);
      if (text === undefined) throw missing(path);
      return text;
    },
    async writeFile(path, data) {
      files.set(path, data);
    },
    async rename(from, to) {
      const text = files.get(from);
      if (text === undefined) throw missing(from);
      files.delete(from);
      files.set(to, text);
    },
    async mkdir() {
      return undefined;
    },
  };
}

/** FNV-1a, enough to tell contents apart in tests. */
export const testHash: Hasher = (text) => {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, "0");
};

export const ORIGIN = "https://cdn.example.test";

export function entry(name: string, version: string): string {
  return `${ORIGIN}/remotes/${name}/${version}/mf-manifest.json`;
}

export function manifestText(versions: Record<string, string>): string {
  const remotes = Object.entries(versions).map(([name, version]) => ({
    name,
    version,
    entry: entry(name, version),
    label: name[0]!.toUpperCase() + name.slice(1),
    path: name,
    requires: { anyFeature: [`feat:${name}`] },
  }));
  return `${JSON.stringify({ schema: 1, remotes }, null, 2)}\n`;
}

/** A store root with host files, a manifest and the given uploaded remote versions. */
export function releaseFiles(
  root: string,
  live: Record<string, string>,
  uploaded: [string, string][],
): Record<string, string> {
  const files: Record<string, string> = {
    [`${root}/index.html`]: "<!doctype html><script src=/assets/host-1a2b.js></script>",
    [`${root}/assets/host-1a2b.js`]: "console.log('host')",
    [`${root}/remotes.json`]: manifestText(live),
  };
  for (const [name, version] of uploaded) {
    files[`${root}/remotes/${name}/${version}/mf-manifest.json`] = JSON.stringify({ name, version });
    files[`${root}/remotes/${name}/${version}/remoteEntry.js`] = `/* ${name} ${version} */`;
  }
  return files;
}
