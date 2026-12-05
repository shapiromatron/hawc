import {render, screen, waitFor} from "@testing-library/react";
import React from "react";
import {describe, expect, it, vi} from "vitest";

import Wordcloud from "../../../lit/ReferenceTreeBrowse/Wordcloud";

// jQuery is a runtime global (not a dependency); stub the few methods used
vi.hoisted(() => {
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
    window.$ = arg => wrap(typeof arg === "string" ? document.createElement("div") : arg);
});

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
