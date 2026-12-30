from anki.hooks import addHook

try:
    from anki.hooks import remHook
except ImportError:
    remHook = None
from aqt import gui_hooks, mw

from .update_notice import clear_waiting
from .services import services
from .background_ops import run_in_background
from .singletons import settings_obj, logger
from .utils import test_online_connectivity
from .pyobj.ankimon_sync import setup_ankimon_sync_hooks
from .pyobj.save_transfer import (
    guard_media_saves_now,
    register_media_migration_hooks,
)
from .pyobj.tip_of_the_day import show_tip_of_the_day
from .pyobj.pokemon_trade import check_and_award_monthly_pokemon
from .pyobj.error_handler import show_warning_with_traceback
from .functions.pokedex_functions import clear_pokedex_caches
from .functions.learnset_retrieval import clear_learnset_cache
from .functions.encounter_persistence import save_encounter_on_close
from .functions.encounter_functions import (
    clear_encounter_cache,
    clear_auto_battle_override,
)
from .functions.item_wishlist import (
    on_profile_close as on_wishlist_profile_close,
    on_profile_open as on_wishlist_profile_open,
    on_review_end as on_wishlist_review_end,
)
from .utils import clear_utils_caches
from .pyobj.pokemon_obj import clear_session_statuses

# Cache-clear-on-close (F20): the pokedex / learnset / encounter in-memory
# caches live for the whole Python process, so without this a profile switch
# would carry the previous profile's cached tables into the next one. Dropping
# them when the profile closes makes each profile start cleanly from disk.
# The registration record lives on the services registry (F31 pattern) rather
# than a module-level flag: it survives a re-execution of this module (an
# add-on reload), so re-registering swaps the handler in place instead of
# stacking a second copy onto gui_hooks.profile_will_close.
#
# The pending auto-battle catch/defeat override (encounter_functions.py's
# _auto_battle_override) is the same kind of process-lifetime bare global as
# these caches, so it needs the same treatment: without clearing it here, a
# user who arms an override in one profile and switches profiles before the
# wild Pokemon faints would carry that override into the next profile, where
# it could silently force-catch/force-defeat the first faint under
# auto-battle before that profile's user has touched anything.
_CLOSE_HANDLER_RECORD = "_profile_close_cache_clear_handler"
_DID_OPEN_HANDLER_RECORD = "_profile_did_open_handler"
_WILL_CLOSE_BACKUP_RECORD = "_profile_will_close_backup_handler"
_PROFILE_LOADED_HANDLER_RECORD = "_profile_loaded_handler"
_REVIEW_END_HANDLER_RECORD = "_wishlist_review_end_handler"


def _on_profile_close():
    """Clear profile caches while retaining the bundled evolution table."""
    try:
        from .pyobj.error_handler import on_profile_will_close

        on_profile_will_close()
    except Exception:
        pass
    # Closing a profile can dismiss a modal. That isn't a decision to decline.
    services._offering_mobile_moves = False
    clear_waiting()
    try:
        clear_pokedex_caches(preserve_evolution=True)
        clear_learnset_cache()
        clear_encounter_cache()
        clear_auto_battle_override()
        clear_utils_caches()
    except Exception as e:
        logger.log("error", f"Error clearing caches on profile close: {e}")
    # Separate again: a failed cache clear must not leave the next study day's
    # shop check armed for a profile that is gone.
    try:
        on_wishlist_profile_close()
    except Exception as e:
        logger.log("error", f"Error stopping the Item Wishlist watch on profile close: {e}")
    # Separate from the caches: a failed cache clear must not let a status
    # (benched, or the active Pokémon's) cross into the next session.
    try:
        clear_session_statuses(getattr(services, "main_pokemon", None))
    except Exception as e:
        logger.log("error", f"Error ending session statuses on profile close: {e}")


def _save_encounter_on_close():
    """Store the wild encounter's current HP so the next session resumes it.

    Skipped when this session never restored or rolled an encounter (startup
    stopped early): the live enemy is then a placeholder.
    """
    try:
        save_encounter_on_close(services.db, services.enemy_pokemon)
    except Exception as e:
        logger.log("error", f"Error saving the current encounter on close: {e}")


def _register_save_sync(backup_manager):
    if hasattr(gui_hooks, "sync_will_start") and hasattr(
        gui_hooks, "media_sync_did_start_or_stop"
    ):
        try:
            from .pyobj.ankiweb_sync import register_save_sync

            return register_save_sync(mw, gui_hooks, backup_manager)
        except Exception as error:
            logger.log("error", f"Could not register AnkiSync: {error}")
    return None


