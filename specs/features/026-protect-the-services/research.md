# 026. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

- **R1. Public addresses.** Every service has an HTTP API with its own `execute-api` address, and Copilot a function address (`deploy/terraform/modules/service/main.tf`). CloudFront forwards `/api/<service>/*` to them. Both kinds of address answer anyone.
- **R2. Proving the front door.** CloudFront can add a fixed header to every request it forwards to an origin (`custom_header`), replacing one the caller sent with the same name.
- **R3. Who sent it.** Browsers set `Sec-Fetch-Site`, `Origin` and `Referer`; page scripts cannot change them. A program outside a browser can.
- **R4. The visitor's address.** `X-Forwarded-For` starts with whatever the caller typed. A CloudFront function can write `event.viewer.ip` into a header on each request.
- **R5. Sign-in today.** The platform checks the password with Cognito, which slows repeated failures per account. Nothing counts failures across accounts from one address. Sign-up already keeps scrambled addresses (021).
- **R6. Files today.** Uploads go straight to S3 with a signed form; the service reads the first bytes when the upload is confirmed. A PDF with a script passes that check.
- **R7. Other callers.** The payment provider calls `/billing/webhook` without a browser and signs the body. The API gateway reads `/access-keys.json` to check tokens. Module services verify tokens with the same list.
- **R8. Limits per copy.** Lambda runs several copies, so a count in memory is per copy. A shared count would cost a database write per request.
