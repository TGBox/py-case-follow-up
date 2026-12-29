"""Unit tests for Checkout Companion UI integration:
- Testing ProfileSettings serialization with CheckoutSettings
- Testing CheckoutPanelWidget initialization and tab structure
- Testing docked and undocked window state transitions
"""

from unittest.mock import patch

import customtkinter as ctk
import pytest


from constants import COLOR_DANGER
from models.profile import UserProfile
from ui.widgets.checkout_panel import CheckoutFloatingWindow, CheckoutPanelWidget


def test_user_profile_checkout_settings_roundtrip():
    profile = UserProfile()
    profile.checkout_settings.enabled = True
    profile.checkout_settings.auto_open = True
    profile.checkout_settings.auto_open_uniform_time = "17:15"
    profile.checkout_settings.walk_time_minutes = 8
    profile.checkout_settings.stops = [{"name": "Ulm Hauptbahnhof", "place": "Ulm"}]

    data = profile.to_dict()
    assert "checkout_settings" in data
    assert data["checkout_settings"]["enabled"] is True
    assert data["checkout_settings"]["auto_open_uniform_time"] == "17:15"
    assert data["checkout_settings"]["walk_time_minutes"] == 8
    assert data["checkout_settings"]["stops"][0]["name"] == "Ulm Hauptbahnhof"

    restored = UserProfile.from_dict(data)
    assert restored.checkout_settings.enabled is True
    assert restored.checkout_settings.auto_open is True
    assert restored.checkout_settings.auto_open_uniform_time == "17:15"
    assert restored.checkout_settings.walk_time_minutes == 8
    assert restored.checkout_settings.stops[0]["name"] == "Ulm Hauptbahnhof"


def test_checkout_panel_tabs_and_state(root):
    from datetime import date
    profile = UserProfile()
    profile.checkout_settings.last_tasks_date = date.today().isoformat()
    profile.checkout_settings.daily_note_text = "Test Notiz"

    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"):

        panel = CheckoutPanelWidget(
            master=root,
            profile=profile,
            on_dock_toggle=lambda: None,
            on_close=lambda: None,
        )

        assert panel.profile is profile
        assert panel.settings.daily_note_text == "Test Notiz"
        assert panel.is_floating is False

        # Test floating window creation
        floating = CheckoutFloatingWindow(
            master=root,
            on_dock_callback=lambda: None,
            on_close_callback=lambda: None,
        )
        assert floating.winfo_exists()
        floating.destroy()


def test_checkout_panel_transit_selection(root):
    from datetime import datetime, timedelta
    from services.ding_transit_service import TransitDeparture

    profile = UserProfile()
    profile.checkout_settings.alarm_enabled = True
    profile.checkout_settings.walk_time_minutes = 5
    profile.checkout_settings.logout_time_minutes = 3
    profile.checkout_settings.pack_time_minutes = 2
    profile.checkout_settings.buffer_time_minutes = 0

    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"):

        panel = CheckoutPanelWidget(
            master=root,
            profile=profile,
            on_dock_toggle=lambda: None,
            on_close=lambda: None,
        )

        dep_dt = datetime.now() + timedelta(minutes=10)
        dep = TransitDeparture(
            stop_id="9001350",
            stop_name="Ulm Ehinger Tor",
            line="1",
            destination="Söflingen",
            mot_type="Straßenbahn",
            planned_time_str=dep_dt.strftime("%H:%M"),
            real_time_str=dep_dt.strftime("%H:%M"),
            delay_minutes=0,
            platform="Bstg. A",
            countdown_minutes=10,
            raw_datetime=dep_dt,
        )

        panel._transit_departures = [dep]
        panel._render_departures()

        assert panel._selected_dep_key is None
        assert panel._selected_departure is None

        # Double click to select
        panel._on_departure_double_clicked(dep)
        expected_key = f"{dep.line}_{dep.planned_time_str}_{dep.destination}"
        assert panel._selected_dep_key == expected_key
        assert panel._selected_departure is dep
        assert "Söflingen" in panel.selected_transit_desc_lbl.cget("text")

        # Double click again toggles/deselects
        panel._on_departure_double_clicked(dep)
        assert panel._selected_dep_key is None
        assert panel._selected_departure is None

        # Select again and test manual clear
        panel._on_departure_double_clicked(dep)
        assert panel._selected_dep_key == expected_key
        panel._clear_selected_departure()
        assert panel._selected_dep_key is None

        # Re-select for staged alarm notification test
        panel._on_departure_double_clicked(dep)
        with patch("ui.widgets.toast_notification.ToastNotification") as mock_toast:
            panel._notified_stages.clear()
            panel._check_commute_alarms()
            assert "pack" in panel._notified_stages
            assert mock_toast.called

            # Check that calling again does not fire duplicate toast for the same stage
            call_count = mock_toast.call_count
            panel._check_commute_alarms()
            assert mock_toast.call_count == call_count


