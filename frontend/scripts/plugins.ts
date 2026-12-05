import type {BunPlugin} from "bun";

// Bundles split into lazily loaded chunks can't rely on a static stylesheet link, so every
// imported CSS file is converted into a module that injects its own <style> tag when evaluated.
export const injectCss: BunPlugin = {
    name: "inject-css",
    setup(build) {
        build.onLoad({filter: /\.css$/}, async ({path}) => {
            const css = await Bun.file(path).text();
            return {
                loader: "js",
                contents: `const style = document.createElement("style");
style.textContent = ${JSON.stringify(css)};
document.head.append(style);`,
            };
        });
    },
};

// Bun parses decorators in .js/.jsx files using the standard (TC39) semantics, but our code (mobx
// `@observable`, `@action.bound`, and mobx-react `@inject`) uses the legacy `experimentalDecorators`
// semantics from tsconfig.json. Bun only applies the legacy semantics to TypeScript loaders, so
// load our own source files with the `tsx` loader.
export const legacyDecorators: BunPlugin = {
    name: "legacy-decorators",
    setup(build) {
        build.onLoad({filter: /^(?!.*[\\/]node_modules[\\/]).*\.jsx?$/}, async ({path}) => ({
            loader: "tsx",
            contents: await Bun.file(path).text(),
        }));
    },
};

export const plugins = [legacyDecorators, injectCss];
