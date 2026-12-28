// A slider for "how many", from 1 up. The handle follows the mouse between two numbers and
// goes to its number when the player lets go. A plain slider would hold it until halfway
// there, which is far with two or three. With few numbers, each has a mark to click.
//
//     <div id="count">
//         <input class="px-slider" type="range" min="1">
//         <div class="px-marks" aria-hidden="true"></div>
//     </div>
//
// pixelSlider(box, changed) returns show(count, most), which the page calls to draw it.
// `changed` gets each new number that the player picks.
window.pixelSlider = function (box, changed) {
    'use strict';
    const MARKS = 10;  // More would run into each other.
    const PULL = 22;   // A drag of this many pixels toward the next number is enough.

    const slider = box.querySelector('.px-slider');
    const marks = box.querySelector('.px-marks');
    let chosen = 1;
    let drag = null;  // {at, count} where it was grabbed, and if the mouse moved since

    function show(count, most) {
        chosen = Math.min(count, most);
        slider.max = most;
        const handle = drag ? Math.min(Number(slider.value), most) : chosen;
        if (Number(slider.value) !== handle) slider.value = handle;
        slider.setAttribute('aria-valuetext', `${chosen} of ${most}`);
        box.style.setProperty('--level', `${100 * (handle - 1) / Math.max(1, most - 1)}%`);

        marks.hidden = most > MARKS;
        if (marks.hidden) return;
        if (marks.childElementCount !== most) {
            marks.replaceChildren(...Array.from({length: most}, (_, i) => {
                const mark = document.createElement('span');
                mark.textContent = i + 1;
                mark.style.setProperty('--at', i / Math.max(1, most - 1));
                mark.addEventListener('click', () => pick(i + 1));
                return mark;
            }));
        }
        Array.from(marks.children, (mark, i) => {
            mark.classList.toggle('filled', i < chosen);
            mark.classList.toggle('current', i + 1 === chosen);
        });
    }

    function pick(count) {
        const isNew = count !== chosen;
        show(count, Number(slider.max));
        if (isNew) changed(chosen);
    }

    slider.addEventListener('pointerdown', () => {
        drag = {at: chosen, count: chosen, moved: false};
        slider.step = 'any';
    });
    addEventListener('pointermove', () => { if (drag) drag.moved = true; }, true);
    slider.addEventListener('input', () => {
        const at = Number(slider.value);
        if (!drag) return pick(at);  // The keyboard
        if (!drag.moved) Object.assign(drag, {at, count: Math.round(at)});  // A click on the bar
        const pull = Math.min(0.4, PULL * (slider.max - 1) / slider.clientWidth);
        pick(at > drag.at + pull ? Math.max(drag.count, Math.ceil(at - pull))
            : at < drag.at - pull ? Math.min(drag.count, Math.floor(at + pull)) : drag.count);
    });
    function letGo() {
        if (!drag) return;
        drag = null;
        slider.step = 1;
        show(chosen, Number(slider.max));
    }
    // Some browsers set the value once more after this event, so wait for that.
    for (const type of ['pointerup', 'pointercancel']) addEventListener(type, () => setTimeout(letGo), true);
    // The arrow keys go on working after a click on a number.
    marks.addEventListener('mousedown', (event) => event.preventDefault());
    return show;
};
