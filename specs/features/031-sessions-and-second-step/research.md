# 031. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |

- **R1. A session has an id already.** Cognito adds `origin_jti` to access tokens when token revocation is on for the client, and calls it "a token-revocation identifier associated with your user's refresh token" ([access token](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-access-token.html), [revocation](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html)). Revocation is on for the dev client (read 26-12-2026). That it stays the same when tokens are renewed is implied there, not stated: T1 checks it on dev.
- **R2. Revoking at Cognito is not enough.** Revoked tokens still pass a local signature and expiry check (same page), which is how our services check them. So the platform must keep its own list.
- **R3. One place to refuse.** Module services act only on an access grant the platform issues, which lasts 300 seconds (`GRANT_TTL_SECONDS`, `services/shared/src/getaudits_shared/access_grant.py`). Refusing an ended session in the platform's `request_context` and in renewal stops the rest within that time, with no change to them.
- **R4. Ending all of a person's sessions.** `AdminUserGlobalSignOut` "revokes all of the target user's refresh, ID, and access tokens" (revocation page). It cannot end only one.
- **R5. Authenticator codes.** With the pool's second step optional, `AdminSetUserMFAPreference` sets it for each person ([MFA](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa.html)). `AssociateSoftwareToken` and `VerifySoftwareToken` take the person's access token or a challenge's session, and `AdminRespondToAuthChallenge` answers a challenge such as an MFA code (AWS SDK service model, read 26-12-2026). The dev pool has it off today.
- **R6. A lost phone.** `AdminDeleteSoftwareToken` is made for this ([TOTP](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa-totp.html)). The installed AWS SDK knows it.
- **R7. Price.** Authenticator codes are listed for the Essentials tier, which the pool uses ([pricing](https://aws.amazon.com/cognito/pricing/)). The page names a separate charge for SMS and says nothing about one for authenticator codes.
- **R8. Not found.** The pages read do not say how the custom sign-in (mobile code) behaves for a person with a second step. FR-031-11 does not rely on it: the platform decides from its own record of the session.
- **R9. The set-up picture.** `qrcode-generator` 2.0.4 is MIT licensed and has no dependencies (npm registry, 26-12-2026).
