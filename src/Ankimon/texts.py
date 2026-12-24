_bottomHTML_template = """
        <style>
            #ankimon-actions { white-space: nowrap; padding-top: 10px; }
            #ankimon-actions button { margin-inline: 5px; }
            #ankimon-actions button[data-key]::after {
                content: attr(data-key);
                font-size: 0.85em;
                margin-inline-start: 6px;
                opacity: 0.72;
            }
            /* You will flee on the next turn. The item box's main button has this blue. */
            #ankimon-flee[aria-pressed="true"] {
                border-color: #3b82f6;
                box-shadow: inset 0 0 0 1px #3b82f6, inset 0 0 0 2em rgba(59, 130, 246, 0.16);
            }
            /* Some themes move every span in a centered cell, even a hidden one. */
            #ankimon-actions > span { position: static; transform: none; display: inline; }
            #ankimon-actions > [hidden] { display: none; }
            #ankimon-extra-row #ankimon-actions { padding-top: 0; white-space: normal; }
            #ankimon-extra-row button { margin-top: 0; }
            /* Closer together, so that they fit beside Anki's in a smaller window. */
            @media (max-width: 950px) {
                #ankimon-actions button { min-width: 0; margin-inline: 2px; padding-inline: 8px; }
                #innertable .stat > button { margin-inline: 5px; }
            }
            /* Anki's six standard buttons take 624px together. Keep More
               reachable down to the width where Anki hides the side cells. */
            @media (max-width: 624px) {
                #innertable .stat > button { min-width: 3em; margin-inline: 5px; }
            }
            /* Onigiri holds the bar at the height of one row. Python makes room for the
               second one, and this lets the page fill it. Anki measures the page to show
               a hidden bar again, so it can't have the height of the window. */
            .ankimon-onigiri, .ankimon-onigiri body, .ankimon-onigiri body #outer {
                height: var(--ankimon-bar-height) !important;
                min-height: 0 !important;
                max-height: none !important;
            }
            /* Its own button style centers every cell, but Anki's padding pushes Show
               Answer and the grading buttons 5px below the others. Put all on one line. */
            .ankimon-onigiri-row #innertable > tbody > tr {
                height: var(--onigiri-reviewer-bottom-bar-height) !important;
                min-height: 0 !important;
                padding-block: 0 !important;
                box-sizing: border-box;
            }
            .ankimon-onigiri-row #middle td,
            .ankimon-onigiri-row #innertable #ankimon-actions { padding-block: 0 !important; }
            .ankimon-onigiri-row #ankimon-actions > span:not([hidden]) { display: flex; }
            .ankimon-onigiri-row #innertable > tbody > #ankimon-extra-row {
                height: auto !important;
                padding-bottom: 8px !important;
            }
            .ankimon-onigiri-row #innertable #ankimon-extra-row > #ankimon-actions {
                justify-content: center !important;
                padding: 0 !important;
            }
        </style>
        <template id="ankimon-actions-template">
        <td align=center valign=top id="ankimon-actions">
        <span id="ankimon-battle">
            <button id="ankimon-flee" data-binding="flee" data-hint="%(flee_title)s" title="%(FleeKey)s" onclick="pycmd('ankimon_flee');"><span aria-hidden="true">✓ </span>%(flee)s</button>
            <button data-binding="items" data-hint="%(battle_items)s" title="%(ItemsKey)s" onclick="pycmd('ankimon_items');">%(items)s</button>
        </span>
        <span id="ankimon-decision">
            <button data-binding="defeat" title="%(DefeatKey)s" onclick="pycmd('defeat');">%(defeat)s</button>
            <button data-binding="catch" title="%(CatchKey)s" onclick="pycmd('catch');">%(catch)s</button>
        </span>
        <button data-binding="team_cycle" title="%(TeamCycleKey)s" onclick="pycmd('team_cycle');">%(cycle_team)s</button>
        </td>
        </template>
        <script>
        (() => {
            const middle = document.getElementById("middle");
            if (!middle) return;
            const actions = document.getElementById("ankimon-actions-template").content.firstElementChild;
            const battle = actions.querySelector("#ankimon-battle");
            const decision = actions.querySelector("#ankimon-decision");
            const flee = actions.querySelector("#ankimon-flee");
            let below = false, tooLong = 0;
            const extra = document.createElement("tr");
            extra.id = "ankimon-extra-row";
            // The height at which the Onigiri add-on holds the bar, or 0 without it.
            const root = document.documentElement;
            const onigiri = parseFloat(getComputedStyle(root)
                .getPropertyValue("--onigiri-reviewer-bottom-bar-height")) || 0;
            // Onigiri sets its own height again now and then, such as when the bar comes
            // back after it was hidden. That is a resize too, so this runs again. While
            // the page loads, Onigiri can also be the last one without a resize, so look
            // again a few times.
            let waiting;
            function askForRoom(tries = 5) {
                clearTimeout(waiting);
                if (!onigiri) return;
                const height = onigiri + extra.offsetHeight;
                root.style.setProperty("--ankimon-bar-height", height + "px");
                if (!innerHeight || innerHeight === height) return;
                window.pycmd?.("ankimon_resize:" + height);
                if (tries > 0) waiting = setTimeout(askForRoom, 100, tries - 1);
            }
            function place(enabled) {
                root.classList.toggle("ankimon-onigiri", enabled && onigiri > 0);
                root.classList.toggle("ankimon-onigiri-row", enabled && onigiri > 0
                    && getComputedStyle(middle.parentElement).display === "flex");
                extra.remove();
                actions.remove();
                if (!enabled) return;
                const row = middle.parentElement;
                if (below) {
                    actions.colSpan = row.cells?.length || 1;
                    extra.append(actions);
                    row.after(extra);
                } else {
                    actions.colSpan = 1;
                    middle.after(actions);
                }
            }
            // On Anki's line if everything fits, or else on a line of their own. Count
            // both pairs of buttons, the tick and the four grading buttons, so that the
            // line stays the same during a battle and when the answer is shown.
            function moveActions() {
                if (!actions.isConnected) return;
                const width = (root) => [...root.querySelectorAll("button")].reduce((sum, b) =>
                    sum + b.offsetWidth + 2 * parseFloat(getComputedStyle(b).marginInlineStart), 0);
                const hidden = [battle.hidden, decision.hidden];
                const pairs = [battle, decision].map((pair) => {
                    battle.hidden = pair !== battle;
                    decision.hidden = pair !== decision;
                    return width(actions);
                });
                [battle.hidden, decision.hidden] = hidden;
                const anki = [...middle.parentElement.querySelectorAll(".stat")]
                    .reduce((sum, cell) => sum + width(cell), 0);
                const line = middle.closest("#outer") || document.body;
                const move = (down) => {
                    // Stay there up to this window width. An add-on's button that only
                    // the question has would move the line with every card.
                    if (down) tooLong = innerWidth;
                    below = down;
                    place(true);
                };
                const fits = innerWidth > tooLong
                    && anki + 416 + Math.max(...pairs) + 16 <= line.clientWidth;
                if (fits === below) move(!fits);
                // Other add-ons have wider answer buttons, or more of them, which can
                // push a button out of the window.
                const pushedOut = [...middle.parentElement.querySelectorAll("button")]
                    .map((b) => b.getBoundingClientRect())
                    .some((r) => r.width && (r.left < -1 || r.right > innerWidth + 1));
                if (!below && pushedOut) move(true);
            }
            addEventListener("resize", () => {
                moveActions();
                askForRoom();
            });
            new ResizeObserver(() => requestAnimationFrame(moveActions)).observe(middle);
            window.ankimonSetKeys = (keys, titles) => {
                for (const button of actions.querySelectorAll("button[data-binding]")) {
                    const {binding, hint} = button.dataset;
                    if (keys[binding]) button.dataset.key = keys[binding];
                    else delete button.dataset.key;
                    const shortcut = titles ? titles[binding] : button.title;
                    button.title = hint && shortcut ? hint + " (" + shortcut + ")" : hint || shortcut;
                }
                tooLong = 0;  // Shorter keys may fit again.
                moveActions();
            };
            window.ankimonSetKeys(%(keys)s);
            window.ankimonSetActions = (enabled, alive, queued) => {
                if (enabled !== actions.isConnected) {
                    place(enabled);
                    moveActions();
                }
                if (!enabled) return;
                battle.hidden = !alive;
                decision.hidden = alive;
                flee.setAttribute("aria-pressed", queued);
                flee.firstElementChild.hidden = !queued;
            };
            window.ankimonSetActions(...%(actions)s);
            askForRoom();
            // Anki sizes the bar once on load. Long shortcuts can wrap even
            // without crossing the breakpoint. Watch only the extra row so
            // changing the webview's own height can't feed back into sizing.
            let extraHeight = extra.offsetHeight;
            new ResizeObserver(() => {
                const height = extra.offsetHeight;
                if (height === extraHeight) return;
                extraHeight = height;
                if (onigiri) askForRoom();
                else pycmd("ankimon_resize");
            }).observe(extra);
        })();
        </script>
        """

