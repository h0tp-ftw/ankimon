// The burst of a rare entrance blows the page apart, and the page slowly repairs itself.
// Each entrance takes the next way to do it: glass, shock wave, pixels, then the ways of
// its own kind, and around again. wreck-3d.js explains how to add one.
//
// Every way has the same three parts. charge(hit, ms) runs while the light gathers and
// blast(hit) at the burst. clear() makes the page whole at once, at any moment.
const Wreck = (() => {
    'use strict';

    const ways = {all: [Glass, Shockwave, Pixels], Legendary: [], Shiny: [], Mythical: []};
    let way = null;

    const clear = () => way?.clear();

    // The kinds have lists of different lengths, so the turn alone could repeat a way.
    function next({turn, kind}) {
        const mine = [...ways.all, ...(ways[kind] || [])];
        const at = turn % mine.length;
        return mine[at] === way ? mine[(at + 1) % mine.length] : mine[at];
    }

    function charge(hit, ms) {
        clear();
        way = next(hit);
        way.charge(hit, ms);
    }

    const blast = hit => way.blast(hit);

    return {charge, blast, clear, ways};
})();
