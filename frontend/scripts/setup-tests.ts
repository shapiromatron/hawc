import {GlobalRegistrator} from "@happy-dom/global-registrator";
import {plugin} from "bun";

import {plugins} from "./plugins";

GlobalRegistrator.register();

// jQuery is a page global in the browser and modules capture it when first imported. Bun shares
// loaded modules between test files, so define one stable `$` here that tests configure
// (via `$.impl`) instead of replacing it.
const jquery: any = function (...args: any[]) {
    return jquery.impl(...args);
};
jquery.impl = () => {
    throw new Error("$ is not implemented for this test; set `$.impl`");
};
jquery.fn = {};
(globalThis as any).$ = jquery;

// load plugins
for (const p of plugins) {
    plugin(p);
}
