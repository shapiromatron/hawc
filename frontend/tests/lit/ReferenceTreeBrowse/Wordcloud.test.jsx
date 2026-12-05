import {describe, expect, it} from "bun:test";

import {render, screen, waitFor} from "@testing-library/react";
import React from "react";

// jQuery is a runtime global (not a dependency); stub the few methods used
{
    const wrap = el => ({
        get: () => el,
        width: () => 500,
        empty() {
            el.replaceChildren();
            return this;
        },
        append(child) {
            el.append(child.get ? child.get(0) : child);
            return this;
        },
    });
    window.$.impl = arg => wrap(typeof arg === "string" ? document.createElement("div") : arg);
}

// happy-dom doesn't implement canvas; d3-cloud only needs text metrics and pixel data, so each
// word is "drawn" as a filled block in the center of the requested region
const noop = () => {};
HTMLCanvasElement.prototype.getContext = function () {
    return {
        measureText: text => ({width: text.length * 8}),
        getImageData: (x, y, w, h) => {
            const data = new Uint8ClampedArray(w * h * 4);
            for (let j = Math.floor(h / 4); j < Math.ceil((3 * h) / 4); j++) {
                for (let i = Math.floor(w / 4); i < Math.ceil((3 * w) / 4); i++) {
                    data[(j * w + i) * 4 + 3] = 255;
                }
            }
            return {data};
        },
        clearRect: noop,
        fillText: noop,
        strokeText: noop,
        fillRect: noop,
        save: noop,
        restore: noop,
        translate: noop,
        rotate: noop,
        scale: noop,
        setTransform: noop,
    };
};

// import after stubbing; the `$` module is evaluated on first import
const {default: Wordcloud} = await import("../../../lit/ReferenceTreeBrowse/Wordcloud");

const makeRefs = titles => titles.map(title => ({data: {title}}));

describe("Wordcloud", function () {
    it("requires a minimum number of references", function () {
        render(<Wordcloud references={makeRefs(["only one"])} />);
        expect(screen.getByText(/requires at least 2 references/)).toBeTruthy();
    });

    it("renders frequent words into a centered svg", async function () {
        const {container} = render(
            <Wordcloud
                references={makeRefs([
                    "Mercury exposure and neurodevelopment",
                    "Mercury exposure in children",
                    "Mercury",
                ])}
            />
        );

        await waitFor(() => expect(container.querySelector("svg")).not.toBeNull());
        const svg = container.querySelector("svg"),
            words = [...svg.querySelectorAll("text")].map(el => el.textContent);

        expect(svg.getAttribute("viewBox")).toBe("-250,-100,500,200");
        expect(words.sort()).toEqual(["children", "exposure", "mercury", "neurodevelopment"]);
    });
});
