import { mountDevHost } from "@getaudits/dev-host/mount";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";

// Stub host settings: VITE_API_BASE points at a local platform service, VITE_DEV_TOKEN is a token
// from the local fake issuer. Both are optional; without them the App runs but API calls fail.
mountDevHost(App, {
  name: "Template",
  features: REQUIRED_FEATURES,
  apiBase: import.meta.env.VITE_API_BASE ?? "http://localhost:8000",
  token: import.meta.env.VITE_DEV_TOKEN,
});
