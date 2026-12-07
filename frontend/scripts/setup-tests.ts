import {GlobalRegistrator} from "@happy-dom/global-registrator";
import {plugin} from "bun";

import {plugins} from "./plugins";

GlobalRegistrator.register();

// tell React it is running in a test environment so `act(...)` works without warnings
// https://react.dev/reference/react/act
(globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;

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