def test_checkout_panel_settings_button_opens_settings_only_when_wired(root):
    from datetime import date
    profile = UserProfile()
    profile.checkout_settings.last_tasks_date = date.today().isoformat()
    opened = []

    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None):
        wired = CheckoutPanelWidget(
            master=root,
            profile=profile,
            on_dock_toggle=lambda: None,
            on_close=lambda: None,
            on_open_settings=lambda: opened.append(True),
        )
        plain = CheckoutPanelWidget(
            master=root,
            profile=profile,
            on_dock_toggle=lambda: None,
            on_close=lambda: None,
        )
        try:
            wired.settings_btn.invoke()
            assert opened == [True]
            assert not hasattr(plain, "settings_btn")
        finally:
            wired.destroy()
            plain.destroy()


def test_remember_visibility_round_trips_through_profile():
    profile = UserProfile()
    assert (profile.checkout_settings.remember_visibility, profile.checkout_settings.was_open) == (False, False)
    assert profile.checkout_settings.always_show is False
    profile.checkout_settings.remember_visibility = True
    profile.checkout_settings.was_open = True
    profile.checkout_settings.always_show = True
    restored = UserProfile.from_dict(profile.to_dict())
    assert (restored.checkout_settings.remember_visibility, restored.checkout_settings.was_open) == (True, True)
    assert restored.checkout_settings.always_show is True


def test_app_reopens_panel_on_start_only_when_remembered_and_open():
    from types import SimpleNamespace

    from ui.app import SupportCockpitApp

    def fake_app(remember: bool, was_open: bool, always: bool = False):
        profile = UserProfile()
        profile.checkout_settings.always_show = always
        profile.checkout_settings.remember_visibility = remember
        profile.checkout_settings.was_open = was_open
        app = SimpleNamespace(profile=profile, shown=[], persisted=[])
        app.show_checkout_panel = lambda: app.shown.append(True)
        app._persist_profile_settings = lambda: app.persisted.append(True)
        return app

    for remember, was_open, always, expected in [
        (True, True, False, [True]),
        (True, False, False, []),
        (False, True, False, []),
        (False, False, True, [True]),  # always-show opens regardless of the last state
    ]:
        app = fake_app(remember, was_open, always)
        SupportCockpitApp._restore_checkout_panel(app)  # type: ignore[arg-type]
        assert app.shown == expected

    # Opening/closing records the state and saves it only when remembering is on
    app = fake_app(True, False)
    SupportCockpitApp._remember_checkout_visibility(app, True)  # type: ignore[arg-type]
    SupportCockpitApp._remember_checkout_visibility(app, True)  # type: ignore[arg-type]  # unchanged: no save
    assert app.profile.checkout_settings.was_open is True and len(app.persisted) == 1
    app = fake_app(False, True)
    SupportCockpitApp._remember_checkout_visibility(app, False)  # type: ignore[arg-type]
    assert app.profile.checkout_settings.was_open is False and app.persisted == []


def test_always_shown_panel_cannot_be_closed_and_floating_close_docks_it():
    from types import SimpleNamespace

    from ui.app import SupportCockpitApp

    profile = UserProfile()
    profile.checkout_settings.always_show = True
    profile.checkout_settings.is_docked = False
    app = SimpleNamespace(profile=profile, _is_checkout_visible=True, docked=[], remembered=[])
    app.dock_checkout_panel = lambda: app.docked.append(True)
    app._remember_checkout_visibility = lambda is_open: app.remembered.append(is_open)

    SupportCockpitApp.hide_checkout_panel(app)  # type: ignore[arg-type]
    assert app._is_checkout_visible
    assert app.docked == [True]
    assert app.remembered == []

    profile.checkout_settings.is_docked = True
    SupportCockpitApp.hide_checkout_panel(app)  # type: ignore[arg-type]
    assert app._is_checkout_visible
    assert app.docked == [True]


