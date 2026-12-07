import {describe, expect, it} from "bun:test";

import {createCanvas} from "@napi-rs/canvas";
import {render, screen, waitFor} from "@testing-library/react";
import React from "react";

import Wordcloud from "@/lit/ReferenceTreeBrowse/Wordcloud";

// happy-dom doesn't perform layout
Object.defineProperty(HTMLElement.prototype, "clientWidth", {get: () => 500});

// happy-dom doesn't implement canvas; back it with @napi-rs/canvas,
// which d3-cloud needs for text metrics and pixel data
HTMLCanvasElement.prototype.getContext = function () {
    const canvas = createCanvas(1, 1);
    for (const prop of ["width", "height"]) {
        Object.defineProperty(this, prop, {
            get: () => canvas[prop],
            set: value => (canvas[prop] = value),
        });
    }
    return canvas.getContext("2d");
};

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
