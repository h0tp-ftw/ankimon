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
        filter: none !important;
      }
    `;
    const hudStyle = document.createElement("style");
    const hudRoot = document.createElement("div");
    hudRoot.id = "hud-root";
    root.append(baseStyle, hudStyle, hudRoot);

    // Public API used by Python to render/update HUD content
    window.__ankimonHud = {
      // Where a centered battle log fits without covering a part of the HUD:
      // [distance from the bottom of the card, height that is free there]. This is
      // the lowest place that is high enough, or else the highest one.
      battleLogPlace: (width, height) => {
        const left = (innerWidth - width) / 2;
        const range = document.createRange();
        const parts = [...hudRoot.querySelectorAll(".stats, .status, .boost, .sprite, .xp, .Ankimon")]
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
        } catch (e) {
          try { console.error("Ankimon HUD update failed:", e); } catch (_) {}
        }
      },
      clear: () => {
        try { hudRoot.textContent = ""; } catch (_) {}
      }
    };
  } catch (e) {
    try { console.error("Ankimon HUD init failed:", e); } catch (_) {}
  }
})();