def test_apply_checkout_settings_rebinds_panel_and_opens_always_shown_panel():
    from types import SimpleNamespace

    from ui.app import SupportCockpitApp

    profile = UserProfile()
    profile.checkout_settings.always_show = True
    calls = []
    panel = SimpleNamespace(
        winfo_exists=lambda: True,
        rebind_profile=lambda p: calls.append(("rebind", p)),
        set_closable=lambda c: calls.append(("closable", c)),
    )
    app = SimpleNamespace(profile=profile, checkout_panel=panel, _is_checkout_visible=False)
    app.show_checkout_panel = lambda: calls.append(("show", None))

    SupportCockpitApp.apply_checkout_settings(app)  # type: ignore[arg-type]
    assert calls == [("rebind", profile), ("closable", False), ("show", None)]


def test_panel_close_button_toggles_and_rebind_refreshes_on_new_stop(root):
    from datetime import date
    profile = UserProfile()
    profile.checkout_settings.last_tasks_date = date.today().isoformat()

    with patch.object(CheckoutPanelWidget, "refresh_transit_data") as refresh, \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None):
        panel = CheckoutPanelWidget(master=root, profile=profile, on_dock_toggle=lambda: None, on_close=lambda: None)
        try:
            assert panel.close_btn.winfo_manager() == "pack"
            panel.set_closable(False)
            assert not panel.close_btn.winfo_manager()
            panel.set_closable(True)
            assert panel.close_btn.winfo_manager() == "pack"

            refresh.reset_mock()
            same = UserProfile.from_dict(profile.to_dict())
            panel.rebind_profile(same)
            assert panel.settings is same.checkout_settings and not refresh.called

            moved = UserProfile.from_dict(profile.to_dict())
            moved.checkout_settings.stops = [{"name": "Edisonallee", "place": "Neu-Ulm"}]
            panel.rebind_profile(moved)
            refresh.assert_called_once_with(force=True)
        finally:
            panel.destroy()


def test_no_departure_is_chosen_or_announced_without_a_double_click(root):
    from datetime import date, datetime, timedelta

    from services.ding_transit_service import TransitDeparture

    profile = UserProfile()
    profile.checkout_settings.last_tasks_date = date.today().isoformat()
    profile.checkout_settings.alarm_enabled = True
    soon = datetime.now() + timedelta(minutes=2)  # well inside the lead time: would be "due"
    dep = TransitDeparture("1", "Edisonallee", "5", "Ulm Hbf", "Bus", soon.strftime("%H:%M"), soon.strftime("%H:%M"), 0, "", 2, soon)

    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None), \
         patch("ui.widgets.toast_notification.ToastNotification") as toast:
        panel = CheckoutPanelWidget(master=root, profile=profile, on_dock_toggle=lambda: None, on_close=lambda: None)
        try:
            panel._on_transit_data_loaded([dep])
            assert panel._selected_departure is None
            assert not toast.called
            # Hint is shown instead of the (empty) selection card
            assert panel.transit_hint_lbl.winfo_manager() == "pack"
            assert not panel.selected_transit_card.winfo_manager()

            panel._on_departure_double_clicked(dep)
            assert toast.called
            assert panel.selected_transit_card.winfo_manager() == "pack"
            assert not panel.transit_hint_lbl.winfo_manager()

            panel._clear_selected_departure()
            assert panel.transit_hint_lbl.winfo_manager() == "pack"
            assert not panel.selected_transit_card.winfo_manager()
        finally:
            panel.destroy()


def test_transit_tab_puts_the_departure_list_right_below_the_header(root):
    from datetime import date

    profile = UserProfile()
    profile.checkout_settings.last_tasks_date = date.today().isoformat()
    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None):
        panel = CheckoutPanelWidget(master=root, profile=profile, on_dock_toggle=lambda: None, on_close=lambda: None)
        try:
            packed = [w for w in panel.tab_transit.pack_slaves()]
            # header card, hint, list: no empty placeholder frame in between
            assert packed[0] is panel.transit_card
            assert packed[1] is panel.transit_hint_lbl
            assert len(packed) == 3
            assert panel.transit_status_lbl.master.master is panel.transit_card
            assert panel.transit_refresh_btn.master.master is panel.transit_card
        finally:
            panel.destroy()


def _build_panel(root, profile, floating: bool):
    from datetime import date

    profile.checkout_settings.last_tasks_date = date.today().isoformat()
    return CheckoutPanelWidget(
        master=root, profile=profile, on_dock_toggle=lambda: None, on_close=lambda: None, is_floating=floating
    )


