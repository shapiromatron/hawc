/*
Development server for frontend code; replaces the Vite dev server for django-vite.

Entrypoints are bundled in memory (nothing is written to disk) and served at the URLs which
django-vite expects in dev mode. When a source file changes the code is rebuilt on the next
request and connected browsers are told to reload the page.
*/

import {watch} from "node:fs";
import path from "node:path";

import {plugins} from "./plugins";

const root = path.resolve(import.meta.dir, "..");
const prefix = "/static/bundles/";
const clientPath = `${prefix}@vite/client`;
const cors = {"Access-Control-Allow-Origin": "*"};
const js = {...cors, "Content-Type": "text/javascript"};

// django-vite loads this script in dev mode; reload the page whenever the server says so
const client = `new WebSocket("ws://" + new URL(import.meta.url).host + "/__reload").onmessage = () => location.reload();`;

type Files = Map<string, string>;

let files: Files = new Map();
let building: Promise<Files> | null = null;
let dirty = true;

const build = async (): Promise<Files> => {
    const result = await Bun.build({
        root,
        entrypoints: [path.resolve(root, "index.js")],
        naming: {entry: "[dir]/[name].js", chunk: "chunks/[name]-[hash].js"},
        splitting: true,
        sourcemap: "inline",
        plugins,
    });
    if (!result.success) {
        throw new Error(result.logs.join("\n"));
    }
    const next: Files = new Map();
    for (const output of result.outputs) {
        next.set(path.posix.normalize(output.path), await output.text());
    }
    return next;
};

const getFiles = async (): Promise<Files> => {
    if (dirty || files.size === 0) {
        dirty = false;
        building ??= build()
            .then(next => (files = next))
            .finally(() => (building = null));
    }
    return building ?? files;
};

const server = Bun.serve({
    port: Number(process.env.PORT ?? 8050),
    hostname: "0.0.0.0",
    async fetch(req, srv) {
        const {pathname} = new URL(req.url);
        if (pathname === "/__reload") {
            return srv.upgrade(req) ? undefined : new Response("Upgrade required", {status: 426});
        }
        if (pathname === clientPath) {
            return new Response(client, {headers: js});
        }
        if (pathname.startsWith(prefix)) {
            try {
                const current = await getFiles();
                const content = current.get(path.posix.normalize(pathname.slice(prefix.length)));
                if (content !== undefined) {
                    return new Response(content, {headers: js});
                }
            } catch (error) {
                dirty = true;
                console.error(String(error));
                return new Response(String(error), {status: 500, headers: cors});
            }
        }
        return new Response("Not found", {status: 404, headers: cors});
    },
    websocket: {
        open: ws => {
            ws.subscribe("reload");
        },
        message: () => {},
    },
});

const ignored = /^(node_modules|scripts|tests)(\/|$)/;
watch(root, {recursive: true}, (_event, filename) => {
    if (filename && !ignored.test(filename)) {
        dirty = true;
        server.publish("reload", "reload");
    }
});

console.log(`Dev server running: ${server.url}`);
console.log(`View example: ${server.url}static/bundles/index.js`);
