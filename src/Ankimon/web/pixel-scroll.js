// The pixel scroll bar: a thin track with a Poké Ball to drag, on every element
// with the `px-scroll` class. It is drawn here because a browser stretches the
// handle of its own bar, and Firefox can't style that bar at all. The wheel, touch
// and the keyboard scroll as usual. Colors and the ball are in pixel-ui.css.

(function () {
    'use strict';

    const BALL = 20;

    function attach(scroller) {
        const bar = document.createElement('div');
        bar.className = 'scroll-bar';
        bar.setAttribute('aria-hidden', 'true');
        const ball = bar.appendChild(document.createElement('i'));
        scroller.after(bar);  // Beside it, so that the bar doesn't scroll along.

        const range = () => scroller.scrollHeight - scroller.clientHeight;
        const track = () => scroller.clientHeight - BALL;

        function draw() {
            const scrolls = range() > 1 && track() > BALL;
            bar.hidden = !scrolls;
            scroller.classList.toggle('scrolls', scrolls);  // Lets the page make room.
            if (!scrolls) return;
            bar.style.top = scroller.offsetTop + 'px';
            bar.style.left = scroller.offsetLeft + scroller.offsetWidth - BALL + 'px';
            bar.style.height = scroller.clientHeight + 'px';
            ball.style.transform = `translateY(${Math.round(scroller.scrollTop / range() * track())}px)`;
        }

        let frame = 0;
        const redraw = () => {
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(draw);
        };
        scroller.addEventListener('scroll', draw, {passive: true});
        new ResizeObserver(redraw).observe(scroller);
        new MutationObserver(redraw).observe(scroller, {subtree: true, childList: true, characterData: true, attributes: true});

        // Drag the ball, or press the track to bring the ball there.
        let grip = 0;
        const follow = (event) => {
            const top = event.clientY - bar.getBoundingClientRect().top - grip;
            scroller.scrollTop = top / track() * range();
        };
        bar.addEventListener('pointerdown', (event) => {
            if (event.button !== 0) return;
            event.preventDefault();  // Keeps the focus and selects no text.
            bar.setPointerCapture(event.pointerId);
            grip = event.target === ball ? event.clientY - ball.getBoundingClientRect().top : BALL / 2;
            follow(event);
            bar.addEventListener('pointermove', follow);
        });
        for (const type of ['pointerup', 'pointercancel']) {
            bar.addEventListener(type, () => bar.removeEventListener('pointermove', follow));
        }
        draw();
    }

    document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('.px-scroll').forEach(attach));
})();
