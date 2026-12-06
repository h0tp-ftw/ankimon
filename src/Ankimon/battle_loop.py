        else:
            encounter_replaced = False

        if cry_counter == 10 and battle_sounds is True:
            play_sound(enemy_pokemon.id, settings_obj)

        if main_pokemon.hp < 1:
            main_pokemon.hp = 0
            # Liveness guard (F24): hand the faint handler a live window or None
            # (new_pokemon already None-checks before painting).
            main_faint_window = services.test_window
            live_main_faint_window = (
                main_faint_window if is_alive(main_faint_window) else None
            )
            # Not on a double faint: handle_enemy_faint() has already replaced
            # enemy_pokemon with a fresh wild encounter, so this frame would
            # show the NEXT enemy at full HP standing over the tipped-out main
            # Pokémon under the previous fight's log line.
            #
            # The current_view check mirrors the enemy-faint branch above, and
            # a same-turn double faint is exactly when it earns its keep: in
            # manual mode handle_enemy_faint() puts the death/catch screen up
            # and returns False, so encounter_replaced stays False and this
            # paint_now repaint would flash the battle scene over the screen
            # the player still has to answer.
            if (
                live_main_faint_window is not None
                and not encounter_replaced
                and getattr(live_main_faint_window, "current_view", None) == "battle"
            ):
                try:
                    # Mirror of the enemy-faint frame above, and it has to
                    # happen HERE: handle_main_pokemon_faint() heals the main
                    # Pokémon back to full HP as one of its first statements,
                    # so this is the only moment its sprite can be drawn
                    # tipped over at 0 HP, and the only moment the killing
                    # blow's log line can reach the message box before
                    # new_pokemon() paints the replacement encounter.
                    live_main_faint_window.force_display_battle(
                        message_text=formatted_battle_log, paint_now=True
                    )
                except RuntimeError:
                    live_main_faint_window = None
            # Manual-mode double faint: handle_enemy_faint() left the enemy
            # catch/defeat decision to the player instead of replacing the
            # encounter. Running handle_main_pokemon_faint() now would heal
            # main and spawn a fresh encounter before they answer it, so defer
            # the main-faint bookkeeping until the choice completes.
            #
            # "Enemy still fainted AND not replaced" is the whole condition.
            # This also used to require the Ankimon Window to be alive and on
            # its "death" view, which silently excluded the case where that
            # window is CLOSED -- the decision is still pending there, just via
            # the reviewer-side Catch/Defeat buttons (mw.catchpokemon /
            # mw.defeatpokemon) rather than the popup. In that case the faint
            # was handled immediately, new_pokemon() refreshed enemy_pokemon in
            # place to full HP, and the player's later Catch hit
            # CatchPokemonHook's `enemy_pokemon.hp < 1` guard and silently did
            # nothing -- the fainted Pokemon was simply lost.
            #
            # Auto modes cannot reach here: they replace the encounter, so
            # encounter_replaced is True by this point.
            enemy_decision_pending = (
                not encounter_replaced and enemy_pokemon.hp < 1
            )
            if enemy_decision_pending and _defer_main_faint_until_enemy_resolved(
                main_pokemon, enemy_pokemon, reviewer_obj, translator
            ):
                pass  # the resolver will run handle_main_pokemon_faint() later
            else:
                # Handling the faint HERE supersedes any deferral still armed
                # from an earlier round the player walked away from (they
                # closed the Ankimon Window rather than answering its death
                # screen). Disarm it first, or its stale callback fires a
                # phantom faint on the next unrelated catch/defeat.
                _cancel_main_faint_deferral()
                handle_main_pokemon_faint(
                    main_pokemon,
                    enemy_pokemon,
                    live_main_faint_window,
                    reviewer_obj,
                    translator,
                )
            s.mutator_full_reset = 1
            # Either a fresh encounter now stands in enemy_pokemon's place, or
            # (deferred double faint) the enemy death screen is up — neither
            # wants the end-of-turn repaint below.
            # handle_main_pokemon_faint() heals main and, via new_pokemon(),
            # replaces enemy_pokemon with a fresh wild encounter AND already
            # painted that encounter's own intro frame. Below, the final
            # display_battle() call would otherwise immediately repaint over
            # that intro frame with THIS turn's now-stale battle-log text and
            # shake flags — both describe the fight that just ended against
            # the enemy that no longer exists.
            encounter_replaced = True

        reviewer_obj.refresh_hud()
        # Liveness guard (F24): is_alive replaces the bare None-check so a
        # deleted-but-non-None widget can't raise on the end-of-turn repaint.
        final_window = services.test_window
        if not encounter_replaced and is_alive(final_window) and enemy_pokemon.hp > 0:
            # The ATTACKER shakes, not the one hit: main dealing damage means
            # main attacked (shake main's sprite), enemy dealing damage means
            # enemy attacked (shake enemy's sprite) — both can be true in the
            # same turn if neither side fainted the other first.
            try:
                final_window.display_battle(
                    message_text=formatted_battle_log,
                    shake_enemy=bool(true_dmg_from_enemy_move),
                    shake_main=bool(true_dmg_from_user_move),
                )
            except RuntimeError:
                pass
    except Exception as e:
        show_warning_with_traceback(
            exception=e, message="An error occurred in reviewer:"
        )
