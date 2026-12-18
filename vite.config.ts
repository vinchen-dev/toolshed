import { createHash } from "node:crypto";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import type { IncomingMessage } from "node:http";
import { join, relative, sep } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin, type ProxyOptions } from "vite";

const ROOT = import.meta.dirname;
const OUT = join(ROOT, "src", "shed", "static", "app");
const DASHBOARD = "localhost:8765";
// The files `pnpm build` reads; tests/test_app_build.py hashes the same ones by the same rule.
const ROOT_FILES = [
  "package.json",
  "pnpm-lock.yaml",
  "tsconfig.json",
  "vite.config.ts",
  "biome.json",
  "components.json",
];

function filesUnder(dir: string, keep: (name: string) => boolean): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    if (entry.name.startsWith(".") || entry.name === "node_modules") return [];
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return filesUnder(path, keep);
    return entry.isFile() && keep(entry.name) ? [path] : [];
  });
}

/** sha256 over `path + "\n" + sha256(bytes) + "\n"` for each input file, sorted by POSIX path. */
function sourceHash(): string {
  const files = [
    ...filesUnder(join(ROOT, "web"), () => true),
    ...ROOT_FILES.map((name) => join(ROOT, name)),
    ...filesUnder(join(ROOT, "tools"), (name) => name.endsWith(".ts") || name.endsWith(".tsx")),
  ];
  const named = files
    .map((path) => [relative(ROOT, path).split(sep).join("/"), path] as const)
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  const digest = createHash("sha256");
  for (const [name, path] of named) {
    digest.update(`${name}\n${createHash("sha256").update(readFileSync(path)).digest("hex")}\n`);
  }
  return digest.digest("hex");
}

/** Writes build.json beside the built app: its source hash, and the build id the app and the server compare. */
function buildStamp(hash: string): Plugin {
  return {
    name: "shed-build-stamp",
    apply: "build",
    closeBundle() {
      const stamp = { source_hash: hash, build: hash.slice(0, 12) };
      writeFileSync(join(OUT, "build.json"), `${JSON.stringify(stamp)}\n`);
    },
  };
}

/** The dev server's way to the running dashboard. The dashboard answers saves from its own Origin only, so the
 * dev page's Origin is rewritten to it, and any other Origin is passed on for the dashboard to refuse. */
function toDashboard(): ProxyOptions {
  return {
    target: `http://127.0.0.1:${DASHBOARD.split(":")[1]}`,
    headers: { host: DASHBOARD },
    xfwd: false,
    configure(proxy) {
      proxy.on("proxyReq", (proxyReq, req: IncomingMessage) => {
        if (req.headers.origin && req.headers.origin === `http://${req.headers.host}`) {
          proxyReq.setHeader("Origin", `http://${DASHBOARD}`);
        }
      });
    },
  };
}

export default defineConfig(({ command }) => {
  const hash = command === "build" ? sourceHash() : "dev";
  return {
    root: join(ROOT, "web"),
    base: command === "build" ? "/static/app/" : "/",
    plugins: [react(), tailwindcss(), buildStamp(hash)],
    resolve: { alias: { "@": join(ROOT, "web", "src") } },
    define: { __BUILD__: JSON.stringify(hash.slice(0, 12)) },
    build: { outDir: OUT, emptyOutDir: true, assetsDir: "assets" },
    server: {
      proxy: {
        "/api": toDashboard(),
        "/health": toDashboard(),
        "/favicon.svg": toDashboard(),
        "/static/inter.woff2": toDashboard(),
      },
    },
  };
});
