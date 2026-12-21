/**
 * Keeps an open audit's waiting changes and files on the device (005 T14, T15; plan A14):
 * IndexedDB database `getaudits-audits` with stores `changes` (one entry per audit) and `files`
 * (photos and documents waiting to upload). Without IndexedDB (private windows in some browsers)
 * the screen falls back to memory and says changes are not kept if the tab closes.
 */
import { MemoryStore, type Pending, type PendingStore } from "./queue";

const DB_NAME = "getaudits-audits";
const DB_VERSION = 1;

export type WaitingFile = {
  /** The attachment id the service gave when it was added, or a local id while offline. */
  id: string;
  auditId: string;
  questionId: string;
  kind: "photo" | "file";
  fileName: string;
  contentType: string;
  blob: Blob;
  addedAt: string;
  /** The photo as taken, kept for the record when `blob` is its stamped copy (009 T15). */
  original?: { blob: Blob; contentType: string };
};

export interface FileStore {
  list(auditId: string): Promise<WaitingFile[]>;
  put(file: WaitingFile): Promise<void>;
  remove(id: string): Promise<void>;
}

function request<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("IndexedDB request failed"));
  });
}

let opening: Promise<IDBDatabase> | null = null;

function open(): Promise<IDBDatabase> {
  opening ??= new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains("changes")) db.createObjectStore("changes");
      if (!db.objectStoreNames.contains("files")) {
        db.createObjectStore("files", { keyPath: "id" }).createIndex("auditId", "auditId");
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => {
      opening = null;
      reject(req.error ?? new Error("IndexedDB is not available"));
    };
  });
  return opening;
}

async function tx<T>(store: string, mode: IDBTransactionMode, work: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  return request(work(db.transaction(store, mode).objectStore(store)));
}

export class IndexedDbStore implements PendingStore, FileStore {
  async load(auditId: string): Promise<Pending | null> {
    return ((await tx("changes", "readonly", (s) => s.get(auditId))) as Pending | undefined) ?? null;
  }
  async save(auditId: string, pending: Pending): Promise<void> {
    await tx("changes", "readwrite", (s) => s.put(pending, auditId));
  }
  async clear(auditId: string): Promise<void> {
    await tx("changes", "readwrite", (s) => s.delete(auditId));
  }
  async list(auditId: string): Promise<WaitingFile[]> {
    return (await tx("files", "readonly", (s) => s.index("auditId").getAll(auditId))) as WaitingFile[];
  }
  async put(file: WaitingFile): Promise<void> {
    await tx("files", "readwrite", (s) => s.put(file));
  }
  async remove(id: string): Promise<void> {
    await tx("files", "readwrite", (s) => s.delete(id));
  }
}

/** Files kept in memory, for tests and when IndexedDB is not available. */
export class MemoryFileStore implements FileStore {
  readonly items = new Map<string, WaitingFile>();
  async list(auditId: string): Promise<WaitingFile[]> {
    return [...this.items.values()].filter((f) => f.auditId === auditId);
  }
  async put(file: WaitingFile): Promise<void> {
    this.items.set(file.id, file);
  }
  async remove(id: string): Promise<void> {
    this.items.delete(id);
  }
}

export type DeviceStores = { changes: PendingStore; files: FileStore; durable: boolean };

/** IndexedDB when it opens, otherwise memory (`durable: false`). */
export async function deviceStores(): Promise<DeviceStores> {
  if (typeof indexedDB === "undefined") return { changes: new MemoryStore(), files: new MemoryFileStore(), durable: false };
  try {
    await open();
    const db = new IndexedDbStore();
    return { changes: db, files: db, durable: true };
  } catch {
    return { changes: new MemoryStore(), files: new MemoryFileStore(), durable: false };
  }
}