button_style = """
    .button_style {
        position: absolute;
        white-space: nowrap;
        font-size: small;
        right: 0px;
        transform: translate(-50%, -100%);
        font-weight: normal;
        display: inline-block;
        }
    """

pokedex_html_template = """
        <!DOCTYPE html>
        <html lang="en">
        <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Pokédex</title>
        <style>
        .pokedex-table { width: 100%; border-collapse: collapse; }
        .pokedex-table th, .pokedex-table td { border: 1px solid #ddd; text-align: left; padding: 8px; }
        .pokedex-table tr:nth-child(even) { background-color: #f2f2f2; }
        .pokedex-table th { padding-top: 12px; padding-bottom: 12px; background-color: #4CAF50; color: white; }
        .pokemon-image { height: 50px; width: 50px; }
        .pokemon-gray { filter: grayscale(100%); }
        </style>
        </head>
        <body>
        <table class="pokedex-table">
        <tr>
            <th>No.</th>
            <th>Name</th>
            <th>Image</th>
        </tr>
        <!-- Table Rows Will Go Here -->
        </table>
        </body>
        </html>
        """

attack_details_window_template = """
    <style>
      .pokemon-table {
        width: 100%;
        border-collapse: collapse;
        text-align: left;
        margin-bottom: 20px;
      }

      .pokemon-table th, .pokemon-table td {
        padding: 8px;
        border: 1px solid #ddd; /* light grey border */
      }

      .pokemon-table th {
        background-color: #040D12;
        color: white;
      }

      .pokemon-table tr:nth-child(even) {background-color: #f9f9f9;}

      .pokemon-table .move-name {
        text-align: center;
        font-weight: bold;
      }

      .pokemon-table .basePower {
        font-weight: bold;
        text-align: center;
      }

      .pokemon-table .no-accuracy {
        text-align: center;
      }
    </style>
    </head>
    <body>

    <table class="pokemon-table">
      <thead>
        <tr>
          <th>Name</th>
          <th>Type</th>
          <th>Category</th>
          <th>Power</th>
          <th>Accuracy</th>
          <th>PP</th>
          <th>Description</th>
        </tr>
      </thead>
      <tbody>
    """