def test_docked_panel_shows_everything_in_one_column_and_floating_keeps_tabs(root):
    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None):
        docked = _build_panel(root, UserProfile(), floating=False)
        floating = _build_panel(root, UserProfile(), floating=True)
        try:
            assert docked.tabview is None
            assert list(docked._sections) == ["transit", "tasks", "note", "tomorrow"]
            assert all(s.expanded for s in docked._sections.values())
            # Weather and working time sit in the summary strip instead of own tabs
            assert docked.weather_temp_lbl.winfo_manager() == "pack"
            assert "Feierabend" in docked.worktime_end_lbl.cget("text")
            # Lists are plain frames: the column scrolls as a whole
            assert not isinstance(docked.transit_scroll, ctk.CTkScrollableFrame)

            assert floating.tabview is not None
            assert isinstance(floating.transit_scroll, ctk.CTkScrollableFrame)
        finally:
            docked.destroy()
            floating.destroy()


def test_folded_sections_are_remembered_and_note_title_shows_the_badge(root):
    profile = UserProfile()
    profile.checkout_settings.collapsed_sections = ["tomorrow"]
    saved = []
    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None):
        panel = _build_panel(root, profile, floating=False)
        panel.on_persist_callback = lambda: saved.append(True)
        try:
            assert not panel._sections["tomorrow"].expanded
            panel._sections["tasks"].toggle()
            assert profile.checkout_settings.collapsed_sections == ["tomorrow", "tasks"]
            panel._sections["tomorrow"].toggle()
            assert profile.checkout_settings.collapsed_sections == ["tasks"]
            assert len(saved) == 2

            panel._update_note_tab_badge(True)
            assert "●" in panel._sections["note"].header_btn.cget("text")
        finally:
            panel.destroy()

    restored = UserProfile.from_dict(profile.to_dict())
    assert restored.checkout_settings.collapsed_sections == ["tasks"]


def test_docked_column_shows_fewer_departures_than_the_tab(root):
    from datetime import datetime, timedelta

    from services.ding_transit_service import TransitDeparture

    now = datetime.now()
    deps = [
        TransitDeparture("1", "Stop", "5", f"Ziel {i}", "Bus", "", (now + timedelta(minutes=i)).strftime("%H:%M"), 0, "", i, now + timedelta(minutes=i))
        for i in range(15)
    ]
    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None):
        docked = _build_panel(root, UserProfile(), floating=False)
        floating = _build_panel(root, UserProfile(), floating=True)
        try:
            for panel in (docked, floating):
                panel._on_transit_data_loaded(deps)
            assert len(docked.transit_scroll.winfo_children()) == 6
            assert len(floating.transit_scroll.winfo_children()) == 12
        finally:
            docked.destroy()
            floating.destroy()


def _bare_panel(root):
    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"):
        return CheckoutPanelWidget(master=root, profile=UserProfile(), on_dock_toggle=lambda: None, on_close=lambda: None)


def _pump_until(root, condition, timeout_s: float = 2.0) -> None:
    import time
    end = time.monotonic() + timeout_s
    while not condition() and time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def test_background_fetch_delivers_on_the_tk_thread_without_a_mainloop(root):
    """The worker thread must not touch Tk: without a mainloop that raised 'main thread is not in main loop'."""
    import threading

    panel = _bare_panel(root)
    worker_threads: list[threading.Thread] = []
    delivered: list[tuple[int, threading.Thread]] = []

    def work():
        worker_threads.append(threading.current_thread())
        return 42

    panel._run_in_background(work, lambda value: delivered.append((value, threading.current_thread())))
    _pump_until(root, lambda: bool(delivered))

    assert delivered == [(42, threading.main_thread())]
    assert worker_threads and worker_threads[0] is not threading.main_thread()
    assert panel._background_polls == set()
    panel.destroy()


def test_destroy_cancels_a_pending_background_fetch(root):
    import threading

    panel = _bare_panel(root)
    release = threading.Event()
    delivered: list[object] = []
    panel._run_in_background(lambda: release.wait(2) or "late", delivered.append)
    assert panel._background_polls

    panel.destroy()
    release.set()
    _pump_until(root, lambda: False, timeout_s=0.2)

    assert delivered == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [("17:05", (17, 5)), ("17.05", (17, 5)), ("1705", (17, 5)), ("705", (7, 5)), ("17", (17, 0)), (" 8:30 ", (8, 30))],
)
def test_parse_planned_time_accepts_common_formats(text, expected):
    parsed = CheckoutPanelWidget._parse_planned_time(text)
    assert parsed is not None and (parsed.hour, parsed.minute) == expected


