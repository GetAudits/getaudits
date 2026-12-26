/* global process, console, fetch, Buffer, URL */
// One origin for the browser, standing in for CloudFront (plan, AWS: behaviours):
//   /api/forms/*            -> forms service (127.0.0.1:8703)
//   /api/schedules/*        -> schedules service (127.0.0.1:8704)
//   /api/audits/*           -> audits service (127.0.0.1:8705), local attachment files included
//   /api/actions/*          -> actions service (127.0.0.1:8706), local evidence files included
//   /api/reports/*          -> reports service (127.0.0.1:8707), local report files included
//   /api/notifications/*    -> notifications service (127.0.0.1:8708)
//   /api/analytics/*        -> analytics service (127.0.0.1:8709)
//   /api/workflows/*        -> workflows service (127.0.0.1:8710), local signature files included
//   /api/media/*            -> media service (127.0.0.1:8711), local report PDFs included
//   /api/copilot/*          -> copilot service (127.0.0.1:8712), answers streamed as written
//   /api/joining/*          -> joining service (127.0.0.1:8713)
//   /api/*                  -> platform service (127.0.0.1:8702)
//   /v1/openapi.json        -> public API reference, no key (127.0.0.1:8740)
//   /v1/*                   -> public API (127.0.0.1:8740) after the key authorizer allows the
//                              request, with its access grant, as API Gateway does (011 plan A13;
//                              the usage plan's request limits are not applied locally)
//   /issuer/*               -> fake issuer (127.0.0.1:8701), so the browser needs no CORS
//   /remotes.json           -> local remote store, Cache-Control: no-cache (research Q7)
//   /remotes/<name>/<v>/*   -> local remote store, versioned and long cached
//   anything else           -> host build, with index.html for app routes
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize, sep } from "node:path";
import { Readable } from "node:stream";
import { ACTIONS_PORT, ANALYTICS_PORT, AUDITS_PORT, CDN_DIR, NOTIFICATIONS_PORT, REPORTS_PORT, FORMS_PORT, GATEWAY_PORT, HOST_DIR, ISSUER_PORT, PLATFORM_PORT, PUBLIC_PORT, SCHEDULES_PORT, WORKFLOWS_PORT, MEDIA_PORT, COPILOT_PORT, JOINING_PORT } from "./config.mjs";

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".map": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
};

// What CloudFront adds in AWS (deploy/terraform/dev/web.tf): the secret that proves a call came
// through the site, the visitor's real address over anything they sent, and the page rules, so a
// script or a caller that would be refused there is refused here too (026).
const EDGE_SECRET = "local-stack-edge"; // tools/local-stack.py EDGE_SECRET
const PAGE_RULES =
  "script-src 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'";

/** A file under root for a URL path, or null; refuses paths that climb out of root. */
function fileUnder(root, urlPath) {
  const path = normalize(join(root, decodeURIComponent(urlPath)));
  if (path !== root && !path.startsWith(root + sep)) return null;
  return existsSync(path) && statSync(path).isFile() ? path : null;
}

function sendFile(res, path, cacheControl) {
  res.writeHead(200, {
    "Content-Type": TYPES[extname(path)] ?? "application/octet-stream",
    "Cache-Control": cacheControl,
    "Content-Security-Policy": PAGE_RULES,
  });
  createReadStream(path).pipe(res);
}

async function proxy(req, res, target, extraHeaders = {}) {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const headers = {
    ...req.headers,
    "x-getaudits-edge": EDGE_SECRET,
    "x-getaudits-visitor": req.socket.remoteAddress ?? "",
    ...extraHeaders,
  };
  delete headers.host;
  delete headers.connection;
  try {
    const upstream = await fetch(target, {
      method: req.method,
      headers,
      body: chunks.length > 0 ? Buffer.concat(chunks) : undefined,
      redirect: "manual",
    });
    const out = {};
    upstream.headers.forEach((value, key) => {
      if (!["content-encoding", "content-length", "transfer-encoding", "connection"].includes(key)) out[key] = value;
    });
    res.writeHead(upstream.status, out);
    if (upstream.body) Readable.fromWeb(upstream.body).pipe(res);
    else res.end();
  } catch (err) {
    res.writeHead(502, { "Content-Type": "text/plain" });
    res.end(`gateway: ${target} is not reachable (${err.message})`);
  }
}

function sendError(res, status, code, message) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify({ error: { code, message, details: null, requestId: null } }));
}