attack_details_window_template_end = """
      </tbody>
    </table>

    </body>
    </html>
    """

remember_attack_details_window_template = """
    <style>
      .pokemon-table {
        width: 100%;
        border-collapse: collapse;
        text-align: left;
        margin-bottom: 20px;
      }

      .pokemon-table th, .pokemon-table td {
        padding: 8px;
        border: 1px solid #ddd; /* light grey border */
      }

      .pokemon-table th {
        background-color: #040D12;
        color: white;
      }

      .pokemon-table tr:nth-child(even) {background-color: #f9f9f9;}

      .pokemon-table .move-name {
        text-align: center;
        font-weight: bold;
      }

      .pokemon-table .basePower {
        font-weight: bold;
        text-align: center;
      }

      .pokemon-table .no-accuracy {
        text-align: center;
      }
    </style>
    </head>
    <body>

    <table class="pokemon-table">
      <thead>
        <tr>
          <th>Name</th>
          <th>Type</th>
          <th>Category</th>
          <th>Power</th>
          <th>Accuracy</th>
          <th>PP</th>
          <th>Description</th>
        </tr>
      </thead>
      <tbody>
    """

remember_attack_details_window_template_end = """
      </tbody>
    </table>

    </body>
    </html>
    """

terms_text = """§1 Disclaimer of Liability
(1) The user acknowledges that the use of the downloaded files is at their own risk. \n The provider assumes no liability for any damages, direct or indirect,\n that may arise from the download or use of such files.
(2) The provider is not responsible for the content of the downloaded files or \n for the legal consequences that may result from the use of the files. \n Each user is obligated to inform themselves about the legality of the use \n before using the files and to use the files only in a manner that does not cause any legal violations.

§2 Copyright Infringements
(1) The user agrees to respect copyright and other protective rights of third parties. \n It is prohibited for the user to download, reproduce, distribute, or make publicly available any copyrighted works \n without the required permission of the rights holder.
(2) In the event of a violation of copyright provisions, the user bears full responsibility and the resulting consequences. \n The provider reserves the right to take appropriate legal action \n in the event of becoming aware of any rights violations and to block access to the services.

Check out https://pokeapi.co/docs/v2#fairuse and https://github.com/smogon/pokemon-showdown for more information.
                       """

rate_addon_text_label = """Thanks for using Ankimon!
                            \nI would like Ankimon to be known even more in the community,
                            \nand a rating would be amazing. Letting others know what you think of the addon.
                            \nThis takes less than a minute.

                            \nIf you do not want to rate this addon. Feel free to press: I dont want to rate this addon.
                            """

inject_life_bar_css_1 = """
            @keyframes shake {{
                0% {{ transform: translateX(0) rotateZ(0); filter: drop-shadow(0 0 10px rgba(255, 0, 0, 0.5)); }}
                10% {{ transform: translateX(-10%) rotateZ(-5deg); }}
                20% {{ transform: translateX(10%) rotateZ(5deg); }}
                30% {{ transform: translateX(-10%) rotateZ(-5deg); }}
                40% {{ transform: translateX(10%) rotateZ(5deg); }}
                50% {{ transform: translateX(-10%) rotateZ(-5deg); }}
                60% {{ transform: translateX(10%) rotateZ(5deg); }}
                70% {{ transform: translateX(-10%) rotateZ(-5deg); }}
                80% {{ transform: translateX(10%) rotateZ(5deg); }}
                90% {{ transform: translateX(-10%) rotateZ(-5deg); }}
                100% {{ transform: translateX(100vw); filter: drop-shadow(0 0 10px rgba(255, 0, 0, 0.5)); }}
            }}
            """

inject_life_bar_css_2 = """
            #pokebackground {{
                color: white;
                background-color: blue;
                z-index: 99999;
            }}
            """

thankyou_message_text = """
            Thank you for Rating this Addon !

            Please exit this window!
            """

dont_show_this_button_text = """This Pop Up wont turn up on startup anymore.
            If you decide to rate this addon later on.
            You can go to Ankimon => Rate This.
            Anyway, have fun playing !
            """
