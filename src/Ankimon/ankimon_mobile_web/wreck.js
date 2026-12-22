// The burst of a rare entrance blows the page apart, and the page slowly repairs itself.
// Each entrance takes the next way to do it: glass, shock wave, pixels, and around again.
//
// Every way has the same three parts. charge(hit, ms) runs while the light gathers and
// blast(hit) at the burst. clear() makes the page whole at once, at any moment.
const Wreck = (() => {
    'use strict';

    const WAYS = [Glass, Shockwave, Pixels];
    let way = Glass;

    const clear = () => way.clear();

    function charge(hit, ms) {
        clear();
        way = WAYS[hit.turn % WAYS.length];
        way.charge(hit, ms);
    }

    const blast = hit => way.blast(hit);

    return {charge, blast, clear};
})();