def _on_profile_did_open(online_connectivity, backup_manager=None):
    def handler():
        try:
            from .pyobj.error_handler import on_profile_did_open

            on_profile_did_open()
        except Exception:
            pass
        profile_col = getattr(mw, "col", None)
        generation = getattr(services, "_background_generation", 0)
        if services.tracker is not None:
            services.tracker.refresh_study_day()
        if backup_manager is not None:
            try:
                backup_manager.refresh_profile_path()
            except Exception as e:
                logger.log(
                    "error", f"Error refreshing backup path on profile open: {e}"
                )

        # Pause media sync for any uncaptured original BEFORE the first dialog
        # below can pump the event loop. Stat calls only; the scan that can
        # release this guard is dispatched at the very end of this handler,
        # where nothing runs after it to deliver its callback re-entrantly.
        guard_media_saves_now(logger)

        save_sync = _register_save_sync(backup_manager)

        # Establish the first-run baseline before Anki starts automatic sync.
        # A paused mobile replay must not block this GUI hook; if it owns the
        # lock, capture the collection boundary and finish initialization before
        # the deferred sync detector queues anything.
        mobile_initialized = False
        deferred_mobile_initialization = False
        initial_watermark = None
        mobile_db = services.db
        mobile_col = services.col if services.col is not None else profile_col

        def initialize_mobile_reviews(*, detect_existing=False):
            nonlocal mobile_initialized
            if mobile_initialized:
                return True
            current_col = (
                services.col if services.col is not None else getattr(mw, "col", None)
            )
            if (
                services.db is not mobile_db
                or current_col is not mobile_col
                or generation != getattr(services, "_background_generation", 0)
            ):
                return False
            from .functions.mobile_sync import mobile_sync_guard

            with mobile_sync_guard():
                try:
                    db, col = mobile_db, mobile_col
                    if db is not None and col is not None:
                        from .menu_buttons import update_mobile_badge
                        from .save_import import rebase_after_import

                        rebase_after_import(
                            db, col, collection_watermark=initial_watermark
                        )
                        # On a paired save zero can be an actual empty ledger.
                        # Shutdown sync may already have received its first review.
                        if db.get_mobile_watermark() == 0 and not (
                            save_sync and save_sync.active()
                        ):
                            baseline = initial_watermark
                            if baseline is None:
                                baseline = (
                                    col.db.scalar("SELECT MAX(id) FROM revlog") or 0
                                )
                            db.set_mobile_watermark(baseline)
                        mobile_initialized = True

                        if detect_existing and settings_obj.get("mobile.enabled", True):
                            from .functions.mobile_sync import (
                                process_mobile_reviews_after_sync,
                            )

                            process_mobile_reviews_after_sync(
                                col=col,
                                ankimon_db=db,
                                settings_obj=settings_obj,
                                logger=logger,
                            )
                        update_mobile_badge(db.get_pending_mobile_count())
                        # Anki may have quit after a reward committed but before
                        # its move picker ran. No new reviews are needed to resume.
                        from .functions.mobile_moves import schedule_mobile_moves

                        schedule_mobile_moves(db)
                    return True
                except Exception as e:
                    logger.log("error", f"Failed to initialize mobile watermark: {e}")
                    return False

        try:
            from .functions.mobile_sync import MobileSyncBusy, clear_desktop_session

            # Clear the old session now, before a lock retry can yield to new
            # desktop answers. The deferred initializer must preserve those IDs.
            clear_desktop_session()
            try:
                initialize_mobile_reviews(
                    detect_existing=not (save_sync and save_sync.active())
                )
            except MobileSyncBusy:
                if mobile_col is not None:
                    initial_watermark = (
                        mobile_col.db.scalar("SELECT MAX(id) FROM revlog") or 0
                    )
                deferred_mobile_initialization = True
        except Exception as e:
            logger.log("error", f"Could not initialize mobile detection: {e}")

        # Delivery goes through QtPresenter.warn -> showWarning in production, so
        # it can raise. Report each list in its own guarded block and clear it
        # only once the user has actually been told: a lost warning would leave
        # the import outcome invisible, and an escaping one would take the sync
        # hook registration below down with it.
        failures = getattr(services, "_save_import_errors", [])
        if failures:
            try:
                # Only the listed saves were left alone. get_db tries both save
                # modes at every start, so the other one may have been replaced
                # in this same start; "no save was replaced" denied that.
                services.ui.warn(
                    "Ankimon could not install the pending imports listed below, "
                    "so those saves were not replaced. They will retry on a full "
                    "restart, or use Ankimon → Saves & Backups → Cancel Pending Save Import, "
                    "which covers both save modes.\n\n" + "\n".join(failures)
                )
                services._save_import_errors = []
            except Exception as e:
                logger.log(
                    "error", f"Failed to report pending save import failures: {e}"
                )
        warnings = getattr(services, "_save_import_warnings", [])
        if warnings:
            try:
                services.ui.warn(
                    "Ankimon installed the imported saves listed below, and they are active. "
                    "A final disk sync or cleanup step failed. Any remaining pending "
                    "work will retry on a full restart without applying the import again.\n\n"
                    + "\n".join(warnings)
                )
                services._save_import_warnings = []
            except Exception as e:
                logger.log(
                    "error", f"Failed to report save import finalization warnings: {e}"
                )

        # Register the AnkiWeb sync hooks SYNCHRONOUSLY here — not in the
        # backgrounded connectivity callback below. Anki fires profile_did_open
        # immediately before its own auto-sync-on-open (aqt loadProfile), so
        # registering on_sync_did_finish now guarantees it is attached before
        # that first sync completes; deferring it into the background task would
        # race the sync and miss the reviews it pulls in. Registration needs no
        # connectivity, no collection, and is idempotent (F31 dedup), and mobile
        # detection must not depend on the legacy misc.ankiweb_sync file-sync
        # toggle — the hook self-gates internally.
        try:
            sync_handler = setup_ankimon_sync_hooks(
                settings_obj,
                logger,
                before_detection=initialize_mobile_reviews,
                save_sync=save_sync,
            )
            if deferred_mobile_initialization:
                # Use the normal detector after the deferred initialization so
                # newly synced reviews still receive auto-resolution/notifications.
                sync_handler()
            elif save_sync:
                save_sync.scan()
        except Exception as e:
            logger.log("error", f"Failed to register Ankimon sync hooks: {e}")

        try:
            show_tip_of_the_day()
        except Exception as e:
            show_warning_with_traceback(
                parent=mw, exception=e, message="Error showing tip of the day:"
            )

        # Ask players with an older Anki to update, or give them their reward.
        try:
            from .functions.anki_update import on_profile_open

            on_profile_open()
        except Exception as e:
            logger.log("error", f"Failed to check for a newer Anki: {e}")

        # Item Wishlist: once a study day, say when a wished item is in the
        # shop. It waits for Anki's own dialogs, then keeps watch for the next
        # day while the profile stays open.
        try:
            on_wishlist_profile_open()
        except Exception as e:
            logger.log("error", f"Failed to start the Item Wishlist shop watch: {e}")

        # Check for Badge 11 candidates on profile open
        # This detects cards that have been unsuspended OR untagged
        # and adds them to the candidates list for later review
        try:
            from .functions.badges_functions import check_unleeched_cards

            check_unleeched_cards(
                services.col if services.col is not None else mw.col,
                services.db,
                getattr(services, "achievements", None),
            )
        except Exception as e:
            logger.log("error", f"Failed to evaluate leech badges on profile open: {e}")

        def check_connectivity_bg() -> bool:
            # Only run the actual check if we think we're offline
            if not online_connectivity:
                return test_online_connectivity()
            return online_connectivity

        def on_done(future) -> None:
            if (
                profile_col is None
                or mw.col is not profile_col
                or generation != getattr(services, "_background_generation", 0)
            ):
                return
            # Future failures must stay in this callback, after profile identity
            # validation, so background connectivity cannot interrupt Anki.
            try:
                is_online = future.result()
                if is_online:
                    check_and_award_monthly_pokemon(logger)
                else:
                    logger.log(
                        "info",
                        "Skipping monthly pokemon check due to no internet connectivity.",
                    )
            except Exception as e:
                show_warning_with_traceback(
                    parent=mw, exception=e, message="Error awarding monthly pokemon:"
                )

        # Guarded because the media migration below is what releases the guard
        # armed at the top: a task manager that refuses this dispatch must not
        # end the handler before it runs.
        try:
            run_in_background(check_connectivity_bg, on_done, taskman=mw.taskman)
        except Exception as e:
            logger.log("error", f"Could not schedule connectivity check: {e}")

        # One-shot per-profile cleanup after the removal of the AnkiWeb
        # file-sync: protect whatever that feature left in collection.media from
        # Anki's "Delete Unused Files", and offer to rescue it if it holds more
        # progress than the local save.
        #
        # LAST in this handler, deliberately. The scan runs on mw.taskman and
        # its decisions come back through a main-thread callback, which a nested
        # event loop -- any modal dialog above -- would deliver in the middle of
        # that dialog. Nothing after this line pumps the loop, so the callback
        # lands on a clean stack, which is what _offer_rescue_later's zero-delay
        # timer relies on to defer a shutdown until profile-open has returned.
        # The guard itself is already up, from the top of this handler.
        #
        # This registers a media-sync-completion hook AND starts one scan now.
        # Both are needed: Anki fires profile_did_open one line BEFORE it starts
        # its own sync (aqt/main.py:568-569), so on a second device this first
        # scan sees a media folder the peer's save has not reached yet, and only
        # the post-sync pass can find it. Local files only, no network, never
        # raises.
        try:
            register_media_migration_hooks(settings_obj, logger)
        except Exception as e:
            logger.log("error", f"AnkiWeb sync-removal migration failed: {e}")

    return handler


