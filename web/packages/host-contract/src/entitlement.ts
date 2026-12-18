import type { Entitlement, LicenceType } from "./types";

/**
 * True when any policy grants the action (for example `company:portal:edit`). Used to show or
 * hide buttons only: the server checks every request again, with scope.
 */
export function can(entitlement: Entitlement, action: string): boolean {
  return Object.values(entitlement.policies).some((p) => action in p.actionScopes);
}

/** True when the user has at least one of the features; an empty list needs none. */
export function hasAnyFeature(entitlement: Entitlement, features: readonly string[]): boolean {
  if (features.length === 0) return true;
  return features.some((f) => {
    const policy = entitlement.policies[f];
    return policy !== undefined && Object.keys(policy.actionScopes).length > 0;
  });
}

/** True when the licence is in the list; an empty or missing list allows every licence. */
export function licenceAllowed(licence: LicenceType, licences?: readonly LicenceType[]): boolean {
  return !licences || licences.length === 0 || licences.includes(licence);
}