@pytest.mark.parametrize("text", ["25:00", "17:70", "abc", "17:5x", "1:2:3"])
def test_parse_planned_time_rejects_invalid(text):
    with pytest.raises(ValueError):
        CheckoutPanelWidget._parse_planned_time(text)


def test_parse_planned_time_empty_means_now():
    assert CheckoutPanelWidget._parse_planned_time("  ") is None


def test_checkout_panel_destination_lists_trips_and_shows_arrival(root):
    from datetime import date, datetime, timedelta
    from services.ding_transit_service import TransitDeparture, TransitTrip

    profile = UserProfile()
    profile.checkout_settings.last_tasks_date = date.today().isoformat()
    profile.checkout_settings.destination = {"name": "Wiley Süd", "place": "Neu-Ulm"}

    with patch.object(CheckoutPanelWidget, "refresh_transit_data") as refresh, \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"):
        panel = CheckoutPanelWidget(master=root, profile=profile, on_dock_toggle=lambda: None, on_close=lambda: None)
        try:
            assert panel.transit_dest_field.get() == "Wiley Süd, Neu-Ulm"
            assert panel.transit_dest_clear_btn.winfo_manager() == "pack"
            assert not panel.transit_dest_reset_btn.winfo_manager()  # default is applied

            dep_dt = datetime.now() + timedelta(minutes=20)
            dep = TransitDeparture(
                stop_id="", stop_name="Ulm, Ehinger Tor", line="4", destination="Kuhberg", mot_type="Bus",
                planned_time_str=dep_dt.strftime("%H:%M"), real_time_str=dep_dt.strftime("%H:%M"),
                delay_minutes=0, platform="Bstg. D", countdown_minutes=20, raw_datetime=dep_dt,
            )
            arr_dt = dep_dt + timedelta(minutes=26)
            trip = TransitTrip(
                departure=dep, arrival_stop="Neu-Ulm, Wiley Süd", arrival_planned_str=arr_dt.strftime("%H:%M"),
                arrival_real_str=arr_dt.strftime("%H:%M"), arrival_delay_minutes=0, arrival_datetime=arr_dt,
                duration_minutes=26, interchanges=1, lines=["4", "2"],
            )
            panel._on_transit_data_loaded([dep], [trip])
            panel._on_departure_double_clicked(dep)
            assert panel._selected_trip() is trip
            assert arr_dt.strftime("%H:%M") in panel.stage_arrival_lbl.cget("text")
            assert panel.stage_arrival_lbl.winfo_manager() == "pack"

            # "No destination today": back to all departures, reset button offers the default again
            refresh.reset_mock()
            panel._clear_destination_today()
            assert profile.checkout_settings.effective_destination()["name"] == ""
            assert panel.transit_dest_field.get() == ""
            assert panel.transit_dest_reset_btn.winfo_manager() == "pack"
            assert refresh.called
            panel._on_transit_data_loaded([dep])
            assert panel._selected_trip() is None
            assert not panel.stage_arrival_lbl.winfo_manager()

            panel._reset_destination_to_default()
            assert profile.checkout_settings.effective_destination()["name"] == "Wiley Süd"
            assert not panel.transit_dest_reset_btn.winfo_manager()
        finally:
            panel.destroy()