/** API Gateway's part for /v1: ask the authorizer, answer its refusal as 401, else pass the grant on. */
async function publicApi(req, res, path, search) {
  const target = `http://127.0.0.1:${PUBLIC_PORT}${path}${search}`;
  if (path === "/v1/openapi.json") return proxy(req, res, target);
  let answer;
  try {
    const decision = await fetch(`http://127.0.0.1:${PUBLIC_PORT}/events`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        type: "REQUEST",
        methodArn: "local",
        path,
        httpMethod: req.method,
        headers: { Authorization: req.headers.authorization ?? "" },
      }),
    });
    answer = await decision.json();
  } catch (err) {
    return sendError(res, 502, "unavailable", `The authorizer is not reachable (${err.message})`);
  }
  if (answer?.policyDocument?.Statement?.[0]?.Effect !== "Allow") {
    const reason = answer?.context?.reason ?? "invalid_key";
    if (reason === "unknown_path") return sendError(res, 404, "not_found", "No such route");
    return sendError(res, 401, reason, "The API key is not valid");
  }
  delete req.headers.authorization;
  return proxy(req, res, target, { "x-access-grant": answer.context.grant });
}

const server = createServer((req, res) => {
  const url = new URL(req.url ?? "/", "http://gateway.local");
  const path = url.pathname;
  if (path.startsWith("/api/forms/")) return proxy(req, res, `http://127.0.0.1:${FORMS_PORT}${path}${url.search}`);
  if (path.startsWith("/api/schedules/")) return proxy(req, res, `http://127.0.0.1:${SCHEDULES_PORT}${path}${url.search}`);
  if (path.startsWith("/api/audits/")) return proxy(req, res, `http://127.0.0.1:${AUDITS_PORT}${path}${url.search}`);
  if (path.startsWith("/api/actions/")) return proxy(req, res, `http://127.0.0.1:${ACTIONS_PORT}${path}${url.search}`);
  if (path.startsWith("/api/reports/")) return proxy(req, res, `http://127.0.0.1:${REPORTS_PORT}${path}${url.search}`);
  if (path.startsWith("/api/analytics/")) return proxy(req, res, `http://127.0.0.1:${ANALYTICS_PORT}${path}${url.search}`);
  if (path.startsWith("/api/workflows/")) return proxy(req, res, `http://127.0.0.1:${WORKFLOWS_PORT}${path}${url.search}`);
  if (path.startsWith("/api/media/")) return proxy(req, res, `http://127.0.0.1:${MEDIA_PORT}${path}${url.search}`);
  if (path.startsWith("/api/copilot/")) return proxy(req, res, `http://127.0.0.1:${COPILOT_PORT}${path}${url.search}`);
  if (path.startsWith("/api/joining/")) return proxy(req, res, `http://127.0.0.1:${JOINING_PORT}${path}${url.search}`);
  if (path.startsWith("/api/notifications/")) return proxy(req, res, `http://127.0.0.1:${NOTIFICATIONS_PORT}${path}${url.search}`);
  if (path.startsWith("/api/")) return proxy(req, res, `http://127.0.0.1:${PLATFORM_PORT}${path}${url.search}`);
  if (path.startsWith("/v1/")) return publicApi(req, res, path, url.search);
  if (path.startsWith("/issuer/")) {
    return proxy(req, res, `http://127.0.0.1:${ISSUER_PORT}${path.slice("/issuer".length)}${url.search}`);
  }
  if (path === "/remotes.json" || path.startsWith("/remotes/")) {
    const file = fileUnder(CDN_DIR, path);
    if (!file) {
      res.writeHead(404, { "Content-Type": "text/plain" });
      return res.end("not found");
    }
    return sendFile(res, file, path === "/remotes.json" ? "no-cache" : "public, max-age=31536000, immutable");
  }
  if (path === "/health") {
    res.writeHead(200, { "Content-Type": "text/plain" });
    return res.end("ok");
  }
  const file = fileUnder(HOST_DIR, path === "/" ? "/index.html" : path);
  if (file) return sendFile(res, file, file.endsWith("index.html") ? "no-cache" : "public, max-age=31536000");
  if (path.startsWith("/assets/") || extname(path)) {
    res.writeHead(404, { "Content-Type": "text/plain" });
    return res.end("not found");
  }
  return sendFile(res, join(HOST_DIR, "index.html"), "no-cache");
});

if (!existsSync(join(HOST_DIR, "index.html"))) {
  console.error("gateway: no host build; run `pnpm --filter @getaudits/e2e prepare-stack` first.");
  process.exit(2);
}
server.listen(GATEWAY_PORT, "127.0.0.1", () => console.log(`gateway on http://127.0.0.1:${GATEWAY_PORT}`));
