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
        transition: none !important;
      }
      *:not(:where(#PokeImage > img, #MyPokeImage > img)), *::before, *::after {
        animation: none !important;
      }
      @media (prefers-reduced-motion: reduce) {
        #PokeImage > img, #MyPokeImage > img {
          animation: none !important;
        }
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
    let watching = false;

    // Public API used by Python to render/update HUD content
    window.__ankimonHud = {
      // Where a centered battle log fits without covering a part of the HUD:
      // [distance from the bottom of the card, height that is free there]. This is
      // the lowest place that is high enough, or else the highest one.
      battleLogPlace: (width, height) => {
        const left = (innerWidth - width) / 2;
        const range = document.createRange();
        const parts = [...hudRoot.querySelectorAll(".stats, .types, .status, .boost, .sprite, .xp, .Ankimon")]
          .map((part) => {
            if (!part.matches(".Ankimon")) return part.getBoundingClientRect();
            // A line of plain text is as wide as the card, so measure its words.
            range.selectNodeContents(part);
            return range.getBoundingClientRect();
          })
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
        try { hudRoot.textContent = ""; } catch (_) {}
      }
    };
  } catch (e) {
    try { console.error("Ankimon HUD init failed:", e); } catch (_) {}
  }
})();