@pytest.mark.parametrize("is_floating", [False, True])
def test_transit_notices_show_badge_and_expandable_box(root, is_floating):
    from datetime import date, datetime, timedelta
    from services.ding_transit_service import TransitDeparture
    from services.transit_alert_service import SCOPE_STOP, TransitAlert

    profile = UserProfile()
    profile.checkout_settings.last_tasks_date = date.today().isoformat()

    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"):
        panel = CheckoutPanelWidget(
            master=root, profile=profile, on_dock_toggle=lambda: None, on_close=lambda: None, is_floating=is_floating
        )
        try:
            dep_dt = datetime.now() + timedelta(minutes=12, seconds=18)
            line_alert = TransitAlert("ems-11123", "ding", "Linie 4: Umleitung", text="Über den Kuhberg.", lines=frozenset({"4"}), line_ids=frozenset({"87004"}))
            stop_alert = TransitAlert("ems-1", "ding", "Ehinger Tor: Einschränkungen", scope=SCOPE_STOP, valid_from=date(2026, 8, 1))
            dep = TransitDeparture(
                stop_id="9001350", stop_name="Ulm Ehinger Tor", line="4", destination="Wiblingen", mot_type="Bus",
                planned_time_str=(dep_dt - timedelta(minutes=4)).strftime("%H:%M"), real_time_str=dep_dt.strftime("%H:%M"),
                delay_minutes=4, platform="D", countdown_minutes=12, raw_datetime=dep_dt,
                line_id="87004", operator="SWU", delay_seconds=258, realtime_source="swu", alerts=[line_alert],
            )
            plain = TransitDeparture(
                stop_id="9001350", stop_name="Ulm Ehinger Tor", line="2", destination="Kuhberg", mot_type="Tram",
                planned_time_str=dep_dt.strftime("%H:%M"), real_time_str=dep_dt.strftime("%H:%M"),
                delay_minutes=0, platform="C", countdown_minutes=12, raw_datetime=dep_dt,
            )
            panel._on_transit_data_loaded([dep, plain], alerts=[stop_alert, line_alert])

            assert panel.transit_alerts_frame.winfo_manager() == "pack"
            assert "2" in panel.transit_alerts_toggle_btn.cget("text")
            assert not panel._transit_alerts_body_shown  # collapsed by default

            def texts(widget):
                found = []
                for child in widget.winfo_children():
                    try:
                        found.append(str(child.cget("text")))
                    except Exception:
                        pass
                    found.extend(texts(child))
                return found

            rows = panel.transit_scroll.winfo_children()
            assert "⚠" in texts(rows[0]) and "⚠" not in texts(rows[1])

            panel._toggle_transit_alerts()
            assert panel._transit_alerts_expanded and panel._transit_alerts_body_shown
            shown = texts(panel.transit_alerts_frame)
            assert "Ehinger Tor: Einschränkungen" in shown and "Über den Kuhberg." in shown

            assert "SWU" in CheckoutPanelWidget._realtime_source_text(dep) and "+4:18" in CheckoutPanelWidget._realtime_source_text(dep)

            panel._on_transit_data_loaded([plain])
            assert not panel.transit_alerts_frame.winfo_manager()
        finally:
            panel.destroy()


def test_warn_open_tasks_on_quit_round_trips_through_profile():
    profile = UserProfile()
    assert profile.checkout_settings.warn_open_tasks_on_quit is False
    profile.checkout_settings.warn_open_tasks_on_quit = True
    restored = UserProfile.from_dict(profile.to_dict())
    assert restored.checkout_settings.warn_open_tasks_on_quit is True


def test_quit_confirmation_for_open_checkout_tasks():
    from datetime import date
    from types import SimpleNamespace

    from ui.app import SupportCockpitApp

    def fake_app(warn_enabled: bool, all_done: bool, checkout_visible: bool = False):
        profile = UserProfile()
        profile.checkout_settings.last_tasks_date = date.today().isoformat()
        profile.checkout_settings.warn_open_tasks_on_quit = warn_enabled
        if all_done:
            for t in profile.checkout_settings.recurring_tasks:
                t["done"] = True
        calls = []
        app = SimpleNamespace(
            profile=profile,
            _is_checkout_visible=checkout_visible,
            _e2e_shutting_down=False,
            cockpit_view=SimpleNamespace(save_sash_widths=lambda: calls.append("sash")),
            storage_service=SimpleNamespace(
                save_profile=lambda p: calls.append("save_profile"),
                flush_all_saves=lambda: calls.append("flush"),
            ),
            tray_service=SimpleNamespace(stop=lambda: calls.append("tray_stop")),
            calls=calls,
        )
        app.is_view_built = lambda _v: False
        app.winfo_viewable = lambda: True
        app.state = lambda: "normal"
        app.show_checkout_panel = lambda: calls.append("show_checkout")
        app.destroy = lambda: calls.append("destroy")
        app._confirm_quit_with_open_checkout_tasks = lambda: SupportCockpitApp._confirm_quit_with_open_checkout_tasks(app)  # type: ignore[arg-type]
        return app

    # 1. Setting disabled -> quits immediately without confirmation dialog
    app_off = fake_app(warn_enabled=False, all_done=False)
    with patch("ui.dialogs.confirm_dialog.ask_confirmation") as ask_mock:
        SupportCockpitApp.on_quit_app(app_off)  # type: ignore[arg-type]
        assert not ask_mock.called
        assert "destroy" in app_off.calls

    # 2. Setting enabled, all tasks done -> quits immediately without confirmation dialog
    app_done = fake_app(warn_enabled=True, all_done=True)
    with patch("ui.dialogs.confirm_dialog.ask_confirmation") as ask_mock:
        SupportCockpitApp.on_quit_app(app_done)  # type: ignore[arg-type]
        assert not ask_mock.called
        assert "destroy" in app_done.calls

    # 3. Setting enabled, open tasks remain, user cancels -> aborts quit and opens checkout panel
    app_cancel = fake_app(warn_enabled=True, all_done=False, checkout_visible=False)
    with patch("ui.dialogs.confirm_dialog.ask_confirmation", return_value=False) as ask_mock:
        SupportCockpitApp.on_quit_app(app_cancel)  # type: ignore[arg-type]
        assert ask_mock.called
        assert "show_checkout" in app_cancel.calls
        assert "destroy" not in app_cancel.calls

    # 4. Setting enabled, open tasks remain, user confirms -> proceeds to quit
    app_confirm = fake_app(warn_enabled=True, all_done=False, checkout_visible=False)
    with patch("ui.dialogs.confirm_dialog.ask_confirmation", return_value=True) as ask_mock:
        SupportCockpitApp.on_quit_app(app_confirm)  # type: ignore[arg-type]
        assert ask_mock.called
        assert "show_checkout" not in app_confirm.calls
        assert "destroy" in app_confirm.calls


