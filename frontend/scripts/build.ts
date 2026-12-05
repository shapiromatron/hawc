/*
Build the frontend and a manifest for serving compiled JS content in production.

Output files include a content hash in the filename so browsers cache the JS appropriately, but
update if the content changes.

The manifest maps the logical filename of an entrypoint to the hashed filename that actually exists
after the build. It uses the Vite manifest format, which is read by django-vite:
https://github.com/MrBin99/django-vite/blob/master/django_vite/core/asset_loader.py
*/

import fs from "node:fs";
import path from "node:path";

import {plugins} from "./plugins";

const root = path.resolve(import.meta.dir, "..");
const outdir = path.resolve(root, "../hawc/static/bundles");

// create the outdir if it doesn't exist, and then delete all existing files in that path
fs.mkdirSync(outdir, {recursive: true});
for (const entry of fs.readdirSync(outdir)) {
    if (entry !== ".gitkeep") {
        fs.rmSync(path.join(outdir, entry), {recursive: true, force: true});
    }
}

const result = await Bun.build({
    root,
    entrypoints: [path.resolve(root, "index.js")],
    outdir,
    naming: {entry: "[dir]/[name]-[hash].js", chunk: "chunks/[name]-[hash].js"},
    splitting: true,
    minify: true,
    // libraries (react, mobx, ...) include slow development-only code unless this is "production"
    define: {"process.env.NODE_ENV": '"production"'},
    plugins,
});

if (!result.success) {
    console.error("Build failed:", result.logs);
    process.exit(1);
}

interface ManifestEntry {
    file: string;
    isEntry: boolean;
}

const manifest: Record<string, ManifestEntry> = {};
for (const output of result.outputs) {
    if (output.kind === "entry-point") {
        const file = path.relative(outdir, output.path);
        manifest[file.replace(`-${output.hash}`, "")] = {file, isEntry: true};
    }
}
await Bun.write(path.join(outdir, "manifest.json"), JSON.stringify(manifest, null, 2));
console.log(`Built ${result.outputs.length} files to ${outdir}`);
