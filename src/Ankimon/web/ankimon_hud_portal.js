// web/ankimon_hud_portal.js
(function initAnkimonHUD() {
  try {
    if (window.__ankimonHud) return;

    // @font-face doesn't work in a shadow root, so the page holds the font. Its
    // own name keeps it away from cards that use Outfit themselves.
    const source = document.currentScript?.src;
    if (source) {
      for (const [name, weight] of [["medium", "500"], ["bold", "700"]]) {
        const url = new URL(`fonts/outfit-latin-${name}.ttf`, source);
        document.fonts.add(
          new FontFace("Ankimon Outfit", `url("${url}")`, { weight, display: "swap" }));
      }
    }

    document.getElementById("ankimon-hud-host")?.remove();
    const host = document.createElement("div");
    host.id = "ankimon-hud-host";
    // Append outside the card so that its layout can't move the HUD
    (document.documentElement || document.body).appendChild(host);

    // Closed shadow root = max isolation
    const root = host.attachShadow({ mode: "closed" });
    const baseStyle = document.createElement("style");
    baseStyle.textContent = `
      :host { all: initial !important; }
      /* Clicks go through the HUD to the card. */
      #hud-root {
        all: initial !important;
        display: block !important;
        position: relative !important;
        pointer-events: none !important;
      }
      *, *::before, *::after {
        box-sizing: border-box !important;
        animation: none !important;
        transition: none !important;
      }
      #hud-root > #ankimon-hud.ankimon-avoid-bottom {
        padding-bottom: max(6px, var(--ankimon-hud-avoid-bottom, 0px));
      }
      #hud-root > #ankimon-hud.ankimon-avoid-right {
        padding-right: max(6px, var(--ankimon-hud-avoid-right, 0px));
      }
    `;
    const hudStyle = document.createElement("style");
    const hudRoot = document.createElement("div");
    hudRoot.id = "hud-root";
    root.append(baseStyle, hudStyle, hudRoot);

    // The HP that your Pokémon and the wild one just lost or gained: ["-30", "+12"].
    let changes = [[], []];
    const tooClose = (a, b) =>
      a.left < b.right + 5 && b.left < a.right + 5 && a.top < b.bottom && b.top < a.bottom;
    // Shows them beside the HP numbers. For each Pokémon, returns whether the HUD shows
    // it, whether there was room for its changes, and the center of its HP number.
    const showChanges = () => [".player", ".wild"].map((name, i) => {
      const side = host.isConnected && hudRoot.querySelector(`${name} :is(.stats, .sprite)`);
      const hp = side && hudRoot.querySelector(`${name} .value`);
      if (!hp) return [Boolean(side), false, null];
      hp.querySelector(".change")?.remove();
      const box = document.createElement("span");
      box.className = "change";
      for (const amount of changes[i]) {
        const part = document.createElement("i");
        part.className = amount.startsWith("+") ? "up" : "down";
        part.textContent = amount;
        box.append(part);
      }
      const { left, right } = hp.getBoundingClientRect();
      hp.append(box);
      const place = box.getBoundingClientRect();
      const fits = place.left >= 0 && place.right <= innerWidth
        && ![...hudRoot.querySelectorAll(`${name} .name-line > *, .sprite`)]
          .some((part) => tooClose(place, part.getBoundingClientRect()));
      if (!fits || !changes[i].length) box.remove();
      return [true, fits, (left + right) / 2];
    });

    // The card's own color, or undefined if it is see-through. A gradient or a
    // picture is not a color.
    const cardColor = () => [document.body, document.documentElement]
      .map((el) => getComputedStyle(el).backgroundColor)
      .find((color) => /^rgb\(\d+, \d+, \d+\)$/.test(color));
    let themeIsDark = false;
    // A note type or an add-on can have dark cards in light mode, or the reverse.
    const matchCard = () => {
      const hud = hudRoot.firstElementChild;
      if (!hud) return;
      const color = cardColor();
      const [r, g, b] = (color || "").match(/\d+/g)?.map(Number) || [];
      // The same formula as Qt's qGray, which the battle messages use.
      const dark = color ? (r * 11 + g * 16 + b * 5) / 32 < 128 : themeIsDark;
      hud.classList.toggle("night_mode", dark);
      hud.style.setProperty("--card",
        color || (dark ? "rgba(44, 44, 44, 0.75)" : "rgba(255, 255, 255, 0.75)"));
    };
    // Avoid third-party floating buttons (e.g. AnkiHub AI chatbot / resource stack)
    // anchored in the bottom-right corner of the viewport.
    const OVERLAY_GAP = 8;
    const OVERLAY_CORNER_MAX_OFFSET = 120;
    const OVERLAY_MIN_SIZE = 14;
    const OVERLAY_MAX_WIDTH = 280;
    const OVERLAY_MAX_HEIGHT = 220;
    const OVERLAY_STACK_MAX_WIDTH = 120;
    const OVERLAY_STACK_MAX_HEIGHT = 360;
    const OVERLAY_BOTTOM_LIFT_MAX_HEIGHT = 72;
    const OVERLAY_NARROW_STRIP_WIDTH = 24;
    const OVERLAY_MAX_VIEWPORT_SHARE = 0.45;
    const SKIP_OVERLAY_TAGS = new Set([
      "HEAD", "SCRIPT", "STYLE", "META", "LINK", "TITLE", "NOSCRIPT", "TEMPLATE"
    ]);
    const PAINTED_TAGS = new Set([
      "BUTTON", "IMG", "SVG", "svg", "CANVAS", "IFRAME", "VIDEO", "INPUT", "SELECT"
    ]);
    const OVERLAY_OBSERVE_OPTIONS = {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["style", "class", "hidden"],
    };
    const OVERLAY_TRANSITIONS = new Set([
      "opacity", "visibility", "transform", "translate", "scale",
      "top", "right", "bottom", "left", "width", "height",
    ]);
    let lastAvoidBottom = -1;
    let lastAvoidRight = -1;
    let lastAvoidBottomActive = null;
    let lastAvoidRightActive = null;
    let avoidRaf = 0;
    let avoidTimer = 0;
    const watchedRoots = new WeakSet();
    let overlayObserver = null;

    const hasVisibleColor = (color) =>
      Boolean(color && color !== "transparent" && !/rgba?\([^)]*,\s*0(?:\.0+)?\s*\)$/.test(color));

    const isVisuallyPainted = (el, style) => {
      if (PAINTED_TAGS.has(el.tagName)) return true;
      if (hasVisibleColor(style.backgroundColor)) return true;
      if (style.backgroundImage !== "none" || style.boxShadow !== "none") return true;
      if (style.backdropFilter && style.backdropFilter !== "none") return true;
      return (
        (parseFloat(style.borderTopWidth) > 0 && style.borderTopStyle !== "none" && hasVisibleColor(style.borderTopColor)) ||
        (parseFloat(style.borderRightWidth) > 0 && style.borderRightStyle !== "none" && hasVisibleColor(style.borderRightColor)) ||
        (parseFloat(style.borderBottomWidth) > 0 && style.borderBottomStyle !== "none" && hasVisibleColor(style.borderBottomColor)) ||
        (parseFloat(style.borderLeftWidth) > 0 && style.borderLeftStyle !== "none" && hasVisibleColor(style.borderLeftColor))
      );
    };

    const isCornerOverlayRect = (rect, maxWidth, maxHeight, maxStackHeight) => (
      rect.width >= OVERLAY_MIN_SIZE &&
      rect.height >= OVERLAY_MIN_SIZE &&
      rect.width <= maxWidth &&
      (rect.height <= maxHeight || (rect.width <= OVERLAY_STACK_MAX_WIDTH && rect.height <= maxStackHeight)) &&
      rect.right > innerWidth * 0.5 &&
      rect.bottom > innerHeight * 0.5 &&
      rect.left < innerWidth &&
      rect.top < innerHeight &&
      innerWidth - rect.right <= OVERLAY_CORNER_MAX_OFFSET &&
      innerHeight - rect.bottom <= OVERLAY_CORNER_MAX_OFFSET
    );

    const clampVisibleRect = (rect) => {
      const left = Math.max(0, rect.left);
      const top = Math.max(0, rect.top);
      const right = Math.min(innerWidth, rect.right);
      const bottom = Math.min(innerHeight, rect.bottom);
      if (right <= left || bottom <= top) return null;
      return { left, top, right, bottom, width: right - left, height: bottom - top };
    };

    const isOnlyHostMutation = (records) =>
      records.length > 0 && records.every((r) => r.target === host || host.contains(r.target));

    const scheduleAvoidUpdate = () => {
      if (avoidTimer || avoidRaf) return;
      avoidTimer = setTimeout(() => {
        avoidTimer = 0;
        avoidRaf = requestAnimationFrame(() => {
          avoidRaf = 0;
          applyAvoidance(false);
        });
      }, 100);
    };

    const onTransitionEnd = (e) => {
      if (OVERLAY_TRANSITIONS.has(e.propertyName)) scheduleAvoidUpdate();
    };

    const ensureOverlayObserver = () => {
      if (overlayObserver) return overlayObserver;
      overlayObserver = new MutationObserver((records) => {
        if (!isOnlyHostMutation(records)) scheduleAvoidUpdate();
      });
      return overlayObserver;
    };

    const watchRoot = (rootNode) => {
      if (!rootNode || watchedRoots.has(rootNode)) return;
      watchedRoots.add(rootNode);
      ensureOverlayObserver().observe(rootNode, OVERLAY_OBSERVE_OPTIONS);
      rootNode.addEventListener("transitionend", onTransitionEnd, { capture: true, passive: true });
      rootNode.addEventListener("animationend", scheduleAvoidUpdate, { capture: true, passive: true });
    };

    // Union the visible, painted descendants of a transparent fixed container
    // (such as AnkiHub's button wrapper) so off-screen slid buttons are excluded
    // and multi-button stacks are classified as one group instead of per button.
    const collectPaintedUnion = (container) => {
      const stack = [];
      if (container.shadowRoot) {
        watchRoot(container.shadowRoot);
        for (const child of container.shadowRoot.children) stack.push(child);
      }
      for (const child of container.children) stack.push(child);
      let left = Infinity;
      let top = Infinity;
      let right = -Infinity;
      let bottom = -Infinity;
      while (stack.length) {
        const el = stack.pop();
        if (el === host || el.id === "ankimon-hud-host") continue;
        if (SKIP_OVERLAY_TAGS.has(el.tagName)) continue;
        if (el.shadowRoot) watchRoot(el.shadowRoot);
        const style = getComputedStyle(el);
        if (style.display === "none" || parseFloat(style.opacity) <= 0.01) continue;
        const hidden = style.visibility === "hidden" || style.visibility === "collapse";
        if (!hidden && style.pointerEvents !== "none" && isVisuallyPainted(el, style)) {
          const rect = clampVisibleRect(el.getBoundingClientRect());
          if (rect && rect.width >= 4 && rect.height >= 4) {
            left = Math.min(left, rect.left);
            top = Math.min(top, rect.top);
            right = Math.max(right, rect.right);
            bottom = Math.max(bottom, rect.bottom);
          }
          if (el.tagName === "SVG" || el.tagName === "svg") continue;
        }
        if (el.tagName === "SVG" || el.tagName === "svg") continue;
        if (el.shadowRoot) {
          for (const child of el.shadowRoot.children) stack.push(child);
        }
        for (const child of el.children) stack.push(child);
      }
      if (!Number.isFinite(left)) return null;
      return { left, top, right, bottom, width: right - left, height: bottom - top };
    };

    const computeAvoidance = () => {
      const rootEl = document.documentElement;
      if (!rootEl || innerWidth <= 0 || innerHeight <= 0) {
        return { bottom: 0, right: 0, rects: [] };
      }
      const maxWidth = Math.min(OVERLAY_MAX_WIDTH, innerWidth * OVERLAY_MAX_VIEWPORT_SHARE);
      const maxHeight = Math.min(OVERLAY_MAX_HEIGHT, innerHeight * OVERLAY_MAX_VIEWPORT_SHARE);
      const maxStackHeight = Math.min(OVERLAY_STACK_MAX_HEIGHT, innerHeight * 0.85);
      const maxLift = Math.max(0, Math.floor(innerHeight * OVERLAY_MAX_VIEWPORT_SHARE));
      const maxRight = Math.max(0, Math.floor(innerWidth * OVERLAY_MAX_VIEWPORT_SHARE));
      const stack = [];
      for (const child of rootEl.children) stack.push([child, false]);
      let avoidBottom = 0;
      let avoidRight = 0;
      const rects = [];

      const recordOverlay = (rect) => {
        if (!isCornerOverlayRect(rect, maxWidth, maxHeight, maxStackHeight)) return false;
        const liftNeeded = Math.ceil(innerHeight - rect.top + OVERLAY_GAP);
        const rightNeeded = Math.ceil(innerWidth - rect.left + OVERLAY_GAP);
        const useRight = (
          rect.width <= OVERLAY_NARROW_STRIP_WIDTH ||
          (rect.height > OVERLAY_BOTTOM_LIFT_MAX_HEIGHT && rect.height > rect.width) ||
          liftNeeded > maxLift
        );
        if (useRight) {
          avoidRight = Math.max(avoidRight, Math.min(rightNeeded, maxRight));
        } else {
          avoidBottom = Math.max(avoidBottom, Math.min(liftNeeded, maxLift));
        }
        rects.push({
          left: rect.left - OVERLAY_GAP,
          top: rect.top - OVERLAY_GAP,
          right: rect.right,
          bottom: rect.bottom,
          width: rect.right - rect.left + OVERLAY_GAP,
          height: rect.bottom - rect.top + OVERLAY_GAP,
        });
        return true;
      };

      while (stack.length) {
        const [el, inTransparentFixed] = stack.pop();
        if (el === host || el.id === "ankimon-hud-host") continue;
        if (SKIP_OVERLAY_TAGS.has(el.tagName)) continue;
        if (el.shadowRoot) watchRoot(el.shadowRoot);
        const style = getComputedStyle(el);
        if (style.display === "none" || parseFloat(style.opacity) <= 0.01) continue;
        const pos = style.position;
        const hidden = style.visibility === "hidden" || style.visibility === "collapse";
        const isCandidate = pos === "fixed" || inTransparentFixed;

        if (isCandidate && style.pointerEvents !== "none") {
          const painted = isVisuallyPainted(el, style);
          if (painted) {
            if (!hidden) {
              const rect = clampVisibleRect(el.getBoundingClientRect());
              if (rect) recordOverlay(rect);
            }
            continue;
          }
          const union = collectPaintedUnion(el);
          if (union && recordOverlay(union)) continue;
        }

        if (el.tagName === "SVG" || el.tagName === "svg") continue;
        const passTransparentFixed = inTransparentFixed || pos === "fixed";
        if (el.shadowRoot) {
          for (const child of el.shadowRoot.children) stack.push([child, passTransparentFixed]);
        }
        for (const child of el.children) stack.push([child, passTransparentFixed]);
      }
      return { bottom: avoidBottom, right: avoidRight, rects };
    };

    const applyAvoidance = (force = false) => {
      const hud = hudRoot.firstElementChild;
      if (!hud) return;
      const isFixed = getComputedStyle(hud).position === "fixed";
      const { bottom, right } = isFixed ? computeAvoidance() : { bottom: 0, right: 0 };
      const bottomActive = isFixed && bottom > 0;
      const rightActive = isFixed && right > 0;
      if (
        !force &&
        bottom === lastAvoidBottom &&
        right === lastAvoidRight &&
        bottomActive === lastAvoidBottomActive &&
        rightActive === lastAvoidRightActive
      ) {
        return;
      }
      lastAvoidBottom = bottom;
      lastAvoidRight = right;
      lastAvoidBottomActive = bottomActive;
      lastAvoidRightActive = rightActive;
      hud.style.setProperty("--ankimon-hud-avoid-bottom", `${bottom}px`);
      hud.style.setProperty("--ankimon-hud-avoid-right", `${right}px`);
      hud.classList.toggle("ankimon-avoid-bottom", bottomActive);
      hud.classList.toggle("ankimon-avoid-right", rightActive);
    };

    let watching = false;

    // Public API used by Python to render/update HUD content
    window.__ankimonHud = {
      // Where a centered battle log fits without covering a part of the HUD:
      // [distance from the bottom of the card, height that is free there]. This is
      // the lowest place that is high enough, or else the highest one.
      battleLogPlace: (width, height) => {
        const left = (innerWidth - width) / 2;
        const range = document.createRange();
        const overlays = computeAvoidance().rects;
        const parts = [...hudRoot.querySelectorAll(".stats, .types, .status, .boost, .sprite, .xp, .Ankimon")]
          .map((part) => {
            if (!part.matches(".Ankimon")) return part.getBoundingClientRect();
            // A line of plain text is as wide as the card, so measure its words.
            range.selectNodeContents(part);
            return range.getBoundingClientRect();
          })
          .concat(overlays)
          .filter((r) => r.width && r.height && r.right > left && r.left < innerWidth - left)
          .sort((a, b) => b.bottom - a.bottom);
        let best = [0, 0];
        let bottom = innerHeight;
        for (const part of [...parts, { top: 0, bottom: 0 }]) {
          const room = bottom - part.bottom;
          if (room > best[1]) best = [innerHeight - bottom, room];
          if (room >= height) break;
          bottom = Math.min(bottom, part.top);
        }
        return best;
      },
      update: (html, css) => {
        try {
          hudStyle.textContent = css || "";
          hudRoot.innerHTML = html || "";
          themeIsDark = Boolean(hudRoot.firstElementChild?.matches(".night_mode"));
          matchCard();
          applyAvoidance(true);
          showChanges();
          // The glint on a name in foil goes on where it was before this card.
          for (const name of hudRoot.querySelectorAll(".foil")) {
            for (const glint of name.getAnimations()) glint.startTime = 0;
          }
          if (!watching && document.body) {
            // Anki sets the class of <body> for each card.
            watching = true;
            new MutationObserver(matchCard)
              .observe(document.body, { attributeFilter: ["class", "style"] });
            ensureOverlayObserver().observe(document.documentElement, OVERLAY_OBSERVE_OPTIONS);
            window.addEventListener("resize", scheduleAvoidUpdate, { passive: true });
            document.addEventListener("transitionend", onTransitionEnd, { capture: true, passive: true });
            document.addEventListener("animationend", scheduleAvoidUpdate, { capture: true, passive: true });
          }
        } catch (e) {
          try { console.error("Ankimon HUD update failed:", e); } catch (_) {}
        }
      },
      cardColor,
      hpChanges: (mine, wild) => {
        changes = [mine, wild];
        return showChanges();
      },
      clear: () => {
        try {
          lastAvoidBottom = -1;
          lastAvoidRight = -1;
          lastAvoidBottomActive = null;
          lastAvoidRightActive = null;
          hudRoot.textContent = "";
        } catch (_) {}
      }
    };
  } catch (e) {
    try { console.error("Ankimon HUD init failed:", e); } catch (_) {}
  }
})();
