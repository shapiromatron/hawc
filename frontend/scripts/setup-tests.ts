import {GlobalRegistrator} from "@happy-dom/global-registrator";
import {plugin} from "bun";

import {plugins} from "./plugins";

GlobalRegistrator.register();
for (const p of plugins) {
    plugin(p);
}
