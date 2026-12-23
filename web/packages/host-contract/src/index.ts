// Public API of @getaudits/host-contract.
export type {
  ActionScope,
  ApiClient,
  Billing,
  CompanyRef,
  ExposedModule,
  Entitlement,
  FeaturePolicy,
  Governance,
  HostApi,
  HostEventName,
  HostEvents,
  LicenceType,
  PolicyCapsule,
  Session,
  Unsubscribe,
} from "./types";
export { HOST_EVENTS, createEventBus } from "./events";
export type { EventBus } from "./events";
export { can, hasAnyFeature, licenceAllowed } from "./entitlement";
export { MANIFEST_SCHEMA_VERSION, MENU_GROUPS, remotesManifestSchema, validateRemotesManifest } from "./manifest";
export type { ManifestResult, MenuGroup, RemoteEntry, RemotePage, RemotesManifest } from "./manifest";
export { HostProvider, useCan, useCompany, useHost, useHostEvent } from "./react";
export type { HostProviderProps } from "./react";
