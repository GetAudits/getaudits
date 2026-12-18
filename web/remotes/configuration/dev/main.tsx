import { mountDevHost } from "@getaudits/dev-host/mount";
import App from "../src/App";
import { REQUIRED_FEATURES } from "../src/features";

// VITE_API_BASE: local platform service; VITE_DEV_TOKEN: token from the local fake issuer.
mountDevHost(App, {
  name: "Configuration",
  features: REQUIRED_FEATURES,
  apiBase: import.meta.env.VITE_API_BASE ?? "http://localhost:8000",
  token: import.meta.env.VITE_DEV_TOKEN,
});