def test_big_countdown_setting_is_off_by_default_and_survives_a_roundtrip():
    profile = UserProfile()
    assert profile.checkout_settings.big_countdown_enabled is False
    profile.checkout_settings.big_countdown_enabled = True
    restored = UserProfile.from_dict(profile.to_dict())
    assert restored.checkout_settings.big_countdown_enabled is True


def test_big_countdown_takes_the_place_of_the_departure_list_while_a_trip_is_selected(root):
    from datetime import datetime, timedelta

    from constants import (
        COLOR_MUTED_LABEL,
        COLOR_TRANSIT_COUNTDOWN_OK,
        COLOR_TRANSIT_COUNTDOWN_URGENT,
        COLOR_TRANSIT_COUNTDOWN_WARN,
    )
    from services.ding_transit_service import TransitDeparture

    def make_profile(enabled: bool) -> UserProfile:
        profile = UserProfile()
        cs = profile.checkout_settings
        cs.alarm_enabled = False
        cs.big_countdown_enabled = enabled
        cs.walk_time_minutes, cs.buffer_time_minutes = 4, 1  # walk starts 5 min before departure
        cs.logout_time_minutes, cs.pack_time_minutes = 3, 2
        return profile

    dep_dt = datetime.now().replace(microsecond=0) + timedelta(minutes=45)
    deps = [
        TransitDeparture(
            stop_id="1", stop_name="Stop", line="5", destination=f"Ziel {i}", mot_type="Bus",
            planned_time_str=(dep_dt + timedelta(minutes=i)).strftime("%H:%M"),
            real_time_str=(dep_dt + timedelta(minutes=i)).strftime("%H:%M"),
            delay_minutes=0, platform="", countdown_minutes=45 + i, raw_datetime=dep_dt + timedelta(minutes=i),
        )
        for i in range(3)
    ]
    walk_dt = dep_dt - timedelta(minutes=5)

    def packed(widget) -> bool:
        # A CTkScrollableFrame is packed through its wrapper
        return bool(getattr(widget, "_parent_frame", widget).winfo_manager())

    with patch.object(CheckoutPanelWidget, "refresh_transit_data"), \
         patch.object(CheckoutPanelWidget, "refresh_weather_data"), \
         patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"), \
         patch("ui.widgets.checkout_panel.get_icon", return_value=None):
        for floating in (False, True):
            panel = _build_panel(root, make_profile(True), floating=floating)
            try:
                panel._on_transit_data_loaded(deps)
                assert not panel._countdown_shown
                assert packed(panel.transit_scroll) and not packed(panel.transit_countdown_frame)

                panel._on_departure_double_clicked(deps[0])
                assert panel._countdown_shown and panel._countdown_job is not None
                assert packed(panel.transit_countdown_frame) and not packed(panel.transit_scroll)
                # A refresh keeps the countdown in place
                panel._on_transit_data_loaded(deps)
                assert packed(panel.transit_countdown_frame) and not packed(panel.transit_scroll)

                timer, caption = panel.transit_countdown_lbl, panel.transit_countdown_caption_lbl
                panel._update_countdown_display(now=walk_dt - timedelta(hours=1, minutes=5))
                assert timer.cget("text") == "1:05:00"
                panel._update_countdown_display(now=walk_dt - timedelta(minutes=10, seconds=1))
                assert timer.cget("text") == "10:01" and timer.cget("text_color") == COLOR_TRANSIT_COUNTDOWN_OK
                panel._update_countdown_display(now=walk_dt - timedelta(minutes=10))
                assert timer.cget("text") == "10:00" and timer.cget("text_color") == COLOR_TRANSIT_COUNTDOWN_WARN
                panel._update_countdown_display(now=walk_dt - timedelta(minutes=3))
                assert timer.cget("text") == "03:00" and timer.cget("text_color") == COLOR_TRANSIT_COUNTDOWN_URGENT
                normal_caption = caption.cget("text")
                panel._update_countdown_display(now=walk_dt + timedelta(seconds=20))
                assert timer.cget("text") == "00:00" and timer.cget("text_color") == COLOR_TRANSIT_COUNTDOWN_URGENT
                assert caption.cget("text") != normal_caption
                panel._update_countdown_display(now=dep_dt + timedelta(seconds=1))
                assert timer.cget("text_color") == COLOR_MUTED_LABEL
                assert walk_dt.strftime("%H:%M") in panel.transit_countdown_sub_lbl.cget("text")

                panel._clear_selected_departure()
                assert not panel._countdown_shown and panel._countdown_job is None
                assert packed(panel.transit_scroll) and not packed(panel.transit_countdown_frame)

                # Switching the option off in the profile brings the list back at once
                panel._on_departure_double_clicked(deps[1])
                assert panel._countdown_shown
                panel.rebind_profile(make_profile(False))
                assert not panel._countdown_shown and packed(panel.transit_scroll)
            finally:
                panel.destroy()

        panel = _build_panel(root, make_profile(False), floating=False)
        try:
            panel._on_transit_data_loaded(deps)
            panel._on_departure_double_clicked(deps[0])
            assert not panel._countdown_shown and panel._countdown_job is None
            assert packed(panel.transit_scroll) and not packed(panel.transit_countdown_frame)
        finally:
            panel.destroy()