def register_profile_hooks(
    online_connectivity,
    backup_manager,
    CatchPokemonHook,
    DefeatPokemonHook,
    add_catch_pokemon_hook,
    add_defeat_pokemon_hook,
    collected_pokemon_ids,
):
    def on_profile_loaded():
        mw.defeatpokemon = DefeatPokemonHook
        mw.catchpokemon = lambda: CatchPokemonHook(collected_pokemon_ids)
        mw.add_catch_pokemon_hook = add_catch_pokemon_hook
        mw.add_defeat_pokemon_hook = add_defeat_pokemon_hook

    # All four registrations use the same registry-anchored dedup guard (F31
    # pattern): register_profile_hooks runs at module import, so an add-on
    # reload re-executes it, and these handlers are fresh closures / bound
    # methods each time (identity-based de-dup can't catch them). Record the
    # handler actually registered on the services registry and drop the
    # previously-recorded one before appending, so a reload swaps each handler
    # in place instead of stacking a duplicate. gui_hooks' remove() / remHook()
    # both tolerate an already-absent callback.
    did_open_handler = _on_profile_did_open(online_connectivity, backup_manager)

    def on_profile_did_open():
        try:
            backup_manager.refresh_profile_path()
            backup_manager.schedule_profile_backup_tasks()
        except Exception as e:
            logger.log("error", f"Error updating backup profile path: {e}")
        did_open_handler()

    def backup_handler():
        # Before the close backup, so the backup holds the encounter's live HP.
        _save_encounter_on_close()
        backup_manager.invalidate_context()
        backup_manager.on_anki_close()

    previous_loaded_handler = getattr(services, _PROFILE_LOADED_HANDLER_RECORD, None)
    if previous_loaded_handler is not None and remHook is not None:
        remHook("profileLoaded", previous_loaded_handler)
    addHook("profileLoaded", on_profile_loaded)
    setattr(services, _PROFILE_LOADED_HANDLER_RECORD, on_profile_loaded)

    previous_did_open_handler = getattr(services, _DID_OPEN_HANDLER_RECORD, None)
    if previous_did_open_handler is not None:
        gui_hooks.profile_did_open.remove(previous_did_open_handler)
    gui_hooks.profile_did_open.append(on_profile_did_open)
    setattr(services, _DID_OPEN_HANDLER_RECORD, on_profile_did_open)

    previous_backup_handler = getattr(services, _WILL_CLOSE_BACKUP_RECORD, None)
    if previous_backup_handler is not None:
        gui_hooks.profile_will_close.remove(previous_backup_handler)
    gui_hooks.profile_will_close.append(backup_handler)
    setattr(services, _WILL_CLOSE_BACKUP_RECORD, backup_handler)

    previous_close_handler = getattr(services, _CLOSE_HANDLER_RECORD, None)
    if previous_close_handler is not None:
        gui_hooks.profile_will_close.remove(previous_close_handler)
    gui_hooks.profile_will_close.append(_on_profile_close)
    setattr(services, _CLOSE_HANDLER_RECORD, _on_profile_close)

    previous_review_end_handler = getattr(services, _REVIEW_END_HANDLER_RECORD, None)
    if previous_review_end_handler is not None:
        gui_hooks.state_did_change.remove(previous_review_end_handler)
    gui_hooks.state_did_change.append(on_wishlist_review_end)
    setattr(services, _REVIEW_END_HANDLER_RECORD, on_wishlist_review_end)

    # Reload retires all the previous session's workers and GUI hooks, but
    # Anki doesn't open the profile again. Restore sync without the prompts.
    if (
        getattr(services, "_is_reloading", False)
        and getattr(mw, "col", None) is not None
    ):
        save_sync = _register_save_sync(backup_manager)
        setup_ankimon_sync_hooks(settings_obj, logger, save_sync=save_sync)
        if save_sync:
            save_sync.scan()
        register_media_migration_hooks(settings_obj, logger)
        # The Item Wishlist's day timer belongs to the purged module. Replace it.
        try:
            on_wishlist_profile_open()
        except Exception as e:
            logger.log("error", f"Failed to restart the Item Wishlist shop watch: {e}")
    return on_profile_loaded, on_profile_did_open
