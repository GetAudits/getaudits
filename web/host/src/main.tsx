import "./fonts.css";
import "@getaudits/ui-kit/tokens.css";
import "@getaudits/ui-kit/kit.css";
import "./host.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { HostApp } from "./App";
import { createAuthProvider } from "./auth";
import { readConfig } from "./config";
import { CrashScreen } from "./shell/CrashScreen";

const config = readConfig();
const root = createRoot(document.getElementById("root")!);

createAuthProvider(config).then(
  (auth) =>
    root.render(
      <StrictMode>
        <CrashScreen>
          <BrowserRouter>
            <HostApp auth={auth} apiBase={config.apiBase} />
          </BrowserRouter>
        </CrashScreen>
      </StrictMode>,
    ),
  (error: unknown) => {
    console.error("GetAudits sign-in could not start", error);
    document.getElementById("root")!.textContent = "GetAudits could not start. Reload the page to try again.";
  },
);
