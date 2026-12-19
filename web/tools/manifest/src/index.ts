// Public API of the manifest tool, bundled to dist/index.js for bin/manifest.mjs.
export { run, USAGE } from "./cli";
export type { CliDeps } from "./cli";
export { addRemote, rollback, ReleaseError, setVersion, verify } from "./operations";
export type { Change, HistoryEntry, RemoteDefinition, VerifyResult } from "./operations";
export { FsStore } from "./fsStore";
export type { FsLike, Hasher } from "./fsStore";
export { S3Store } from "./s3Store";
export { fromAwsSdk } from "./awsS3";
export type { AwsSdk } from "./awsS3";
export type { S3Like } from "./s3Store";
export { assetKey, ConflictError, HISTORY_KEY, MANIFEST_KEY } from "./store";
export type { ObjectStore, PutOptions, StoredObject } from "./store";
