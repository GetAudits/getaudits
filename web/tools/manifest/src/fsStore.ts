import { ConflictError, type ObjectStore, type PutOptions, type StoredObject } from "./store";

/** The few file operations the local store needs; the CLI passes Node's `fs/promises`. */
export interface FsLike {
  readFile(path: string, encoding: "utf8"): Promise<string>;
  writeFile(path: string, data: string, encoding: "utf8"): Promise<void>;
  rename(from: string, to: string): Promise<void>;
  mkdir(path: string, options: { recursive: true }): Promise<unknown>;
}

export type Hasher = (text: string) => string;

function isMissing(err: unknown): boolean {
  return typeof err === "object" && err !== null && (err as { code?: unknown }).code === "ENOENT";
}

/**
 * Local folder store for development and tests. ETags are content hashes. The compare and the
 * rename happen in one process, so the condition protects against a change made between this
 * tool's read and write, not against two writers racing in the same instant (S3 checks that
 * on the server).
 */
export class FsStore implements ObjectStore {
  readonly description: string;

  constructor(
    private readonly root: string,
    private readonly fs: FsLike,
    private readonly hash: Hasher,
  ) {
    this.description = `folder ${root}`;
  }

  private path(key: string): string {
    if (key.split("/").some((part) => part === ".." || part === "")) {
      throw new Error(`Invalid store key: ${key}`);
    }
    return `${this.root.replace(/[\\/]+$/, "")}/${key}`;
  }

  async get(key: string): Promise<StoredObject | null> {
    try {
      const text = await this.fs.readFile(this.path(key), "utf8");
      return { text, etag: this.hash(text) };
    } catch (err) {
      if (isMissing(err)) return null;
      throw err;
    }
  }

  async put(key: string, text: string, options: PutOptions = {}): Promise<string> {
    if (options.ifMatch !== undefined) {
      const current = await this.get(key);
      const ok = options.ifMatch === null ? current === null : current?.etag === options.ifMatch;
      if (!ok) throw new ConflictError(key);
    }
    const path = this.path(key);
    await this.fs.mkdir(path.slice(0, path.lastIndexOf("/")), { recursive: true });
    const temp = `${path}.tmp-${Date.now()}`;
    await this.fs.writeFile(temp, text, "utf8");
    await this.fs.rename(temp, path);
    return this.hash(text);
  }

  async exists(key: string): Promise<boolean> {
    return (await this.get(key)) !== null;
  }
}
