import type { Configuration } from "electron-builder";

/** Where mise has installed a program. */
function home(name: string): string {
  const folder = process.env[`${name}_HOME`];
  if (!folder) throw new Error("Package the app with `just desktop-package`, which knows where its programs are");
  return folder;
}

/** Packs the app for Macs with Apple Silicon. */
export default {
  appId: "com.datenstrecke.desktop",
  productName: "datenstrecke",
  copyright: "An Hoang and contributors, Apache-2.0",
  artifactName: "${productName}-${version}-${arch}.${ext}",
  directories: { output: "dist/package" },
  files: ["dist/main", "dist/preload", "dist/renderer", "package.json"],
  npmRebuild: false,

  extraResources: [
    { from: "resources/Caddyfile", to: "Caddyfile" },
    { from: home("CADDY"), to: "caddy" },
    { from: home("TEMPORAL"), to: "temporal" },
    { from: home("UV"), to: "uv", filter: ["uv"] },
    {
      from: home("POSTGRES"),
      to: "postgres",
      // Without what only compilers and readers of the manual need.
      filter: [
        "bin/{initdb,pg_isready,postgres}",
        "lib/**/*",
        "share/**/*",
        "!lib/{cmake,pkgconfig,icu}/**",
        "!lib/terminfo", // a link into the next folder
        "!share/{doc,info,man,terminfo}/**",
        "!**/*.a",
      ],
    },
    {
      // The server, as the Dockerfile copies it.
      from: "../..",
      to: "server",
      filter: [
        "README.md",
        "manage.py",
        "pyproject.toml",
        "uv.lock",
        "config/**/*",
        "datenstrecke/**/*",
        "examples/**/*",
        "static/**/*",
        "!examples/*/data/**",
        "!datenstrecke/**/tests/**",
        "!static/**/*.map",
        "!**/__pycache__/**",
        "!**/.DS_Store",
      ],
    },
  ],

  mac: {
    category: "public.app-category.developer-tools",
    icon: "resources/icon.png",
    target: [{ target: "dmg", arch: "arm64" }],
    // Signed for this computer only. Others need a certificate of Apple, the hardened runtime and a notarization.
    identity: "-",
    hardenedRuntime: false,
    gatekeeperAssess: false,
  },
} satisfies Configuration;