@pytest.mark.parametrize(
    "text, expected",
    [("", (2027, 1, 4)), ("4.1.", (2027, 1, 4)), ("30.12", (2026, 12, 30)), ("28.12.26", (2026, 12, 28)), ("28.12.2026", (2026, 12, 28))],
)
def test_parse_break_date_accepts_common_formats(text, expected):
    from datetime import date

    assert CheckoutPanelWidget._parse_break_date(text, date(2027, 1, 4)) == date(*expected)


@pytest.mark.parametrize("text", ["gestern", "31.02.2026", "28", "28.13."])
def test_parse_break_date_rejects_invalid(text):
    from datetime import date

    with pytest.raises(ValueError):
        CheckoutPanelWidget._parse_break_date(text, date(2027, 1, 4))


@pytest.mark.parametrize("floating", [False, True])
def test_break_form_adds_a_task_and_keeps_invalid_input(root, floating):
    profile = UserProfile()
    with (
        patch.object(CheckoutPanelWidget, "refresh_transit_data"),
        patch.object(CheckoutPanelWidget, "refresh_weather_data"),
        patch.object(CheckoutPanelWidget, "_schedule_next_transit_refresh"),
    ):
        panel = _build_panel(root, profile, floating=floating)
    persisted = []
    panel.on_persist_callback = lambda: persisted.append(True)
    try:
        # End before start: nothing is added and the input stays
        panel.break_date_entry.insert(0, "28.12.2025")
        panel.break_from_entry.insert(0, "1230")
        panel.break_to_entry.insert(0, "12")
        panel._on_add_break()
        assert profile.checkout_settings.dated_tasks == []
        assert panel.break_from_entry.get() == "1230"
        assert panel.break_to_entry.cget("border_color") == COLOR_DANGER

        panel.break_to_entry.delete(0, "end")
        panel.break_to_entry.insert(0, "13:00")
        panel._on_add_break()
        (task,) = profile.checkout_settings.dated_tasks
        assert "28.12.2025" in task["text"] and "12:30–13:00" in task["text"]
        assert task["carry_over"] is True
        assert persisted
        assert [e.get() for e in (panel.break_date_entry, panel.break_from_entry, panel.break_to_entry)] == ["", "", ""]
        assert panel.break_to_entry.cget("border_color") != COLOR_DANGER
    finally:
        panel.destroy()
