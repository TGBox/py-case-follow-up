from datetime import datetime
import logging
import os
import threading
import time
from typing import TYPE_CHECKING, Any, cast
import customtkinter as ctk

from config import AppConfig
from enums import LayoutMode, get_layout_display, get_layout_val_from_display, LAYOUT_DISPLAY, UrgencyLevel
from models.case import Case
from models.customer import Customer
from models.schema import QuestionSchema
from models.export_template import ExportTemplate
from models.profile import Colleague
from constants import (
    APP_DEFAULT_GEOMETRY,
    APP_MIN_HEIGHT,
    APP_MIN_WIDTH,
    APP_WINDOW_TITLE,
    BTN_WIDTH_CHECKOUT,
    BTN_WIDTH_FULLSCREEN,
    BTN_WIDTH_HELP,
    BTN_WIDTH_NEW_CASE,
    BTN_WIDTH_ON_CALL,
    BTN_WIDTH_QUIT,
    BTN_WIDTH_SM,
    BTN_WIDTH_USER,
    BTN_WIDTH_XS,
    COLOR_BELL_BTN,
    COLOR_BELL_BTN_HOVER,
    COLOR_BOARD_REMIND,
    COLOR_COMPLETED_GRAY,
    COLOR_MUTED_GRAY_FG,
    COLOR_MUTED_GRAY_HOVER,
    COLOR_MUTED_LABEL,
    COLOR_ON_CALL_ACTIVE,
    COLOR_ON_CALL_ACTIVE_HOVER,
    COLOR_QUIT_BTN,
    COLOR_QUIT_BTN_HOVER,
    COLOR_SPLASH_BG,
    COLOR_SPLASH_BORDER,
    COLOR_SUCCESS,
    COLOR_THEME_BTN,
    COLOR_ON_MUTED_TEXT,
    COLOR_USER_BTN_HOVER,
    COLOR_USER_BTN_TEXT,
    COMBO_WIDTH_DATENAUSTAUSCH,
    COMBO_WIDTH_LAYOUT,
    COMBO_WIDTH_MORE_ACTIONS,
    COMBO_WIDTH_STAMMDATEN,
    COMBO_WIDTH_VORLAGEN,
    CHECKOUT_DEFAULT_UNIFORM_TIME,
    CHECKOUT_DEFAULT_WIDTH,
    CHECKOUT_FLOATING_DEFAULT_HEIGHT,
    CHECKOUT_FLOATING_DEFAULT_WIDTH,
    CHECKOUT_MODE_WEEKDAYS,
    CHECKOUT_POLL_INTERVAL_MS,
    CHECKOUT_QUIT_WARN_MAX_TASKS,
    CORNER_RADIUS_CARD,
    DEFAULT_BACKUP_ZIP_FILENAME,
    DEFAULT_FONT_SCALE,
    DEFAULT_LANGUAGE,
    DEFAULT_FOLLOWUP_REPEAT_MINUTES,
    DEFAULT_NTFY_DIGEST_ENABLED,
    DEFAULT_NTFY_DIGEST_MINUTES,
    DEFAULT_NTFY_IDLE_MINUTES,
    DEFAULT_NTFY_RESPONSE_TOPIC_SUFFIX,
    DEFAULT_NTFY_SERVER_URL,
    DEFAULT_SHORTCUT_VIEW_ANALYTICS,
    DEFAULT_USER_COLOR,
    NTFY_ACTION_SNOOZE_MINUTES,
    QUICK_CAPTURE_HOTKEY,
    QUICK_CAPTURE_POLL_MS,
    NTFY_CMD_PREFIX_ACK,
    NTFY_CMD_PREFIX_SNOOZE,
    NTFY_CMD_PREFIX_STANDBY,
    NTFY_CMD_PREFIX_TAKE,
    NTFY_CMD_SEPARATOR,
    FILE_EXT_ZIP,
    FOLLOWUP_CHECK_INITIAL_DELAY_MS,
    FOLLOWUP_CHECK_INTERVAL_MS,
    FONT_SCALE_MAX,
    FONT_SCALE_MIN,
    FONT_SCALE_STEP,
    FONT_SIZE_BODY,
    FONT_SIZE_SPLASH,
    FONT_SIZE_SUBTITLE,
    HOURLY_SCORING_INTERVAL_SECONDS,
    MENU_BAR_HEIGHT,
    NTFY_EVENT_FOLLOWUP,
    NTFY_EVENT_HANDOVER,
    NTFY_EVENT_NOTE,
    NTFY_EVENT_PRIO1,
    NTFY_PRIO_DEFAULT,
    NTFY_PRIO_HIGH,
    NTFY_PRIO_MAX,
    OPEN_CASE_POLL_INTERVAL_MS,
    PAD_3,
    PAD_CONTAINER,
    PAD_GAP,
    PAD_LG,
    SECONDS_PER_MINUTE,
    PAD_MD,
    PAD_SM,
    PAD_SPLASH_ICON,
    PAD_SPLASH_MSG,
    PAD_SPLASH_TITLE,
    PAD_XS,
    SPLASH_DIMENSIONS,
    THEME_DARK,
    THEME_LIGHT,
    TOAST_SNIPPET_MACRO_TITLE,
    TOAST_SNIPPET_NO_FOCUS,
    UNLOCK_NOTIFICATION_CHECK_INTERVAL_MS,
    WIKI_STARTUP_SYNC_DELAY_MS,
    WINDOW_STATE_ICONIC,
    WINDOW_STATE_NORMAL,
    WINDOW_STATE_ZOOMED,
    BTN_WIDTH_UPDATE_BANNER,
    COLOR_UPDATE_BANNER_BG,
    COLOR_UPDATE_BANNER_TEXT,
    UPDATE_CHECK_INITIAL_DELAY_MS,
    UPDATE_CHECK_INTERVAL_MS,
    UPDATE_CHECK_POLL_MS,
    UPDATE_CHECK_REPO_URL,
    WINDOW_RESTORE_REVEAL_MAX_MS,
    WINDOW_RESTORE_REVEAL_MIN_MS,
    get_localized_menu_options_datenaustausch,
    COLOR_ICON_WHITE,
    HEADER_BREAKPOINT_COMPACT,
    MIN_WINDOW_VISIBLE_DIM,
    ICON_KEY_BELL,
    ICON_KEY_CHECKOUT,
    ICON_KEY_FULLSCREEN,
    ICON_KEY_HELP,
    ICON_KEY_ON_CALL,
    ICON_KEY_QUIT,
    ICON_KEY_THEME,
    ICON_KEY_USER,
    ICON_KEY_WINDOWED,
    ICON_SIZE_HEADER,
    ICON_SIZE_MENU_BRAND,
    ICON_SIZE_SPLASH,
    TOOLTIP_SHORT_DELAY_MS,
    get_localized_menu_options_stammdaten,
    get_localized_menu_options_vorlagen,
)

from utils.icon_utils import get_app_icon_ctk, get_icon
from utils.ui_utils import apply_app_icon, set_windows_app_user_model_id

from services.storage_service import StorageService
from services.scoring_service import ScoringService
from services.attachment_service import AttachmentService
from services.wiki_sync_service import WikiSyncService
from services.export_service import ExportService
from services.p2p_sync_service import P2PSyncService
from services.search_service import SearchService
from services.customer_service import CustomerService
from services.tray_service import TrayService
from services.global_hotkey_service import GlobalHotkeyService
from services.reminder_policy import should_notify_due
from services.instance_service import HEARTBEAT_INTERVAL_SECONDS, InstanceService, build_case_uri
from services.i18n_service import tr
from services import update_check_service

from ui.views.cockpit_view import CockpitView
from ui.views.board_view import BoardView
from ui.views.table_view import TableView

from ui.widgets.toast_notification import ToastNotification
from ui.widgets.checkout_panel import CheckoutFloatingWindow, CheckoutPanelWidget
from ui.app_dialogs import DialogLaunchersMixin

if TYPE_CHECKING:
    from ui.views.analytics_view import AnalyticsView

logger = logging.getLogger("SupportCockpit")

LAYOUT_VALUES = (
    LayoutMode.COCKPIT.value,
    LayoutMode.BOARD.value,
    LayoutMode.TABLE.value,
    LayoutMode.ANALYTICS.value,
)


def _followup_repeat_minutes(app: Any) -> int:
    """Minutes between repeated reminders for still-due follow-ups (0 = off)."""
    settings = getattr(getattr(app, "profile", None), "reminder_settings", None)
    value = getattr(settings, "followup_repeat_minutes", DEFAULT_FOLLOWUP_REPEAT_MINUTES)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return DEFAULT_FOLLOWUP_REPEAT_MINUTES
    return value


class SupportCockpitApp(DialogLaunchersMixin, ctk.CTk):
    def __init__(self, config: AppConfig):
        # Deactivate CustomTkinter's internal header manipulation which causes multiple withdraw/update/deiconify cycles on Windows.
        # This is a private/undocumented CTk class attribute that doesn't exist in
        # customtkinter's own stubs, hence the pyright suppression (setattr() used
        # to hide this from pyright entirely, but plain attribute assignment is
        # clearer and ruff's B010 flags setattr() with a constant name anyway).
        ctk.CTk._deactivate_windows_window_header_manipulation = True  # pyright: ignore[reportAttributeAccessIssue]

        self.app_config = config

        # Initialize Services & Profile before super().__init__() so font scaling
        # can be configured globally in CustomTkinter before creating the root window,
        # preventing CustomTkinter from clamping window dimensions to initial unmapped size.
        self.storage_service = StorageService(self.app_config)
        self.profile = self.storage_service.load_profile()
        self.storage_service.apply_profile_paths(self.profile)
        font_scale = getattr(self.profile.ui_settings, "font_scale", DEFAULT_FONT_SCALE)
        ctk.set_widget_scaling(font_scale)

        set_windows_app_user_model_id()

        super().__init__()
        # Immediately withdraw to prevent any brief flash of unrendered/half-configured layout
        self.withdraw()

        # Set Theme
        theme_mode = self.profile.ui_settings.theme
        ctk.set_appearance_mode(theme_mode)

        # Configure Window
        from services.i18n_service import tr
        self.title(tr("app.window_title", APP_WINDOW_TITLE))
        self.geometry(APP_DEFAULT_GEOMETRY)
        self.minsize(APP_MIN_WIDTH, APP_MIN_HEIGHT)
        self._set_scaled_min_max()
        # Only after geometry(): on Windows iconbitmap() creates the native window right
        # away, at the size known so far. A hidden window ignores later size changes, so
        # an earlier call would leave it at the 200x200 default until it is shown.
        apply_app_icon(self, set_default=True)
        # No wm state here: "zoomed" maps the window on Windows just like
        # deiconify does. The window stays hidden for the whole of the build
        # below and is shown by _reveal_window() at the very end.

        self.apply_windows_theme(theme_mode == THEME_DARK)

        # The splash is a window of its own, not an overlay inside this one.
        # An overlay can only ever cover the main window, never keep it from
        # being drawn: Tk stacks siblings in creation order, CustomTkinter
        # redraws while the menu bar is being built, and uncovering forces a
        # repaint of everything underneath. A separate window sidesteps all of
        # that - the main window simply stays hidden until it is complete.
        self.splash_window: ctk.CTkToplevel | None = None
        self._show_splash_window()

        self._initial_map_done = False
        self.bind("<Map>", self._on_initial_window_mapped, add="+")

        self.customer_service = CustomerService(self.storage_service)
        self.scoring_service = ScoringService(self.profile.scoring_matrix)
        self.attachment_service = AttachmentService(self.app_config)
        self.wiki_service = WikiSyncService(self.app_config, self.profile.wiki_settings)
        self.export_service = ExportService(self.storage_service)
        self.p2p_service = P2PSyncService(self.storage_service)
        from services.calendar_email_service import CalendarEmailService
        self.calendar_email_service = CalendarEmailService(self.app_config.workspace_dir)
        from services.deep_search_service import DeepSearchService
        self.deep_search_service = DeepSearchService(self.app_config.workspace_dir)
        from services.snippet_service import SnippetService
        self.snippet_service = SnippetService(self.app_config.workspace_dir)

        # Load Working Data
        self.cases: list[Case] = []
        self.customers: list[Customer] = []
        self.schemas: list[QuestionSchema] = []
        self.templates: list[ExportTemplate] = []
        self.colleagues: list[Colleague] = []
        self.active_case: Case | None = None
        self.search_query: str = ""

        self.load_all_data()

        from services.i18n_service import get_i18n
        get_i18n().current_language = getattr(self.profile.ui_settings, "language", DEFAULT_LANGUAGE)
        get_i18n().register_listener(self.on_language_changed)

        # Build UI Structure
        self.menu_frame: ctk.CTkFrame | None = None
        self.create_menu_bar()

        self.checkout_panel: Any = None
        self.checkout_floating_window: Any = None
        self._is_checkout_visible: bool = False
        self._auto_opened_today: str = ""

        self.container_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.container_frame.pack(fill="both", expand=True, padx=PAD_CONTAINER, pady=PAD_CONTAINER)

        self.docked_checkout_frame = ctk.CTkFrame(
            self,
            fg_color="transparent",
            width=getattr(self.profile.checkout_settings, "panel_width", CHECKOUT_DEFAULT_WIDTH),
        )

        self.after(CHECKOUT_POLL_INTERVAL_MS, self._check_checkout_auto_open)

        # Views are built on first use (see _get_view); only the layout the
        # user actually starts in is created during startup.
        self._views: dict[str, Any] = {}

        self.active_view = None
        self._active_layout: str = LayoutMode.COCKPIT.value
        self.switch_layout(get_layout_display(self.profile.ui_settings.default_layout))

        # Geometry tracking for multi-monitor positioning
        self._last_geometry: tuple[int, int, int, int] | None = None
        # What the window looked like the last time it was on screen, so that
        # coming back from the tray (or the taskbar) restores exactly that
        # instead of whatever Tk's deiconify makes of it. The app starts
        # maximized, so that is the state to return to until the user changes it.
        self._restore_state: str = WINDOW_STATE_ZOOMED
        self._restore_geometry: str | None = None
        self._restore_fullscreen: bool = False
        self.bind("<Configure>", self._on_window_configure, add="+")

        # Team Presence Auto-Coupling (Stufe 5)
        self._auto_absence_set: bool = False
        self._saved_absence_reason: str = ""

        # System Tray Service
        self.tray_service = TrayService()
        self.tray_service.start(
            on_restore=self._on_restore_from_tray,
            on_quit=self._on_quit_from_tray,
            on_toggle_on_call=self._on_toggle_on_call_from_tray,
            is_on_call_active=self.is_on_call_active,
            on_quick_capture=self._on_quick_capture_from_tray,
            on_toggle_checkout=self._on_toggle_checkout_from_tray,
            is_checkout_visible=lambda: bool(getattr(self, "_is_checkout_visible", False)),
        )

        # Register Shortcuts & Lifecycle
        self.register_shortcuts()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Startup Wiki Sync in background thread if enabled
        if self.profile.wiki_settings.sync_on_startup:
            def _on_startup_sync_done(success: bool, msg: str):
                def _update_ui():
                    if self.is_view_built(LayoutMode.COCKPIT.value) and hasattr(self.cockpit_view, "wiki_widget"):
                        self.cockpit_view.wiki_widget.on_sync_finished(success, msg)
                self.after(0, _update_ui)

            self.after(WIKI_STARTUP_SYNC_DELAY_MS, lambda: self.wiki_service.sync_from_bookstack_async(callback=_on_startup_sync_done))

        # Scoring Timer (every hour) & Followup Timer
        self.schedule_hourly_scoring()
        self.after(FOLLOWUP_CHECK_INITIAL_DELAY_MS, self.check_due_followups)

        # Notification hand-off: a clicked Windows toast starts a second process
        # that drops the case id in the workspace and exits again (see
        # services/instance_service.py). main.py hands the lock it already holds
        # over here; without one the app simply never receives a hand-off.
        self.instance_service: InstanceService | None = getattr(self, "instance_service", None)
        self._poll_open_case_request()

        # Mobile Remote Control & Action Buttons (Stufe 6)
        self.ntfy_listener: Any | None = None
        self._sync_ntfy_remote_control_listener()

        # Global quick-capture hotkey (Windows): works while the window sits in the tray.
        self._global_hotkey: GlobalHotkeyService | None = None
        self._hotkey_poll_id: str | None = None
        self._start_quick_capture_hotkey()

        # Workstation Unlock Notification
        self._was_workstation_locked: bool = False
        self._unlock_check_timer_id: str | None = None
        self.after(UNLOCK_NOTIFICATION_CHECK_INTERVAL_MS, self._check_workstation_unlock_state)

        # Update check: banner when GitHub master carries a newer version.
        self.current_version: str | None = update_check_service.get_current_version()
        self.latest_version: str | None = None
        self.update_banner: ctk.CTkFrame | None = None
        self._update_banner_dismissed_for: str | None = None
        self._update_check_future: Any | None = None
        self._update_check_timer_id: str | None = self.after(UPDATE_CHECK_INITIAL_DELAY_MS, self._start_update_check)

        # Everything is built: close the splash window and show the real one.
        # Nothing of it has been on screen before this point.
        self.update_idletasks()
        self._close_splash_window()
        self._reveal_window(theme_mode == THEME_DARK)
        self._restore_checkout_panel()

    def _on_window_configure(self, event=None):
        # A binding on the root fires for the <Configure> of every descendant
        # as well. Only the window's own geometry matters here; running the
        # state/geometry queries and the header measurement a few hundred
        # times per relayout cascade (restore, maximize, sash drag) was pure
        # overhead.
        if event is not None and getattr(event, "widget", self) is not self:
            return
        try:
            if self.state() != "iconic" and self.winfo_viewable():
                x, y, w, h = self.winfo_x(), self.winfo_y(), self.winfo_width(), self.winfo_height()
                if x > -30000 and y > -30000 and w > 100 and h > 100:
                    self._last_geometry = (x, y, w, h)
                    self._update_header_responsive(w)
                    self._remember_window_state()
        except Exception:
            pass

    def _remember_window_state(self) -> None:
        """Records state (maximized/normal/fullscreen) and normal size of the visible window."""
        try:
            if not self.winfo_viewable():
                return
            state = self.state()
            if state not in (WINDOW_STATE_ZOOMED, WINDOW_STATE_NORMAL):
                return
            self._restore_fullscreen = bool(getattr(self, "_is_fullscreen", False))
            if self._restore_fullscreen:
                # Fullscreen geometry is the screen; the state underneath is
                # already kept in _pre_fullscreen_state by toggle_fullscreen().
                return
            self._restore_state = state
            if state == WINDOW_STATE_NORMAL:
                # Only real on-screen positions; a minimizing window briefly
                # reports Windows' off-screen parking spot (-32000).
                if self.winfo_x() > -30000 and self.winfo_y() > -30000:
                    self._restore_geometry = self.geometry()
        except Exception:
            pass

    def _apply_remembered_window_state(self) -> None:
        """Re-applies what _remember_window_state() recorded, after the window was shown again."""
        try:
            if getattr(self, "_restore_fullscreen", False):
                self.attributes("-fullscreen", True)
                self._is_fullscreen = True
                self._update_fullscreen_button()
            elif getattr(self, "_restore_state", WINDOW_STATE_ZOOMED) == WINDOW_STATE_ZOOMED:
                self.state(WINDOW_STATE_ZOOMED)
            else:
                self.state(WINDOW_STATE_NORMAL)
                geom = getattr(self, "_restore_geometry", None)
                if geom:
                    self.geometry(geom)
        except Exception as e:
            logger.warning(f"Could not restore previous window state: {e}")

    def _show_splash_window(self) -> None:
        """Opens the small startup window shown while the main window is built."""
        from services.i18n_service import tr

        try:
            win = ctk.CTkToplevel(self)
            win.withdraw()
            win.overrideredirect(True)
            width, height = SPLASH_DIMENSIONS
            x = (win.winfo_screenwidth() - width) // 2
            y = (win.winfo_screenheight() - height) // 2
            win.geometry(f"{width}x{height}+{x}+{y}")

            frame = ctk.CTkFrame(win, fg_color=COLOR_SPLASH_BG, border_width=1, border_color=COLOR_SPLASH_BORDER)
            frame.pack(fill="both", expand=True)

            splash_icon = get_app_icon_ctk(ICON_SIZE_SPLASH)
            self._splash_icon_image = splash_icon
            if splash_icon is not None:
                self.splash_icon_lbl = ctk.CTkLabel(frame, text="", image=splash_icon)
                self.splash_icon_lbl.pack(pady=PAD_SPLASH_ICON)
            else:
                self.splash_icon_lbl = None

            self.splash_title_lbl = ctk.CTkLabel(frame, text=tr("splash.title", "HissTory"), font=ctk.CTkFont(size=FONT_SIZE_SPLASH, weight="bold"), text_color=COLOR_SPLASH_BORDER)
            self.splash_title_lbl.pack(pady=PAD_SPLASH_TITLE)
            self.splash_msg_lbl = ctk.CTkLabel(frame, text=tr("splash.loading", "⏳ Anwendungsdaten und Layouts werden geladen..."), font=ctk.CTkFont(size=FONT_SIZE_BODY), text_color=COLOR_MUTED_LABEL)
            self.splash_msg_lbl.pack(pady=PAD_SPLASH_MSG)

            win.deiconify()
            win.attributes("-topmost", True)
            # A full update(), not just update_idletasks(): the splash has to be
            # on screen before the build below blocks the event loop.
            win.update()
            self.splash_window = win
        except Exception as err:
            logger.warning(f"Could not show splash window: {err}")
            self.splash_window = None

    def _close_splash_window(self) -> None:
        if self.splash_window is None:
            return
        try:
            self.splash_window.destroy()
        except Exception:
            pass
        self.splash_window = None

    def _reveal_window(self, dark: bool) -> None:
        """Shows the main window, complete, for the first time."""
        try:
            self.deiconify()
        except Exception:
            pass
        self._maximize_window()
        apply_app_icon(self)
        # Re-applied after mapping: the dark title bar is a window-manager
        # attribute, and the handle only becomes meaningful once the window exists.
        self.apply_windows_theme(dark)
        try:
            self.focus_force()
        except Exception:
            pass
        # A full update(), not just update_idletasks(): maximizing is carried out
        # by the window manager and comes back as an event, which the idle queue
        # alone never processes.
        try:
            self.update()
        except Exception:
            self.update_idletasks()
        if not getattr(self, "_initial_map_done", False):
            self._maximize_window()
            self._initial_map_done = True

    def load_all_data(self):
        self.cases = self.storage_service.load_cases()
        self.customers = self.storage_service.load_customers()
        self.schemas = self.storage_service.load_schemas()
        self.templates = self.storage_service.load_templates()
        self.colleagues = self.storage_service.load_colleagues()

        # Update scoring on open cases
        for c in self.cases:
            if not c.workflow_status.is_completed:
                self.scoring_service.update_case_scoring(c)

    def on_language_changed(self, lang_code: str):
        self.title(tr("app.window_title", APP_WINDOW_TITLE))
        self.create_menu_bar()
        self._refresh_update_banner()
        # Only views that were actually built need relabelling - one created
        # later picks up the new language on construction anyway.
        for view in list(getattr(self, "_views", {}).values()):
            if hasattr(view, "refresh_ui_labels"):
                view.refresh_ui_labels()
        self.refresh_views(force_all=True)

    def create_menu_bar(self):
        from services.i18n_service import tr
        if hasattr(self, "menu_frame") and self.menu_frame and self.menu_frame.winfo_exists():
            self.menu_frame.destroy()

        self.menu_frame = ctk.CTkFrame(self, height=MENU_BAR_HEIGHT, corner_radius=CORNER_RADIUS_CARD)
        if hasattr(self, "container_frame") and self.container_frame and self.container_frame.winfo_exists():
            self.menu_frame.pack(fill="x", side="top", padx=PAD_LG, pady=(PAD_LG, PAD_MD), before=self.container_frame)
        else:
            self.menu_frame.pack(fill="x", side="top", padx=PAD_LG, pady=(PAD_LG, PAD_MD))
        menu_frame = self.menu_frame

        # App Title
        brand_icon = get_app_icon_ctk(ICON_SIZE_MENU_BRAND)
        self._menu_brand_icon = brand_icon
        ctk.CTkLabel(
            menu_frame,
            text=tr("menu.title", " HissTory "),
            image=brand_icon,
            compound="left",
            font=ctk.CTkFont(size=FONT_SIZE_SUBTITLE, weight="bold"),
        ).pack(side="left", padx=PAD_LG, pady=PAD_SM)

        # Layout Switcher
        ctk.CTkLabel(menu_frame, text=tr("menu.layout", "Layout:")).pack(side="left", padx=(PAD_LG, PAD_CONTAINER), pady=PAD_SM)
        self.layout_combo = ctk.CTkOptionMenu(
            menu_frame,
            values=list(LAYOUT_DISPLAY.values()),
            command=self.switch_layout,
            width=COMBO_WIDTH_LAYOUT,
        )
        self.layout_combo.set(get_layout_display(self.profile.ui_settings.default_layout))
        self.layout_combo.pack(side="left", padx=PAD_CONTAINER, pady=PAD_SM)

        # Action Buttons
        new_btn = ctk.CTkButton(menu_frame, text=tr("menu.new_case", "+ Neuer Fall (Strg+N)"), command=self.open_new_case_dialog, width=BTN_WIDTH_NEW_CASE, fg_color=COLOR_SUCCESS)
        new_btn.pack(side="left", padx=PAD_3, pady=PAD_SM)

        # Grouped Dropdown 1: Stammdaten
        self.stammdaten_combo = ctk.CTkOptionMenu(
            menu_frame,
            values=get_localized_menu_options_stammdaten(),
            command=self._on_stammdaten_selected,
            width=COMBO_WIDTH_STAMMDATEN,
        )
        self.stammdaten_combo.set(tr("menu.master_data", "⚙ Stammdaten"))
        self.stammdaten_combo.pack(side="left", padx=PAD_3, pady=PAD_SM)

        # Grouped Dropdown 2: Vorlagen & Formulare
        self.vorlagen_combo = ctk.CTkOptionMenu(
            menu_frame,
            values=get_localized_menu_options_vorlagen(),
            command=self._on_vorlagen_selected,
            width=COMBO_WIDTH_VORLAGEN,
        )
        self.vorlagen_combo.set(tr("menu.templates", "📄 Vorlagen & Formulare"))
        self.vorlagen_combo.pack(side="left", padx=PAD_3, pady=PAD_SM)

        # Grouped Dropdown 3: Datenaustausch
        self.datenaustausch_combo = ctk.CTkOptionMenu(
            menu_frame,
            values=get_localized_menu_options_datenaustausch(),
            command=self._on_datenaustausch_selected,
            width=COMBO_WIDTH_DATENAUSTAUSCH,
        )
        self.datenaustausch_combo.set(tr("menu.data_exchange", "🔄 Datenaustausch"))
        self.datenaustausch_combo.pack(side="left", padx=PAD_3, pady=PAD_SM)

        # Responsive Compact "More" Menu (collapsed on narrow screens)
        self.more_menu_combo = ctk.CTkOptionMenu(
            menu_frame,
            values=self._get_all_menu_options(),
            command=self._on_more_menu_selected,
            width=COMBO_WIDTH_MORE_ACTIONS,
        )
        self.more_menu_combo.set(tr("menu.more_actions", "Menü"))

        # Right side: User, Bell Badge, Help, Theme & Quit
        quit_btn = ctk.CTkButton(
            menu_frame,
            text=tr("menu.quit", "Beenden"),
            image=get_icon(ICON_KEY_QUIT, size=ICON_SIZE_HEADER),
            compound="left",
            command=self.on_quit_app,
            width=BTN_WIDTH_QUIT,
            fg_color=COLOR_QUIT_BTN,
            hover_color=COLOR_QUIT_BTN_HOVER,
        )
        quit_btn.pack(side="right", padx=PAD_GAP, pady=PAD_SM)

        theme_btn = ctk.CTkButton(
            menu_frame,
            text=tr("menu.theme", "Theme"),
            image=get_icon(ICON_KEY_THEME, size=ICON_SIZE_HEADER),
            compound="left",
            command=self.toggle_theme,
            width=BTN_WIDTH_SM,
            fg_color=COLOR_THEME_BTN,
            text_color=COLOR_ON_MUTED_TEXT,
        )
        theme_btn.pack(side="right", padx=PAD_SM, pady=PAD_SM)

        # Fullscreen Toggle Button
        from ui.widgets.ctk_tooltip import CTkTooltip
        is_fs = getattr(self, "_is_fullscreen", False)
        fs_icon_key = ICON_KEY_WINDOWED if is_fs else ICON_KEY_FULLSCREEN
        self.fullscreen_btn = ctk.CTkButton(
            menu_frame,
            text="",
            image=get_icon(fs_icon_key, size=ICON_SIZE_HEADER),
            command=self.toggle_fullscreen,
            width=BTN_WIDTH_FULLSCREEN,
            fg_color=COLOR_THEME_BTN,
        )
        self.fullscreen_btn.pack(side="right", padx=PAD_SM, pady=PAD_SM)
        fs_tooltip_text = tr("menu.windowed", "Fenstermodus (F11)") if is_fs else tr("menu.fullscreen", "Vollbild (F11)")
        self.fullscreen_tooltip = CTkTooltip(
            self.fullscreen_btn,
            fs_tooltip_text,
            delay_ms=TOOLTIP_SHORT_DELAY_MS,
        )

        self.help_btn = ctk.CTkButton(
            menu_frame,
            text=tr("common.help_btn", "Hilfe"),
            image=get_icon(ICON_KEY_HELP, size=ICON_SIZE_HEADER),
            compound="left",
            command=self.open_help_dialog,
            width=BTN_WIDTH_HELP,
            fg_color=COLOR_MUTED_GRAY_FG,
            hover_color=COLOR_MUTED_GRAY_HOVER,
            text_color=COLOR_ON_MUTED_TEXT,
        )
        self.help_btn.pack(side="right", padx=PAD_SM, pady=PAD_SM)

        # On-Call / Bereitschaft Toggle Button
        is_on_call = self.is_on_call_active()
        self.on_call_btn = ctk.CTkButton(
            menu_frame,
            text="",
            image=get_icon(ICON_KEY_ON_CALL, size=ICON_SIZE_HEADER),
            command=self.toggle_on_call_mode,
            width=BTN_WIDTH_ON_CALL,
            fg_color=COLOR_ON_CALL_ACTIVE if is_on_call else COLOR_THEME_BTN,
            hover_color=COLOR_ON_CALL_ACTIVE_HOVER if is_on_call else COLOR_MUTED_GRAY_HOVER,
        )
        self.on_call_btn.pack(side="right", padx=PAD_SM, pady=PAD_SM)
        self.on_call_tooltip = CTkTooltip(
            self.on_call_btn,
            self._get_on_call_tooltip_text(is_on_call),
            delay_ms=TOOLTIP_SHORT_DELAY_MS,
        )

        # Feierabend- / Checkout-Begleiter Toggle Button
        self.checkout_btn = ctk.CTkButton(
            menu_frame,
            text="",
            image=get_icon(ICON_KEY_CHECKOUT, size=ICON_SIZE_HEADER),
            command=self.toggle_checkout_panel,
            width=BTN_WIDTH_CHECKOUT,
            fg_color=COLOR_THEME_BTN,
        )
        self.checkout_btn.pack(side="right", padx=PAD_SM, pady=PAD_SM)
        self.checkout_tooltip = CTkTooltip(
            self.checkout_btn,
            tr("checkout_panel.btn_tooltip_open", "Feierabend-Begleiter öffnen / schließen"),
            delay_ms=TOOLTIP_SHORT_DELAY_MS,
        )

        self.bell_btn = ctk.CTkButton(
            menu_frame,
            text="0",
            image=get_icon(
                ICON_KEY_BELL,
                size=ICON_SIZE_HEADER,
                light_color=COLOR_ICON_WHITE,
                dark_color=COLOR_ICON_WHITE,
            ),
            compound="left",
            command=self.open_followup_flyout,
            width=BTN_WIDTH_XS,
            fg_color=COLOR_BELL_BTN,
            hover_color=COLOR_BELL_BTN_HOVER,
        )
        self.bell_btn.pack(side="right", padx=PAD_SM, pady=PAD_SM)

        self.user_btn = ctk.CTkButton(
            menu_frame,
            text=f"{self.profile.user.name}",
            image=get_icon(ICON_KEY_USER, size=ICON_SIZE_HEADER),
            compound="left",
            font=ctk.CTkFont(weight="bold"),
            command=self.open_profile_settings_dialog,
            width=BTN_WIDTH_USER,
            fg_color="transparent",
            text_color=COLOR_USER_BTN_TEXT,
            hover_color=COLOR_USER_BTN_HOVER,
        )
        self.user_btn.pack(side="right", padx=PAD_GAP, pady=PAD_SM)

        # The menu bar was just rebuilt in wide layout, so the cached compact
        # state no longer matches the widgets. Forget it and re-apply right away
        # (once the window has a real size; before that the first <Configure> does it).
        self._header_is_compact = None
        try:
            width = self.winfo_width()
            if width > MIN_WINDOW_VISIBLE_DIM:
                self._update_header_responsive(width)
            # Die Wunschbreiten frisch gebauter CTk-Buttons stehen erst nach dem
            # naechsten Idle-Durchlauf fest; dann noch einmal nachmessen.
            self.after_idle(self._recheck_header_responsive)
        except Exception:
            pass

    def _on_stammdaten_selected(self, choice: str):
        from services.i18n_service import tr
        self.stammdaten_combo.set(tr("menu.master_data", "⚙ Stammdaten"))
        if choice.startswith("🏥"):
            self.open_customer_management_dialog()
        elif choice.startswith("👥"):
            self.open_colleague_management_dialog()
        elif choice.startswith("🧩"):
            self.open_module_tag_management_dialog()
        elif choice.startswith("🏷"):
            self.open_tag_management_dialog(initial_tab="tags")

    def _on_vorlagen_selected(self, choice: str):
        from services.i18n_service import tr
        self.vorlagen_combo.set(tr("menu.templates", "📄 Vorlagen & Formulare"))
        if choice.startswith("🛠"):
            self.open_schema_builder_dialog()
        elif choice.startswith("📄"):
            self.open_template_manager_dialog()
        elif choice.startswith("📝"):
            self.open_snippet_management_dialog()

    def _on_datenaustausch_selected(self, choice: str):
        from services.i18n_service import tr
        self.datenaustausch_combo.set(tr("menu.data_exchange", "🔄 Datenaustausch"))
        if choice.startswith("📥"):
            self.open_email_import_dialog()
        elif choice.startswith("🐍"):
            self.open_cobra_import_dialog()
        elif choice.startswith("📤"):
            self.open_export_dialog(self.active_case)
        elif choice.startswith("📦"):
            self.open_zip_export_dialog()
        elif choice.startswith("🔄"):
            self.open_p2p_dialog()

    def _get_all_menu_options(self) -> list[str]:
        return (
            get_localized_menu_options_stammdaten()
            + get_localized_menu_options_vorlagen()
            + get_localized_menu_options_datenaustausch()
        )

    def _on_more_menu_selected(self, choice: str):
        from services.i18n_service import tr
        if hasattr(self, "more_menu_combo") and self.more_menu_combo.winfo_exists():
            self.more_menu_combo.set(tr("menu.more_actions", "Menü"))
        if choice in get_localized_menu_options_stammdaten():
            self._on_stammdaten_selected(choice)
        elif choice in get_localized_menu_options_vorlagen():
            self._on_vorlagen_selected(choice)
        elif choice in get_localized_menu_options_datenaustausch():
            self._on_datenaustausch_selected(choice)


    # -------------------------------------------------------------------------
    # Checkout & Departure Companion Methods
    # -------------------------------------------------------------------------
    def _persist_profile_settings(self) -> None:
        self.storage_service.save_profile(self.profile)

    def toggle_checkout_panel(self) -> None:
        """Toggle the visibility of the checkout & departure companion panel."""
        if self._is_checkout_visible:
            self.hide_checkout_panel()
        else:
            self.show_checkout_panel()

    def _restore_checkout_panel(self) -> None:
        """Reopens the checkout companion on start if it was open last time and the user wants that."""
        settings = getattr(self.profile, "checkout_settings", None)
        if settings and (settings.always_show or (settings.remember_visibility and settings.was_open)):
            self.show_checkout_panel()

    def apply_checkout_settings(self) -> None:
        """Brings an open panel in line with freshly saved settings (new profile object, always-show)."""
        settings = self.profile.checkout_settings
        if self.checkout_panel is not None and self.checkout_panel.winfo_exists():
            self.checkout_panel.rebind_profile(self.profile)
            self.checkout_panel.set_closable(not settings.always_show)
        if settings.always_show and not self._is_checkout_visible:
            self.show_checkout_panel()

    def _remember_checkout_visibility(self, is_open: bool) -> None:
        tray = getattr(self, "tray_service", None)
        if tray is not None:
            tray.update_menu()
        settings = self.profile.checkout_settings
        if settings.was_open == is_open:
            return
        settings.was_open = is_open
        if settings.remember_visibility:
            self._persist_profile_settings()

    def show_checkout_panel(self) -> None:
        """Show the checkout companion, either docked or in its floating window."""
        self._is_checkout_visible = True
        self.profile.checkout_settings.enabled = True
        self._remember_checkout_visibility(True)

        if self.profile.checkout_settings.is_docked:
            if self.checkout_floating_window and self.checkout_floating_window.winfo_exists():
                self.checkout_floating_window.withdraw()

            if not hasattr(self, "docked_checkout_frame") or not self.docked_checkout_frame.winfo_exists():
                self.docked_checkout_frame = ctk.CTkFrame(
                    self,
                    fg_color="transparent",
                    width=self.profile.checkout_settings.panel_width,
                )
            # before=: the panel has to precede the main container in pack
            # order to end up on its right. Unpacking and repacking the
            # container for that unmapped and remapped the entire main window
            # content on every dock; the relayout the narrower width causes is
            # unavoidable, the remap is not.
            self.docked_checkout_frame.pack(
                side="right", fill="y", padx=(PAD_XS, PAD_CONTAINER), pady=PAD_CONTAINER, before=self.container_frame
            )

            if (
                self.checkout_panel is None
                or not self.checkout_panel.winfo_exists()
                or self.checkout_panel.master != self.docked_checkout_frame
            ):
                if self.checkout_panel and self.checkout_panel.winfo_exists():
                    self.checkout_panel.destroy()
                self.checkout_panel = CheckoutPanelWidget(
                    self.docked_checkout_frame,
                    profile=self.profile,
                    on_dock_toggle=self.toggle_checkout_docking,
                    on_close=self.hide_checkout_panel,
                    cases_provider=lambda: self.cases,
                    on_persist_callback=self._persist_profile_settings,
                    on_open_settings=lambda: self.open_profile_settings_dialog(initial_page="checkout"),
                    is_floating=False,
                )
                self.checkout_panel.pack(fill="both", expand=True)
            else:
                self.checkout_panel.set_floating_state(False)
        else:
            if hasattr(self, "docked_checkout_frame") and self.docked_checkout_frame.winfo_exists():
                self.docked_checkout_frame.pack_forget()

            if self.checkout_floating_window is None or not self.checkout_floating_window.winfo_exists():
                self.checkout_floating_window = CheckoutFloatingWindow(
                    master=self,
                    on_dock_callback=self.dock_checkout_panel,
                    on_close_callback=self.hide_checkout_panel,
                )
                geo = self.profile.checkout_settings.floating_geometry
                if geo:
                    try:
                        self.checkout_floating_window.geometry(geo)
                    except Exception:
                        pass
                else:
                    self.checkout_floating_window.geometry(
                        f"{CHECKOUT_FLOATING_DEFAULT_WIDTH}x{CHECKOUT_FLOATING_DEFAULT_HEIGHT}"
                    )
                self.checkout_floating_window.bind("<Configure>", self._on_checkout_floating_configure, add="+")

            self.checkout_floating_window.deiconify()
            self.checkout_floating_window.lift()

            if (
                self.checkout_panel is None
                or not self.checkout_panel.winfo_exists()
                or self.checkout_panel.master != self.checkout_floating_window
            ):
                if self.checkout_panel and self.checkout_panel.winfo_exists():
                    self.checkout_panel.destroy()
                self.checkout_panel = CheckoutPanelWidget(
                    self.checkout_floating_window,
                    profile=self.profile,
                    on_dock_toggle=self.toggle_checkout_docking,
                    on_close=self.hide_checkout_panel,
                    cases_provider=lambda: self.cases,
                    on_persist_callback=self._persist_profile_settings,
                    on_open_settings=lambda: self.open_profile_settings_dialog(initial_page="checkout"),
                    is_floating=True,
                )
                self.checkout_panel.pack(fill="both", expand=True, padx=PAD_XS, pady=PAD_XS)
            else:
                self.checkout_panel.set_floating_state(True)

        if self.checkout_panel is not None:
            self.checkout_panel.set_closable(not self.profile.checkout_settings.always_show)

    def hide_checkout_panel(self) -> None:
        """Hide the checkout panel (both docked and floating)."""
        if self.profile.checkout_settings.always_show:
            # Always-on panel: closing the floating window docks it instead of hiding it.
            if not self.profile.checkout_settings.is_docked:
                self.dock_checkout_panel()
            return
        self._is_checkout_visible = False
        self._remember_checkout_visibility(False)
        if hasattr(self, "docked_checkout_frame") and self.docked_checkout_frame.winfo_exists():
            self.docked_checkout_frame.pack_forget()
        if self.checkout_floating_window and self.checkout_floating_window.winfo_exists():
            self.checkout_floating_window.withdraw()

    def toggle_checkout_docking(self) -> None:
        """Toggle between docked mode and floating mode."""
        self.profile.checkout_settings.is_docked = not self.profile.checkout_settings.is_docked
        self._persist_profile_settings()
        self.show_checkout_panel()

    def dock_checkout_panel(self) -> None:
        """Dock the panel back into the main application."""
        self.profile.checkout_settings.is_docked = True
        self._persist_profile_settings()
        self.show_checkout_panel()

    def _on_checkout_floating_configure(self, event: Any = None) -> None:
        if self.checkout_floating_window and self.checkout_floating_window.winfo_exists():
            if not self.profile.checkout_settings.is_docked:
                self.profile.checkout_settings.floating_geometry = self.checkout_floating_window.geometry()

    def _check_checkout_auto_open(self) -> None:
        """Periodic check for auto-opening the checkout companion at end of day."""
        settings = getattr(self.profile, "checkout_settings", None)
        if settings and settings.enabled and settings.auto_open:
            now = datetime.now()
            today_str = now.date().isoformat()
            weekday_idx = now.weekday()
            if weekday_idx in (0, 1, 2, 3, 4):
                weekday_keys = ("monday", "tuesday", "wednesday", "thursday", "friday")
                weekday_name = weekday_keys[weekday_idx]
                if settings.auto_open_mode == CHECKOUT_MODE_WEEKDAYS:
                    target_time = settings.auto_open_weekday_times.get(weekday_name, CHECKOUT_DEFAULT_UNIFORM_TIME)
                else:
                    target_time = settings.auto_open_uniform_time

                current_time = now.strftime("%H:%M")
                if current_time >= target_time and getattr(self, "_auto_opened_today", "") != today_str:
                    self._auto_opened_today = today_str
                    if not getattr(self, "_is_checkout_visible", False):
                        self.show_checkout_panel()
                        from ui.widgets.toast_notification import ToastNotification
                        ToastNotification(
                            self,
                            title=tr("checkout_panel.title", "Feierabend- & Checkout-Begleiter"),
                            message=tr("settings_checkout.auto_open", "Feierabend-Begleiter wurde automatisch eingeblendet."),
                        )

        self.after(CHECKOUT_POLL_INTERVAL_MS, self._check_checkout_auto_open)

    def toggle_fullscreen(self, event=None):
        entering = not getattr(self, "_is_fullscreen", False)
        if entering:
            # Remember whether the window was maximized or a normal window,
            # so leaving fullscreen returns to exactly that state.
            try:
                self._pre_fullscreen_state = self.state()
            except Exception:
                self._pre_fullscreen_state = WINDOW_STATE_ZOOMED
        self._is_fullscreen = entering
        try:
            self.attributes("-fullscreen", entering)
        except Exception as e:
            logger.warning(f"Failed to toggle fullscreen: {e}")
        if not entering and getattr(self, "_pre_fullscreen_state", WINDOW_STATE_ZOOMED) == WINDOW_STATE_ZOOMED:
            try:
                self.state(WINDOW_STATE_ZOOMED)
            except Exception:
                pass
        self._update_fullscreen_button()

    def _update_fullscreen_button(self):
        if hasattr(self, "fullscreen_btn") and self.fullscreen_btn and self.fullscreen_btn.winfo_exists():
            from services.i18n_service import tr
            is_fs = getattr(self, "_is_fullscreen", False)
            icon_key = ICON_KEY_WINDOWED if is_fs else ICON_KEY_FULLSCREEN
            self.fullscreen_btn.configure(
                image=get_icon(icon_key, size=ICON_SIZE_HEADER),
            )
            if hasattr(self, "fullscreen_tooltip") and self.fullscreen_tooltip:
                tooltip_text = tr("menu.windowed", "Fenstermodus (F11)") if is_fs else tr("menu.fullscreen", "Vollbild (F11)")
                self.fullscreen_tooltip.text = tooltip_text

    @staticmethod
    def _pack_padx_total(widget: Any) -> int:
        """Summe aus linkem und rechtem padx eines gepackten Widgets (echte Pixel)."""
        padx = widget.pack_info().get("padx", 0)
        if isinstance(padx, (tuple, list)):
            return sum(int(p) for p in padx)
        return 2 * int(padx)

    def _header_required_width(self) -> int:
        """Fensterbreite, die die volle Kopfzeile braucht - gemessen, nicht geschaetzt.

        Frueher galt eine feste Grenze von HEADER_BREAKPOINT_COMPACT Pixeln. Die
        Kopfzeile braucht aber schon bei 100 % rund 1550 px, und mit Windows-
        Skalierung oder Schriftzoom wachsen Buttons und Schrift mit. Bei 125 %
        auf Full HD passte sie nicht mehr, blieb aber im breiten Modus: pack
        hat den zuletzt gepackten Benutzer-Button gestaucht ("el R" statt des
        Namens). Hier wird deshalb die tatsaechliche Wunschbreite addiert, so wie
        die Leiste im breiten Modus aussaehe. 0 heisst: nicht messbar.
        """
        try:
            menu_frame = self.menu_frame
            if menu_frame is None or not menu_frame.winfo_exists():
                return 0
            packed = menu_frame.pack_slaves()
            more = getattr(self, "more_menu_combo", None)
            total = 0
            for child in packed:
                if child is more:
                    continue
                total += child.winfo_reqwidth() + self._pack_padx_total(child)
            combo_pad = round(2 * PAD_3 * float(getattr(self.stammdaten_combo, "_get_widget_scaling", lambda: 1.0)()))
            for combo in (self.stammdaten_combo, self.vorlagen_combo, self.datenaustausch_combo):
                if combo not in packed:
                    total += combo.winfo_reqwidth() + combo_pad
            return total + self._pack_padx_total(menu_frame)
        except Exception:
            return 0

    def _update_header_responsive(self, width: int):
        required = self._header_required_width()
        if required <= 0:
            try:
                scale = float(ctk.ScalingTracker.get_widget_scaling(self))
            except Exception:
                scale = 1.0
            required = round(HEADER_BREAKPOINT_COMPACT * scale)
        is_compact = width < required
        if getattr(self, "_header_is_compact", None) == is_compact:
            return
        self._header_is_compact = is_compact
        if not hasattr(self, "stammdaten_combo") or not self.stammdaten_combo.winfo_exists():
            return
        if is_compact:
            self.stammdaten_combo.pack_forget()
            self.vorlagen_combo.pack_forget()
            self.datenaustausch_combo.pack_forget()
            if hasattr(self, "more_menu_combo") and self.more_menu_combo.winfo_exists():
                self.more_menu_combo.pack(side="left", padx=PAD_3, pady=PAD_SM)
        else:
            if hasattr(self, "more_menu_combo") and self.more_menu_combo.winfo_exists():
                self.more_menu_combo.pack_forget()
            self.stammdaten_combo.pack(side="left", padx=PAD_3, pady=PAD_SM)
            self.vorlagen_combo.pack(side="left", padx=PAD_3, pady=PAD_SM)
            self.datenaustausch_combo.pack(side="left", padx=PAD_3, pady=PAD_SM)

    def _recheck_header_responsive(self):
        try:
            width = self.winfo_width()
            if width > MIN_WINDOW_VISIBLE_DIM:
                self._update_header_responsive(width)
        except Exception:
            pass

    def _on_toggle_on_call_from_tray(self) -> None:
        self.after(0, self.toggle_on_call_mode)

    def _on_quick_capture_from_tray(self) -> None:
        # pystray calls from its own thread; Tk widgets must be built on the Tk thread.
        self.after(0, self.open_quick_capture_dialog)

    def _on_toggle_checkout_from_tray(self) -> None:
        # pystray calls from its own thread; Tk widgets must be built on the Tk thread.
        self.after(0, self._toggle_checkout_from_tray)

    def _toggle_checkout_from_tray(self) -> None:
        if self._is_checkout_visible:
            self.hide_checkout_panel()
        else:
            self.show_checkout_panel()
            # A docked panel lives in the main window, so bring that up too
            if self.profile.checkout_settings.is_docked:
                self.bring_to_foreground()
            elif self.checkout_floating_window and self.checkout_floating_window.winfo_exists():
                self.checkout_floating_window.lift()

    def is_on_call_active(self) -> bool:
        if not hasattr(self, "profile") or not hasattr(self.profile, "reminder_settings"):
            return False
        return bool(getattr(self.profile.reminder_settings, "mobile_ntfy_on_call", False))

    def _get_on_call_tooltip_text(self, active: bool) -> str:
        if active:
            return tr(
                "ntfy.on_call_tooltip_active",
                "Notdienst / Rufbereitschaft aktiv: Push-Benachrichtigungen werden sofort ans Smartphone gesendet (Klicken zum Deaktivieren)",
            )
        return tr(
            "ntfy.on_call_tooltip_inactive",
            "Notdienst / Rufbereitschaft inaktiv (Klicken zum Aktivieren)",
        )

    def _update_on_call_ui_state(self, active: bool) -> None:
        if hasattr(self, "on_call_btn") and self.on_call_btn.winfo_exists():
            fg = COLOR_ON_CALL_ACTIVE if active else COLOR_THEME_BTN
            hov = COLOR_ON_CALL_ACTIVE_HOVER if active else COLOR_MUTED_GRAY_HOVER
            self.on_call_btn.configure(fg_color=fg, hover_color=hov)
            if hasattr(self, "on_call_tooltip"):
                self.on_call_tooltip.text = self._get_on_call_tooltip_text(active)
        if hasattr(self, "tray_service") and self.tray_service:
            try:
                self.tray_service.update_menu()
            except Exception:
                pass

    def toggle_on_call_mode(self, active: bool | None = None) -> None:
        current = self.is_on_call_active()
        new_state = (not current) if active is None else active
        if hasattr(self, "profile") and hasattr(self.profile, "reminder_settings"):
            self.profile.reminder_settings.mobile_ntfy_on_call = new_state
            if hasattr(self, "storage_service") and self.storage_service:
                self.storage_service.save_profile(self.profile)
        self._update_on_call_ui_state(new_state)

        toast_title = tr("ntfy.on_call_title", "Notdienst / Rufbereitschaft")
        toast_msg = (
            tr(
                "ntfy.on_call_enabled_msg",
                "Aktiviert: Benachrichtigungen werden auch bei Anwesenheit ans Smartphone übertragen.",
            )
            if new_state
            else tr(
                "ntfy.on_call_disabled_msg",
                "Deaktiviert: Benachrichtigungen erfolgen nur bei Abwesenheit.",
            )
        )
        ToastNotification(self, title=toast_title, message=toast_msg)

    def get_filtered_cases(self) -> list[Case]:
        user_cases = [c for c in self.cases if not getattr(c, "is_demo_data", False)]
        has_user_cases = len(user_cases) > 0

        if self.profile.ui_settings.show_demo_data is not None:
            show_demo = self.profile.ui_settings.show_demo_data
        else:
            show_demo = not has_user_cases

        if show_demo:
            return self.cases
        else:
            return user_cases

    def toggle_demo_data(self):
        user_cases = [c for c in self.cases if not getattr(c, "is_demo_data", False)]
        has_user_cases = len(user_cases) > 0
        if self.profile.ui_settings.show_demo_data is not None:
            curr_show = self.profile.ui_settings.show_demo_data
        else:
            curr_show = not has_user_cases

        new_show = not curr_show
        self.profile.ui_settings.show_demo_data = new_show
        self.storage_service.save_profile(self.profile)
        self.refresh_views()

    # --- Lazy view construction ---

    def _build_view(self, layout_value: str) -> Any:
        """Creates one layout view. Called at most once per layout, on first use."""
        if layout_value == LayoutMode.BOARD.value:
            return BoardView(
                self.container_frame,
                on_select_case=self.on_case_selected,
                on_switch_to_cockpit=self.switch_to_cockpit_view_for_case,
                on_open_followup=self.open_followup_dialog_for_case,
                on_toggle_complete=self.on_toggle_complete_for_case,
                on_change_actor=self.open_handover_dialog_for_case,
                app_config=self.app_config,
                current_user_name=self.profile.user.name,
                user_color=getattr(self.profile.user, "user_color", DEFAULT_USER_COLOR),
                color_marker_enabled=getattr(self.profile.user, "color_marker_enabled", False),
                collapsed_states=self.profile.ui_settings.board_collapsed,
                on_collapsed_changed=self._on_board_collapsed_changed,
            )
        if layout_value == LayoutMode.TABLE.value:
            return TableView(
                self.container_frame,
                author_name=self.profile.user.name,
                scoring_service=self.scoring_service,
                attachment_service=self.attachment_service,
                on_case_updated=self.on_case_updated,
                on_case_selected=self.on_case_selected,
                app_config=self.app_config,
            )
        if layout_value == LayoutMode.ANALYTICS.value:
            from ui.views.analytics_view import AnalyticsView
            return AnalyticsView(self.container_frame)
        return CockpitView(
            self.container_frame,
            author_name=self.profile.user.name,
            scoring_service=self.scoring_service,
            attachment_service=self.attachment_service,
            wiki_service=self.wiki_service,
            on_case_updated=self.on_case_updated,
            on_case_selected=self.on_case_selected,
            on_search_changed=self.on_search_changed,
            on_open_export_dialog=self.open_export_dialog,
            on_archive_case=self.on_archive_case,
            app_config=self.app_config,
            profile=self.profile,
            storage_service=self.storage_service,
            on_manage_module_tags=self.open_module_tag_management_dialog,
            on_open_email=self.open_email_draft_dialog,
            on_open_calendar=self.open_calendar_export_dialog,
            on_open_snippet_picker=self.open_snippet_picker_dialog,
            on_change_practice=self.on_change_practice,
            on_delete_case=self.on_delete_case,
        )

    def _on_board_collapsed_changed(self, states: dict[str, bool]) -> None:
        """Stores which Kanban columns are collapsed in the user profile.

        Goes through self.profile at call time, not a reference captured when
        the board was built - on_profile_updated() swaps the profile object.
        """
        self.profile.ui_settings.board_collapsed = dict(states)
        self.storage_service.save_profile(self.profile)

    def _get_view(self, layout_value: str) -> Any:
        """Returns the view for a layout, building it on first access."""
        views = self.__dict__.setdefault("_views", {})
        view = views.get(layout_value)
        if view is None:
            view = self._build_view(layout_value)
            views[layout_value] = view
        return view

    def is_view_built(self, layout_value: str) -> bool:
        """True once the given layout's view exists - used to avoid building a
        view just to ask it something (a plain hasattr would construct it)."""
        return layout_value in getattr(self, "_views", {})

    def _set_view(self, layout_value: str, view) -> None:
        """Replaces a layout's view (used by tests and by anything swapping a view in)."""
        self.__dict__.setdefault("_views", {})[layout_value] = view

    def _is_cockpit_active(self) -> bool:
        """True when the cockpit is the visible layout - without building it."""
        cockpit = getattr(self, "_views", {}).get(LayoutMode.COCKPIT.value)
        return cockpit is not None and self.active_view is cockpit

    @property
    def cockpit_view(self) -> CockpitView:
        return self._get_view(LayoutMode.COCKPIT.value)

    @cockpit_view.setter
    def cockpit_view(self, view: Any) -> None:
        self._set_view(LayoutMode.COCKPIT.value, view)

    @property
    def board_view(self) -> BoardView:
        return self._get_view(LayoutMode.BOARD.value)

    @board_view.setter
    def board_view(self, view: Any) -> None:
        self._set_view(LayoutMode.BOARD.value, view)

    @property
    def table_view(self) -> TableView:
        return self._get_view(LayoutMode.TABLE.value)

    @table_view.setter
    def table_view(self, view: Any) -> None:
        self._set_view(LayoutMode.TABLE.value, view)

    @property
    def analytics_view(self) -> AnalyticsView:
        return self._get_view(LayoutMode.ANALYTICS.value)

    @analytics_view.setter
    def analytics_view(self, view: Any) -> None:
        self._set_view(LayoutMode.ANALYTICS.value, view)

    def switch_layout(self, layout_name: str):
        # Handle both display name and internal enum value
        val = get_layout_val_from_display(layout_name)
        if val not in (LayoutMode.BOARD.value, LayoutMode.TABLE.value, LayoutMode.ANALYTICS.value):
            val = LayoutMode.COCKPIT.value

        # Build and fill the new view while it is still unpacked, and only then
        # swap it in. Hiding the old one first left the content area empty for
        # the whole construction - several hundred milliseconds in which the app
        # never returns to the event loop, so the window was on screen half
        # painted: menu bar labels drawn over each other, columns as grey
        # placeholder blocks. An unpacked widget is not drawn at all.
        neue_ansicht = self._get_view(val)
        self._active_layout = val
        # Fills the new view - refresh_views() works on _active_layout, which
        # now points at it. Still unpacked at this point, so none of it shows.
        self.refresh_views()

        if self.active_view is not None and self.active_view is not neue_ansicht:
            self.active_view.pack_forget()
        self.active_view = neue_ansicht
        self.active_view.pack(fill="both", expand=True)

        if self.__dict__.get("layout_combo"):
            self.layout_combo.set(get_layout_display(val))

        self.profile.ui_settings.default_layout = val
        self.storage_service.save_profile(self.profile)

    def _apply_cases_to_view(self, layout_value: str, cases: list[Case], deep_results: dict):
        """Pushes the current case selection into one layout's view."""
        view: Any = self._get_view(layout_value)
        if layout_value == LayoutMode.BOARD.value:
            view.set_cases(cases)
        elif layout_value == LayoutMode.TABLE.value:
            view.set_schemas(self.schemas)
            view.set_cases(cases)
        elif layout_value == LayoutMode.ANALYTICS.value:
            view.set_cases(cases)
        else:
            view.set_cases(cases, deep_results=deep_results)
            if hasattr(view, "update_sash_color"):
                view.update_sash_color()

    def refresh_views(self, force_all: bool = False):
        active_cases = self.get_filtered_cases()
        deep_results = {}
        cockpit_built = self.is_view_built(LayoutMode.COCKPIT.value)
        is_deep_active = (
            cockpit_built
            and hasattr(self.cockpit_view, "left_frame")
            and getattr(self.cockpit_view.left_frame, "is_deep_search_active", False)
        )

        if is_deep_active and self.search_query:
            deep_results = self.deep_search_service.perform_deep_search(active_cases, self.search_query)
            matching_ids = set(deep_results.keys())
            std_filtered = SearchService.filter_cases(active_cases, self.search_query)
            filtered_cases = [c for c in active_cases if c.case_id in matching_ids or c in std_filtered]
        else:
            filtered_cases = SearchService.filter_cases(active_cases, self.search_query) if self.search_query else active_cases

        if cockpit_built:
            self.cockpit_view.set_schemas(self.schemas)

        # Only the visible layout is refreshed. force_all additionally refreshes
        # every layout that has already been built (e.g. after a language
        # change); layouts not built yet get the current data on construction.
        active_layout = getattr(self, "_active_layout", LayoutMode.COCKPIT.value)
        if force_all:
            targets = [key for key in LAYOUT_VALUES if self.is_view_built(key)]
            if active_layout not in targets:
                targets.append(active_layout)
        else:
            targets = [active_layout]

        for key in targets:
            self._apply_cases_to_view(key, filtered_cases, deep_results)

        user_cases = [c for c in self.cases if not getattr(c, "is_demo_data", False)]
        has_user_cases = len(user_cases) > 0
        if self.profile.ui_settings.show_demo_data is not None:
            show_demo = self.profile.ui_settings.show_demo_data
        else:
            show_demo = not has_user_cases

        btn: Any = self.__dict__.get("demo_toggle_btn")
        if btn is not None:
            from services.i18n_service import tr
            if show_demo:
                btn.configure(text=tr("menu.demo_on", "🧪 Beispieldaten: AN"), fg_color=COLOR_BOARD_REMIND)
            else:
                btn.configure(text=tr("menu.demo_off", "🧪 Beispieldaten: AUS"), fg_color=COLOR_COMPLETED_GRAY)

        self.check_due_followups()

    # --- Update check -------------------------------------------------------

    def _start_update_check(self) -> None:
        """Kicks off a background fetch of the latest version on GitHub."""
        self._update_check_timer_id = None
        if self.current_version is None:
            return  # own version unknown: nothing meaningful to compare
        self._update_check_future = update_check_service.fetch_latest_version_async()
        self._update_check_timer_id = self.after(UPDATE_CHECK_POLL_MS, self._poll_update_check)

    def _poll_update_check(self) -> None:
        """Main-thread poll of the worker's Future (the worker never touches Tk)."""
        self._update_check_timer_id = None
        future = self._update_check_future
        if future is not None and not future.done():
            self._update_check_timer_id = self.after(UPDATE_CHECK_POLL_MS, self._poll_update_check)
            return
        self._update_check_future = None
        latest = future.result() if future is not None else None
        if latest:
            self.on_latest_version_known(latest)
        self._update_check_timer_id = self.after(UPDATE_CHECK_INTERVAL_MS, self._start_update_check)

    def on_latest_version_known(self, latest: str) -> None:
        """Shows or hides the update banner for the given latest version."""
        self.latest_version = latest
        self._refresh_update_banner()

    def is_update_available(self) -> bool:
        latest = getattr(self, "latest_version", None)
        return (
            update_check_service.is_newer(latest, getattr(self, "current_version", None))
            and latest != getattr(self, "_update_banner_dismissed_for", None)
        )

    def _refresh_update_banner(self) -> None:
        """(Re)builds the banner in the current language, or removes it."""
        old = getattr(self, "update_banner", None)
        if old is not None and old.winfo_exists():
            old.destroy()
        self.update_banner = None
        if not self.is_update_available():
            return

        banner = ctk.CTkFrame(self, fg_color=COLOR_UPDATE_BANNER_BG, corner_radius=CORNER_RADIUS_CARD)
        ctk.CTkLabel(
            banner,
            text=tr(
                "update.banner_text",
                "⬆ Eine neuere Version ist verfügbar: v{latest} (du nutzt v{current}).",
            ).format(latest=self.latest_version, current=self.current_version),
            text_color=COLOR_UPDATE_BANNER_TEXT,
            anchor="w",
        ).pack(side="left", padx=PAD_LG, pady=PAD_SM, fill="x", expand=True)
        ctk.CTkButton(
            banner, text="✕", width=BTN_WIDTH_XS, fg_color="transparent",
            text_color=COLOR_UPDATE_BANNER_TEXT, hover_color=COLOR_MUTED_GRAY_HOVER,
            command=self.dismiss_update_banner,
        ).pack(side="right", padx=(0, PAD_SM), pady=PAD_SM)
        ctk.CTkButton(
            banner, text=tr("update.open_github", "Auf GitHub ansehen"), width=BTN_WIDTH_UPDATE_BANNER,
            command=self._open_update_page,
        ).pack(side="right", padx=PAD_SM, pady=PAD_SM)

        container = getattr(self, "container_frame", None)
        if container is not None and container.winfo_exists():
            banner.pack(fill="x", side="top", padx=PAD_LG, pady=(0, PAD_MD), before=container)
        else:
            banner.pack(fill="x", side="top", padx=PAD_LG, pady=(0, PAD_MD))
        self.update_banner = banner

    def dismiss_update_banner(self) -> None:
        """Hides the banner until an even newer version shows up (per session)."""
        self._update_banner_dismissed_for = self.latest_version
        self._refresh_update_banner()

    def _open_update_page(self) -> None:
        import webbrowser
        try:
            webbrowser.open(UPDATE_CHECK_REPO_URL)
        except Exception as err:
            logger.warning(f"Could not open update page: {err}")

    def bring_to_foreground(self):
        """Restore main window from minimized/withdrawn state and bring it to the foreground on OS level."""
        if "tk" not in self.__dict__ or self.tk is None:
            return

        def _restore():
            try:
                if hasattr(self, "_update_team_presence_on_idle"):
                    self._update_team_presence_on_idle(is_idle=False)
                if self.state() == WINDOW_STATE_ICONIC or not self.winfo_viewable():
                    # Keep the window transparent until the restore is drawn
                    # instead of letting the user watch half-painted cards.
                    self._hide_until_drawn()
                    self._show_in_remembered_state()
                self.lift()
                self.focus_force()
                self.attributes("-topmost", True)
                self.attributes("-topmost", False)
            except Exception as e:
                logger.warning(f"Error bringing app window to foreground: {e}")

        try:
            self.after(0, _restore)
        except Exception:
            pass

    def _show_in_remembered_state(self) -> None:
        """Maps the hidden window straight into the state it was hidden in.

        Tk's deiconify always comes back as a plain "normal" window, so a
        maximized window used to be shown at its normal size first and
        maximized afterwards: two full relayouts of every widget, each one a
        <Configure> cascade with a redraw of every CustomTkinter canvas. On a
        cockpit with a long timeline that was the "cards appear one by one"
        the user watched after a restore from the tray.

        Setting the target state/geometry on the still-hidden window first
        makes Tk map it directly at that size. The window then comes back at
        exactly the size it had before it was hidden, and a child whose size
        did not change gets no <Configure> and no redraw at all. deiconify()
        still runs afterwards: it is what clears Tk's "withdrawn" bookkeeping
        (state() would otherwise keep reporting withdrawn), and it is a no-op
        for the geometry when the window is already shown in that state.
        """
        try:
            if getattr(self, "_restore_fullscreen", False):
                self.deiconify()
                self._apply_remembered_window_state()
                return
            if getattr(self, "_restore_state", WINDOW_STATE_ZOOMED) == WINDOW_STATE_ZOOMED:
                self.state(WINDOW_STATE_ZOOMED)
                self.deiconify()
                if self.state() != WINDOW_STATE_ZOOMED:
                    self.state(WINDOW_STATE_ZOOMED)
            else:
                geom = getattr(self, "_restore_geometry", None)
                if geom:
                    self.geometry(geom)
                self.deiconify()
                self.state(WINDOW_STATE_NORMAL)
        except Exception as e:
            logger.warning(f"Could not restore window in its previous state: {e}")
            try:
                self.deiconify()
            except Exception:
                pass

    def _hide_until_drawn(self) -> None:
        """Makes the window transparent and schedules the reveal once Tk is idle.

        after_idle only runs when the event queue is empty, i.e. after the
        <Configure> cascade of the restore has been drawn. The MAX timer is the
        safety net: the window never stays invisible.
        """
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            return
        try:
            self.after(WINDOW_RESTORE_REVEAL_MIN_MS, lambda: self.after_idle(self._reveal_after_restore))
            self.after(WINDOW_RESTORE_REVEAL_MAX_MS, self._reveal_after_restore)
        except Exception:
            self._reveal_after_restore()

    def _reveal_after_restore(self) -> None:
        try:
            self.attributes("-alpha", 1.0)
        except Exception as e:
            logger.warning(f"Could not reveal restored window: {e}")

    def switch_to_cockpit_view_for_case(self, case: Case):
        self.bring_to_foreground()
        self.active_case = case
        if not self._is_cockpit_active():
            self.switch_layout(get_layout_display(LayoutMode.COCKPIT.value))
        self.cockpit_view.on_select_case_from_list(case)

    def apply_windows_theme(self, dark: bool):
        from utils.ui_utils import set_windows_titlebar_dark

        set_windows_titlebar_dark(self, dark)

    def _on_initial_window_mapped(self, event: Any = None):
        if event and getattr(event, "widget", None) == self and not getattr(self, "_initial_map_done", False):
            self._initial_map_done = True
            self._maximize_window()

    def _maximize_initial_window(self):
        if not getattr(self, "_initial_map_done", False):
            self._maximize_window()

    def _maximize_window(self):
        try:
            self.state(WINDOW_STATE_ZOOMED)
        except Exception as e:
            logger.warning(f"Could not maximize window: {e}")

    _ensure_maximized = _maximize_window

    def toggle_theme(self):
        curr = ctk.get_appearance_mode()
        new_theme = THEME_LIGHT if curr == THEME_DARK else THEME_DARK
        ctk.set_appearance_mode(new_theme)
        self.apply_windows_theme(new_theme == THEME_DARK)
        self.profile.ui_settings.theme = new_theme
        if self.is_view_built(LayoutMode.COCKPIT.value):
            self.cockpit_view.update_sash_color()
        self.refresh_views()

    def register_shortcuts(self):
        shortcuts = self.profile.shortcuts
        import tkinter as tk

        def safe_bind(key_str: str, func):
            if not key_str or not key_str.strip():
                return
            try:
                tk.Misc.bind_all(self, key_str.strip(), func)
            except Exception as e:
                logger.warning(f"Failed to bind shortcut '{key_str}': {e}")

        # App Actions Shortcuts
        safe_bind(shortcuts.new_case, lambda e: self.open_new_case_dialog())
        safe_bind(shortcuts.export_dialog, lambda e: self.open_export_dialog(self.active_case or getattr(getattr(self, "cockpit_view", None), "current_case", None)))
        safe_bind(shortcuts.wiki_search, lambda e: self.cockpit_view.focus_wiki_search() if hasattr(self, "cockpit_view") else None)
        safe_bind(shortcuts.save_case, lambda e: self.cockpit_view.on_click_save() if hasattr(self, "cockpit_view") else None)
        safe_bind(shortcuts.search_customer, lambda e: self.cockpit_view.focus_customer_search() if hasattr(self, "cockpit_view") else None)
        safe_bind(shortcuts.archive_case, lambda e: self.on_archive_current_case())
        safe_bind(shortcuts.open_settings, lambda e: self.open_profile_settings_dialog())
        safe_bind(shortcuts.snippet_picker, lambda e: self.trigger_snippet_picker())
        safe_bind(shortcuts.view_cockpit, lambda e: self.switch_layout(LayoutMode.COCKPIT.value))
        safe_bind(shortcuts.view_board, lambda e: self.switch_layout(LayoutMode.BOARD.value))
        safe_bind(shortcuts.view_table, lambda e: self.switch_layout(LayoutMode.TABLE.value))
        safe_bind(getattr(shortcuts, "view_analytics", DEFAULT_SHORTCUT_VIEW_ANALYTICS), lambda e: self.switch_layout(LayoutMode.ANALYTICS.value))
        safe_bind(shortcuts.toggle_theme, lambda e: self.toggle_theme())
        safe_bind("<F1>", lambda e: self.open_help_dialog())
        safe_bind("<F11>", lambda e: self.toggle_fullscreen())
        safe_bind("<Escape>", lambda e: self.toggle_fullscreen() if getattr(self, "_is_fullscreen", False) else None)

        # Global Font / UI Zoom shortcuts:
        safe_bind("<Control-plus>", lambda e: self.zoom_font(FONT_SCALE_STEP))
        safe_bind("<Control-KP_Add>", lambda e: self.zoom_font(FONT_SCALE_STEP))
        safe_bind("<Control-equal>", lambda e: self.zoom_font(FONT_SCALE_STEP))
        safe_bind("<Control-minus>", lambda e: self.zoom_font(-FONT_SCALE_STEP))
        safe_bind("<Control-KP_Subtract>", lambda e: self.zoom_font(-FONT_SCALE_STEP))
        safe_bind("<Control-0>", lambda e: self.zoom_font(0.0, reset=True))
        safe_bind("<Control-KP_0>", lambda e: self.zoom_font(0.0, reset=True))

        # Text Snippet Macro Shortcuts
        if hasattr(self, "snippet_service"):
            for snip in self.snippet_service.get_all_snippets():
                if snip.shortcut and snip.shortcut.strip():
                    safe_bind(snip.shortcut, lambda e, content=snip.content: self.insert_snippet_shortcut(content))

    def _after_scaling_changed(self):
        """Breitenabhaengiges Layout nach einer Skalierungsaenderung nachziehen.

        CTk skaliert seine Widgets selbst, aber die Spalten des PanedWindows und
        die Umschaltgrenze der Kopfzeile haengen an echten Pixeln.
        """
        self.after_idle(self._recheck_header_responsive)
        if self.is_view_built(LayoutMode.COCKPIT.value) and hasattr(self.cockpit_view, "restore_sash_positions"):
            self.after_idle(self.cockpit_view.restore_sash_positions)

    def zoom_font(self, delta: float, reset: bool = False):
        if reset:
            new_scale = DEFAULT_FONT_SCALE
        else:
            curr_scale = getattr(self.profile.ui_settings, "font_scale", DEFAULT_FONT_SCALE)
            new_scale = round(curr_scale + delta, 2)
            new_scale = max(FONT_SCALE_MIN, min(FONT_SCALE_MAX, new_scale))

        self.profile.ui_settings.font_scale = new_scale
        is_zoomed = (self.state() == WINDOW_STATE_ZOOMED)
        ctk.set_widget_scaling(new_scale)
        self._set_scaled_min_max()
        if is_zoomed:
            self._maximize_window()
        self._after_scaling_changed()
        if self.is_view_built(LayoutMode.TABLE.value) and hasattr(self.table_view, "setup_treeview_style"):
            self.table_view.setup_treeview_style()
        self.storage_service.save_profile(self.profile)

        pct = round(new_scale * 100)
        from services.i18n_service import tr
        from ui.widgets.toast_notification import ToastNotification
        ToastNotification(
            self,
            title=tr("profile.font_scale", "Schriftgröße / Skalierung"),
            message=tr("profile.font_scale_changed", "Schriftgröße auf {scale}% angepasst.", scale=pct),
        )

    def on_archive_current_case(self):
        if self.active_case:
            self.on_archive_case(self.active_case)
        elif hasattr(self, "cockpit_view") and self.cockpit_view.current_case:
            self.on_archive_case(self.cockpit_view.current_case)

    def trigger_snippet_picker(self):
        focused = self.focus_get()
        def on_selected(text: str):
            if focused:
                self._insert_text_into_widget(focused, text)
        self.open_snippet_picker_dialog(on_selected)

    def insert_snippet_shortcut(self, text: str):
        focused = self.focus_get()
        if focused and self._insert_text_into_widget(focused, text):
            return "break"
        else:
            ToastNotification(self, title=TOAST_SNIPPET_MACRO_TITLE, message=TOAST_SNIPPET_NO_FOCUS)

    def _insert_text_into_widget(self, widget, text: str) -> bool:
        if not widget or not text:
            return False
        try:
            target = widget
            if hasattr(target, "_entry"):
                target = target._entry
            elif hasattr(target, "_textbox"):
                target = target._textbox

            import tkinter as tk
            if isinstance(target, (tk.Entry, ctk.CTkEntry)):
                target.insert(tk.INSERT, text)
                return True
            elif isinstance(target, (tk.Text, ctk.CTkTextbox)):
                target.insert(tk.INSERT, text)
                return True
        except Exception as e:
            logger.warning(f"Error inserting snippet text: {e}")
        return False

    def schedule_hourly_scoring(self):
        def update_timer():
            logger.info("Hourly scoring background update triggered.")
            for c in self.cases:
                if not c.workflow_status.is_completed:
                    self.scoring_service.update_case_scoring(c)
            self.storage_service.save_cases(self.cases)
            self.after(0, self.refresh_views)
            # Reschedule in 3600 seconds
            self._start_scoring_timer(update_timer)

        self._start_scoring_timer(update_timer)

    def _start_scoring_timer(self, target):
        """Starts the hourly scoring timer, keeping a reference so it can be cancelled on quit."""
        timer = threading.Timer(HOURLY_SCORING_INTERVAL_SECONDS, target)
        timer.daemon = True
        self._scoring_timer = timer
        timer.start()

    def open_zip_export_dialog(self):
        from tkinter import filedialog
        from pathlib import Path
        from services.zip_backup_service import ZipBackupService

        dest_file = filedialog.asksaveasfilename(
            title=tr("app.zip_backup_title", "Komplett-Datensicherung als ZIP speichern"),
            defaultextension=FILE_EXT_ZIP,
            filetypes=[(tr("app.zip_filetypes", "ZIP-Archiv"), f"*{FILE_EXT_ZIP}")],
            initialfile=DEFAULT_BACKUP_ZIP_FILENAME,
            parent=self,
        )
        if dest_file:
            res = ZipBackupService.export_backup_zip(self.storage_service, Path(dest_file))
            mb_size = res["total_bytes"] / (1024 * 1024)
            print(f"✅ ZIP-Backup exportiert: {res['file_count']} Dateien ({mb_size:.2f} MB)")

    def get_all_active_cases_for_reminder(self) -> list[Case]:
        all_cases: list[Case]
        get_filtered = getattr(self, "get_filtered_cases", None)
        if callable(get_filtered):
            res = get_filtered()
            all_cases = cast(list[Case], res) if isinstance(res, list) else []
        else:
            user_cases = [c for c in self.cases if not getattr(c, "is_demo_data", False)]
            has_user_cases = len(user_cases) > 0

            show_demo = None
            prof = getattr(self, "profile", None)
            if prof and hasattr(prof, "ui_settings"):
                show_demo = getattr(prof.ui_settings, "show_demo_data", None)

            if show_demo is None:
                show_demo = not has_user_cases

            all_cases = self.cases if show_demo else user_cases
        return [c for c in all_cases if not c.workflow_status.is_completed]


    def check_due_followups(self):
        from utils.datetime_utils import parse_followup_datetime, get_local_now
        now = get_local_now()
        due_cases = []

        for c in self.get_all_active_cases_for_reminder():
            if c.workflow_status.followup_at:
                dt = parse_followup_datetime(c.workflow_status.followup_at)
                if dt and dt <= now:
                    due_cases.append(c)

        due_count = len(due_cases)
        if due_count > 0:
            self.bell_btn.configure(text=f"{due_count}", fg_color=COLOR_BELL_BTN_HOVER)
            last_count = getattr(self, "_last_notified_due_count", None)
            if should_notify_due(
                due_count,
                last_count,
                self.__dict__.get("_last_due_notified_at"),
                now,
                _followup_repeat_minutes(self),
            ):
                self._last_due_notified_at = now
                top_case = due_cases[0]
                if self.__dict__.get("tk") is not None:
                    try:
                        more = tr("app.followup_due_more", "+{count} weitere", count=due_count - 1) if due_count > 1 else ""
                        ToastNotification(
                            self,
                            title=tr("app.followup_due_toast_title", "🔔 Wiedervorlage fällig ({count})", count=due_count),
                            message=f"[{top_case.case_id}] {top_case.classification.title} {more}".rstrip(),
                            on_open=lambda c=top_case: self.switch_to_cockpit_view_for_case(c),
                            # Without a launch URI Windows shows the toast but a
                            # click on it does nothing at all.
                            launch_uri=build_case_uri(top_case.case_id),
                            link_url=self._followup_link(top_case),
                        )
                    except Exception as e:
                        logger.warning(f"Could not display toast notification: {e}")
            self._last_notified_due_count = due_count

            # --- Mobile Push on Absence (ntfy.sh) ---
            if hasattr(self, "_check_mobile_ntfy_reminders"):
                self._check_mobile_ntfy_reminders(due_cases)
        else:
            self.bell_btn.configure(text="0", fg_color=COLOR_BELL_BTN)
            self._last_notified_due_count = 0
            self._last_due_notified_at = None
            self._last_ntfy_notified_ids = set()

        # Update tray icon badge (guard: may be called before tray_service is initialized)
        if hasattr(self, "tray_service"):
            self.tray_service.update_badge(due_count)

        # Update auto-presence in team directory on idle / lock (Stufe 5)
        if hasattr(self, "_update_team_presence_on_idle"):
            self._update_team_presence_on_idle()

        # Check workstation unlock transition
        if hasattr(self, "_trigger_unlock_notification"):
            from utils.idle_detector import IdleDetector
            try:
                is_locked = IdleDetector.is_workstation_locked()
            except Exception:
                is_locked = False
            if is_locked:
                self._was_workstation_locked = True
            elif self.__dict__.get("_was_workstation_locked", False):
                self._was_workstation_locked = False
                self._trigger_unlock_notification()

        _timer_id = self.__dict__.get("_followup_timer_id")
        if _timer_id:
            try:
                self.after_cancel(_timer_id)
            except Exception:
                pass
        self._followup_timer_id = self.after(FOLLOWUP_CHECK_INTERVAL_MS, self.check_due_followups)

    @staticmethod
    def _followup_link(case: Case) -> str | None:
        """The web link a due reminder offers as "Open link": the first link in
        the follow-up note, else in the case title. None when there is none."""
        from utils.ui_utils import find_links
        for text in (case.workflow_status.followup_note, case.classification.title):
            links = find_links(text or "")
            if links:
                return links[0][1]
        return None

    def _update_team_presence_on_idle(self, is_idle: bool | None = None) -> None:
        """Automatically marks user as absent in colleagues directory on lock/idle and active on return."""
        if not hasattr(self, "profile") or not hasattr(self.profile, "reminder_settings"):
            return
        reminder_settings = self.profile.reminder_settings
        if not hasattr(self, "storage_service") or not self.storage_service:
            return

        enabled = bool(getattr(reminder_settings, "mobile_ntfy_enabled", False))
        auto_presence = bool(getattr(reminder_settings, "mobile_ntfy_auto_presence", False))

        current_user = ""
        user_obj = getattr(self.profile, "user", None) or getattr(self.profile, "user_info", None)
        if user_obj:
            current_user = getattr(user_obj, "name", "") or getattr(user_obj, "username", "")
        if not current_user:
            return

        colleagues = self.storage_service.load_colleagues()
        target = None
        for col in colleagues:
            if (col.username and col.username.strip().lower() == current_user.strip().lower()) or \
               (col.name and col.name.strip().lower() == current_user.strip().lower()):
                target = col
                break

        if not target:
            return

        # If feature was turned off while auto-absence was active, restore active status
        if not enabled or not auto_presence:
            if getattr(self, "_auto_absence_set", False):
                target.is_absent = False
                target.absence_reason = getattr(self, "_saved_absence_reason", "")
                self._auto_absence_set = False
                self._saved_absence_reason = ""
                self.storage_service.save_colleagues(colleagues, sync=True)
                logger.info("Auto-presence: Restored user '%s' as active (feature disabled).", current_user)
            return

        if is_idle is None:
            from utils.idle_detector import IdleDetector
            idle_minutes = getattr(reminder_settings, "mobile_ntfy_idle_minutes", DEFAULT_NTFY_IDLE_MINUTES)
            idle_threshold_seconds = float(idle_minutes * SECONDS_PER_MINUTE)
            is_idle = IdleDetector.is_user_idle(idle_threshold_seconds)

        if is_idle:
            if not target.is_absent:
                self._auto_absence_set = True
                self._saved_absence_reason = target.absence_reason
                target.is_absent = True
                from services.i18n_service import tr
                target.absence_reason = tr("ntfy.auto_absence_reason", "Automatisch abwesend (Bildschirmsperre / Inaktivität)")
                self.storage_service.save_colleagues(colleagues, sync=True)
                logger.info("Auto-presence: Marked user '%s' as absent (idle/locked).", current_user)
        else:
            if getattr(self, "_auto_absence_set", False):
                target.is_absent = False
                target.absence_reason = getattr(self, "_saved_absence_reason", "")
                self._auto_absence_set = False
                self._saved_absence_reason = ""
                self.storage_service.save_colleagues(colleagues, sync=True)
                logger.info("Auto-presence: Restored user '%s' as active (returned).", current_user)

    def _check_workstation_unlock_state(self) -> None:
        """Checks for workstation lock/unlock transitions and triggers unlock notification if enabled."""
        from utils.idle_detector import IdleDetector
        try:
            is_locked = IdleDetector.is_workstation_locked()
        except Exception as e:
            logger.debug(f"Failed to check workstation lock state: {e}")
            is_locked = False

        if is_locked:
            self._was_workstation_locked = True
        else:
            if self.__dict__.get("_was_workstation_locked", False):
                self._was_workstation_locked = False
                self._trigger_unlock_notification()

        _timer_id = self.__dict__.get("_unlock_check_timer_id")
        if _timer_id:
            try:
                self.after_cancel(_timer_id)
            except Exception:
                pass
        self._unlock_check_timer_id = self.after(UNLOCK_NOTIFICATION_CHECK_INTERVAL_MS, self._check_workstation_unlock_state)

    def _trigger_unlock_notification(self) -> None:
        """Displays a toast notification upon unlocking the workstation if enabled in profile settings."""
        if not hasattr(self, "profile") or not hasattr(self.profile, "reminder_settings"):
            return
        reminder_settings = self.profile.reminder_settings
        if not getattr(reminder_settings, "unlock_notification_enabled", False):
            return

        from services.i18n_service import tr
        from ui.widgets.toast_notification import ToastNotification

        custom_text = (getattr(reminder_settings, "unlock_notification_text", "") or "").strip()
        if not custom_text:
            custom_text = tr(
                "ntfy.unlock_notification_default_text",
                "Willkommen zurück! Bitte offene Wiedervorlagen prüfen.",
            )

        title = tr("ntfy.unlock_toast_title", "🖥 Arbeitsplatz entsperrt")

        # A link typed into the text (https://..., www....) becomes an
        # "Open link" button on the toast; the text itself stays as written.
        from utils.ui_utils import find_links
        links = find_links(custom_text)

        try:
            ToastNotification(
                self,
                title=title,
                message=custom_text,
                link_url=links[0][1] if links else None,
            )
        except Exception as e:
            logger.warning(f"Could not display workstation unlock notification: {e}")

    def _sync_ntfy_remote_control_listener(self) -> None:
        """Starts or stops the background ntfy streaming listener for remote control commands."""
        if not hasattr(self, "profile") or not hasattr(self.profile, "reminder_settings"):
            return
        reminder_settings = self.profile.reminder_settings
        enabled = bool(getattr(reminder_settings, "mobile_ntfy_enabled", False))
        remote_enabled = bool(getattr(reminder_settings, "mobile_ntfy_remote_control", False))
        topic = (getattr(reminder_settings, "mobile_ntfy_topic", "") or "").strip()
        server_url = getattr(reminder_settings, "mobile_ntfy_server_url", DEFAULT_NTFY_SERVER_URL)

        target_topic = ""
        if enabled and remote_enabled and topic:
            custom_resp = (getattr(reminder_settings, "mobile_ntfy_response_topic", "") or "").strip()
            target_topic = custom_resp if custom_resp else f"{topic}{DEFAULT_NTFY_RESPONSE_TOPIC_SUFFIX}"

        current_listener = getattr(self, "ntfy_listener", None)

        if not target_topic:
            if current_listener:
                current_listener.stop()
                self.ntfy_listener = None
            return

        if current_listener:
            if current_listener.is_running and current_listener.topic == target_topic and current_listener.server_url == server_url:
                return
            current_listener.stop()
            self.ntfy_listener = None

        from services.ntfy_service import NtfyListener

        listener = NtfyListener(
            topic=target_topic,
            server_url=server_url,
            on_command=self._on_remote_command_received,
        )
        self.ntfy_listener = listener
        listener.start()

    def _on_remote_command_received(self, raw_cmd: str) -> None:
        """Thread-safe callback from NtfyListener; dispatches command to Tkinter main thread."""
        try:
            self.after(0, lambda: self._handle_remote_control_command(raw_cmd))
        except Exception as e:
            logger.warning("Failed to dispatch remote control command to main thread: %s", e)

    def _handle_remote_control_command(self, raw_cmd: str) -> None:
        """Executes inbound remote control command from mobile notification action button."""
        cmd_str = (raw_cmd or "").strip()
        if not cmd_str:
            return
        logger.info("Executing remote control command: '%s'", cmd_str)
        parts = cmd_str.split(NTFY_CMD_SEPARATOR)
        action = parts[0].lower()

        from services.i18n_service import tr
        from ui.widgets.toast_notification import ToastNotification

        # 1. SNOOZE / POSTPONE: snooze:<case_id>:<minutes>
        if action == NTFY_CMD_PREFIX_SNOOZE and len(parts) >= 2:
            case_id = parts[1].strip()
            mins = NTFY_ACTION_SNOOZE_MINUTES
            if len(parts) >= 3:
                try:
                    mins = max(1, int(parts[2]))
                except ValueError:
                    mins = NTFY_ACTION_SNOOZE_MINUTES

            target_case = None
            for c in getattr(self, "cases", []):
                if str(getattr(c, "case_id", "")).strip() == case_id:
                    target_case = c
                    break

            if target_case:
                from utils.datetime_utils import format_iso, get_local_now
                from datetime import timedelta
                new_dt = get_local_now() + timedelta(minutes=mins)
                target_case.workflow_status.followup_at = format_iso(new_dt)
                if hasattr(self, "storage_service") and self.storage_service:
                    self.storage_service.save_cases(self.cases)
                if hasattr(self, "refresh_views"):
                    self.refresh_views()
                if hasattr(self, "check_due_followups"):
                    self.check_due_followups()
                ToastNotification(
                    self,
                    title=tr("ntfy.remote_cmd_toast_title", "📱 Mobile Fernsteuerung"),
                    message=tr(
                        "ntfy.remote_cmd_snooze_toast",
                        "Fernsteuerung: Fall #{case_id} um {minutes} Min. verschoben.",
                        case_id=case_id,
                        minutes=mins,
                    ),
                )
            return

        # 2. TAKE / ASSIGN: take:<case_id>
        if action == NTFY_CMD_PREFIX_TAKE and len(parts) >= 2:
            case_id = parts[1].strip()
            target_case = None
            for c in getattr(self, "cases", []):
                if str(getattr(c, "case_id", "")).strip() == case_id:
                    target_case = c
                    break

            if target_case:
                current_user = ""
                user_obj = getattr(self.profile, "user", None) or getattr(self.profile, "user_info", None)
                if user_obj:
                    current_user = getattr(user_obj, "name", "") or getattr(user_obj, "username", "")
                target_case.assigned_to = current_user
                if hasattr(self, "storage_service") and self.storage_service:
                    self.storage_service.save_cases(self.cases)
                if hasattr(self, "refresh_views"):
                    self.refresh_views()
                ToastNotification(
                    self,
                    title=tr("ntfy.remote_cmd_toast_title", "📱 Mobile Fernsteuerung"),
                    message=tr(
                        "ntfy.remote_cmd_take_toast",
                        "Fernsteuerung: Fall #{case_id} an Sie übernommen.",
                        case_id=case_id,
                    ),
                )
            return

        # 3. ACKNOWLEDGE / DISMISS REMINDER: ack:<case_id>
        if action == NTFY_CMD_PREFIX_ACK and len(parts) >= 2:
            case_id = parts[1].strip()
            notified_ids = getattr(self, "_last_ntfy_notified_ids", set())
            notified_ids.add(case_id)
            self._last_ntfy_notified_ids = notified_ids
            ToastNotification(
                self,
                title=tr("ntfy.remote_cmd_toast_title", "📱 Mobile Fernsteuerung"),
                message=tr(
                    "ntfy.remote_cmd_ack_toast",
                    "Fernsteuerung: Benachrichtigung für Fall #{case_id} quittiert.",
                    case_id=case_id,
                ),
            )
            return

        # 4. STANDBY TOGGLE / ON / OFF: standby:toggle | standby:on | standby:off
        if action == NTFY_CMD_PREFIX_STANDBY:
            mode = parts[1].lower() if len(parts) >= 2 else "toggle"
            if mode == "on":
                new_state = True
            elif mode == "off":
                new_state = False
            else:
                new_state = not self.is_on_call_active()
            self.toggle_on_call_mode(active=new_state)
            status_text = "aktiv" if new_state else "inaktiv"
            ToastNotification(
                self,
                title=tr("ntfy.remote_cmd_toast_title", "📱 Mobile Fernsteuerung"),
                message=tr(
                    "ntfy.remote_cmd_standby_toast",
                    "Fernsteuerung: Notdienst umgeschaltet ({status}).",
                    status=status_text,
                ),
            )
            return

    def _check_mobile_ntfy_reminders(self, due_cases: list[Any]) -> None:
        """Sends privacy-friendly mobile push notification when user is idle or screen is locked."""
        if not hasattr(self, "profile") or not hasattr(self.profile, "reminder_settings"):
            return

        reminder_settings = self.profile.reminder_settings
        if not getattr(reminder_settings, "mobile_ntfy_enabled", False):
            return

        topic = (getattr(reminder_settings, "mobile_ntfy_topic", "") or "").strip()
        if not topic:
            return

        is_on_call = bool(getattr(reminder_settings, "mobile_ntfy_on_call", False))

        from utils.idle_detector import IdleDetector
        idle_minutes = getattr(reminder_settings, "mobile_ntfy_idle_minutes", DEFAULT_NTFY_IDLE_MINUTES)
        idle_threshold_seconds = float(idle_minutes * SECONDS_PER_MINUTE)
        is_idle = IdleDetector.is_user_idle(idle_threshold_seconds)

        # Update auto-presence with already computed idle state
        if hasattr(self, "_update_team_presence_on_idle"):
            self._update_team_presence_on_idle(is_idle=is_idle)

        if not is_on_call and not is_idle:
            if getattr(self, "_ntfy_digest_queue", None):
                self._ntfy_digest_queue = []
            self._ntfy_last_digest_sent_at = 0.0
            return

        notified_ids = getattr(self, "_last_ntfy_notified_ids", set())
        from services.ntfy_service import NtfyService

        server_url = getattr(reminder_settings, "mobile_ntfy_server_url", DEFAULT_NTFY_SERVER_URL)
        all_active = self.get_all_active_cases_for_reminder() if hasattr(self, "get_all_active_cases_for_reminder") else due_cases

        notify_followups = getattr(reminder_settings, "mobile_ntfy_notify_followups", True)
        notify_prio1 = getattr(reminder_settings, "mobile_ntfy_notify_prio1", True)
        notify_handovers = getattr(reminder_settings, "mobile_ntfy_notify_handovers", True)
        notify_notes = getattr(reminder_settings, "mobile_ntfy_notify_customer_notes", False)

        current_user = ""
        current_role = ""
        user_obj = getattr(self.profile, "user", None) or getattr(self.profile, "user_info", None)
        if user_obj:
            current_user = getattr(user_obj, "name", "") or getattr(user_obj, "username", "")
            current_role = getattr(user_obj, "role", "") or getattr(user_obj, "department", "")

        candidates: list[tuple[int, Any, str, str, bool]] = []

        # 1. Prio 1 / Escalations
        if notify_prio1:
            for c in all_active:
                urg = str(getattr(getattr(c, "classification", None), "urgency_level", "")).upper()
                if urg in (UrgencyLevel.RED.value, "RED", "HOCH", "HIGH"):
                    cid = getattr(c, "case_id", "")
                    key = f"{cid}:{NTFY_EVENT_PRIO1}"
                    if key not in notified_ids and cid not in notified_ids:
                        candidates.append((NTFY_PRIO_MAX, c, NTFY_EVENT_PRIO1, key, False))

        # 2. Due followups
        if notify_followups:
            for c in due_cases:
                cid = getattr(c, "case_id", "")
                key = f"{cid}:{NTFY_EVENT_FOLLOWUP}"
                if key not in notified_ids and cid not in notified_ids:
                    prio_label = str(getattr(getattr(c, "classification", None), "urgency_level", "")).lower()
                    p = NTFY_PRIO_HIGH if prio_label in ("high", "hoch", "red", "rot") else NTFY_PRIO_DEFAULT
                    candidates.append((p, c, NTFY_EVENT_FOLLOWUP, key, True))

        # 3. Handovers & assignments
        if notify_handovers:
            for c in all_active:
                cid = getattr(c, "case_id", "")
                key = f"{cid}:{NTFY_EVENT_HANDOVER}"
                if key not in notified_ids and cid not in notified_ids:
                    assigned = str(getattr(c, "assigned_to", "") or "").strip().lower()
                    actor = str(getattr(getattr(c, "workflow_status", None), "current_actor", "") or "").strip().lower()
                    is_match = (current_user and assigned == current_user.lower()) or (current_role and actor == current_role.lower())
                    if is_match:
                        candidates.append((NTFY_PRIO_HIGH, c, NTFY_EVENT_HANDOVER, key, False))

        # 4. Customer / case notes
        if notify_notes:
            for c in all_active:
                cid = getattr(c, "case_id", "")
                key = f"{cid}:{NTFY_EVENT_NOTE}"
                if key not in notified_ids and cid not in notified_ids:
                    ws = getattr(c, "workflow_status", None)
                    note = str(getattr(ws, "followup_note", "") or "").strip()
                    timeline = getattr(c, "timeline", None)
                    has_note = bool(note or (timeline and len(timeline) > 0 and getattr(timeline[-1], "note", "")))
                    if has_note:
                        candidates.append((NTFY_PRIO_DEFAULT, c, NTFY_EVENT_NOTE, key, False))

        if not candidates:
            return

        # Sort so highest priority notifications dispatch first
        candidates.sort(key=lambda item: item[0], reverse=True)

        immediate = [c for c in candidates if c[2] == NTFY_EVENT_PRIO1]
        routine = [c for c in candidates if c[2] != NTFY_EVENT_PRIO1]

        # 1. Immediate dispatch for Prio 1 emergencies (Sofort-Bypass)
        if immediate:
            prio, top_case, event_type, dedup_key, is_overdue = immediate[0]
            cid = getattr(top_case, "case_id", "")
            prio_label = str(getattr(getattr(top_case, "classification", None), "urgency_level", getattr(getattr(top_case, "classification", None), "priority", "")) or "")

            title, message = NtfyService.format_case_alert(
                case_id=cid,
                priority_label=prio_label,
                is_overdue=is_overdue,
                event_type=event_type,
                anonymize=True,
                on_call=is_on_call,
            )
            tags = NtfyService.get_event_tags(event_type=event_type, on_call=is_on_call)

            actions = None
            if bool(getattr(reminder_settings, "mobile_ntfy_remote_control", False)) and cid:
                custom_resp = (getattr(reminder_settings, "mobile_ntfy_response_topic", "") or "").strip()
                resp_topic = custom_resp if custom_resp else f"{topic}{DEFAULT_NTFY_RESPONSE_TOPIC_SUFFIX}"
                actions = NtfyService.format_case_actions(
                    case_id=cid,
                    response_topic=resp_topic,
                    server_url=server_url,
                )

            NtfyService.send_notification_async(
                topic=topic,
                message=message,
                title=title,
                priority=prio,
                tags=tags,
                actions=actions,
                server_url=server_url,
            )

            notified_ids.add(dedup_key)
            if cid:
                notified_ids.add(cid)
            self._last_ntfy_notified_ids = notified_ids

        # 2. Routine events: Smart Digest or single dispatch
        if not routine:
            return

        digest_enabled = bool(getattr(reminder_settings, "mobile_ntfy_digest_enabled", DEFAULT_NTFY_DIGEST_ENABLED))
        if digest_enabled:
            digest_queue: list[dict[str, Any]] = getattr(self, "_ntfy_digest_queue", [])
            existing_keys = {item.get("dedup_key") for item in digest_queue}
            for prio, c, event_type, dedup_key, _is_overdue in routine:
                if dedup_key not in existing_keys and dedup_key not in notified_ids:
                    cid = getattr(c, "case_id", "")
                    digest_queue.append({
                        "case_id": cid,
                        "event_type": event_type,
                        "prio": prio,
                        "dedup_key": dedup_key,
                    })
                    existing_keys.add(dedup_key)
            self._ntfy_digest_queue = digest_queue

            digest_mins = getattr(reminder_settings, "mobile_ntfy_digest_minutes", DEFAULT_NTFY_DIGEST_MINUTES)
            now = time.monotonic()
            last_sent = getattr(self, "_ntfy_last_digest_sent_at", 0.0)
            if last_sent == 0.0:
                self._ntfy_last_digest_sent_at = now
                last_sent = now

            if (now - last_sent) >= (digest_mins * SECONDS_PER_MINUTE) and self._ntfy_digest_queue:
                title, message = NtfyService.format_digest_alert(self._ntfy_digest_queue, anonymize=True)
                tags = NtfyService.get_event_tags("digest", on_call=is_on_call)
                if is_on_call:
                    prefix = tr("ntfy.on_call_prefix", "[Notdienst] ")
                    title = f"{prefix}{title}"
                NtfyService.send_notification_async(
                    topic=topic,
                    message=message,
                    title=title,
                    priority=NTFY_PRIO_DEFAULT,
                    tags=tags,
                    server_url=server_url,
                )
                for item in self._ntfy_digest_queue:
                    notified_ids.add(item["dedup_key"])
                    if item.get("case_id"):
                        notified_ids.add(item["case_id"])
                self._ntfy_digest_queue = []
                self._ntfy_last_digest_sent_at = now
                self._last_ntfy_notified_ids = notified_ids
        else:
            if not immediate:
                prio, top_case, event_type, dedup_key, is_overdue = routine[0]
                cid = getattr(top_case, "case_id", "")
                prio_label = str(getattr(getattr(top_case, "classification", None), "urgency_level", getattr(getattr(top_case, "classification", None), "priority", "")) or "")

                title, message = NtfyService.format_case_alert(
                    case_id=cid,
                    priority_label=prio_label,
                    is_overdue=is_overdue,
                    event_type=event_type,
                    anonymize=True,
                    on_call=is_on_call,
                )
                tags = NtfyService.get_event_tags(event_type=event_type, on_call=is_on_call)

                actions = None
                if bool(getattr(reminder_settings, "mobile_ntfy_remote_control", False)) and cid:
                    custom_resp = (getattr(reminder_settings, "mobile_ntfy_response_topic", "") or "").strip()
                    resp_topic = custom_resp if custom_resp else f"{topic}{DEFAULT_NTFY_RESPONSE_TOPIC_SUFFIX}"
                    actions = NtfyService.format_case_actions(
                        case_id=cid,
                        response_topic=resp_topic,
                        server_url=server_url,
                    )

                NtfyService.send_notification_async(
                    topic=topic,
                    message=message,
                    title=title,
                    priority=prio,
                    tags=tags,
                    actions=actions,
                    server_url=server_url,
                )

                notified_ids.add(dedup_key)
                if cid:
                    notified_ids.add(cid)
                self._last_ntfy_notified_ids = notified_ids

    def open_followup_flyout(self):
        from ui.dialogs.followup_flyout_dialog import FollowupFlyoutDialog
        from utils.datetime_utils import parse_followup_datetime, get_local_now
        now = get_local_now()
        due_cases = []

        for c in self.get_all_active_cases_for_reminder():
            if c.workflow_status.followup_at:
                dt = parse_followup_datetime(c.workflow_status.followup_at)
                if dt and dt <= now:
                    due_cases.append(c)

        def on_refresh():
            self.storage_service.save_cases(self.cases)
            self.refresh_views()
            self.check_due_followups()

        FollowupFlyoutDialog(self, due_cases, on_case_selected=self.on_case_selected, on_refresh=on_refresh)

    def on_closing(self):
        """Minimize to system tray instead of closing the application."""
        logger.info("Minimizing to system tray...")
        from ui.widgets.ctk_tooltip import CTkTooltip
        CTkTooltip.dismiss_all()
        if self.is_view_built(LayoutMode.COCKPIT.value):
            self.cockpit_view.save_sash_widths()
        self.storage_service.save_profile(self.profile)
        self.storage_service.flush_all_saves()
        self._remember_window_state()
        self.withdraw()

    def find_case_by_id(self, case_id: str) -> Case | None:
        return next((c for c in self.cases if c.case_id == case_id), None)

    def request_open_case(self, case_id: str) -> bool:
        """Brings the app forward and opens one case by its id.

        Entry point for every out-of-process route into a case: the clicked
        Windows notification, and `--open-case` on a cold start.
        """
        case = self.find_case_by_id(case_id)
        if case is None:
            logger.warning(f"Open-case request for unknown case {case_id}")
            self.bring_to_foreground()
            return False

        # The tray icon would otherwise replay the toast's own callback later and
        # pull the user into a second case they never asked for.
        self._pending_notification_callback = None
        try:
            self.switch_to_cockpit_view_for_case(case)
        except Exception as err:
            logger.warning(f"Could not open case {case_id} from notification: {err}")
            return False
        return True

    def _poll_open_case_request(self):
        """Refreshes the instance lock and acts on a pending case hand-off."""
        service = getattr(self, "instance_service", None)
        # Only the instance holding the lock answers hand-offs; a second app on
        # the same workspace would otherwise race it for the request file. A
        # second app does keep trying, so when the first one is closed the one
        # left open takes over within a poll instead of leaving clicks
        # unanswered until the next restart.
        if service is not None and self.__dict__.get("tk") is not None and (service.owns_lock or service.acquire()):
            try:
                # Measured against the clock rather than counted in ticks: a tick
                # count silently breaks as soon as the poll interval changes.
                now = time.monotonic()
                last_beat = getattr(self, "_last_heartbeat_at", 0.0)
                if now - last_beat >= HEARTBEAT_INTERVAL_SECONDS:
                    self._last_heartbeat_at = now
                    service.heartbeat()

                case_id = service.consume_open_case_request()
                if case_id:
                    self.request_open_case(case_id)
            except Exception as err:
                logger.warning(f"Open-case poll failed: {err}")

        try:
            self._open_case_timer_id = self.after(OPEN_CASE_POLL_INTERVAL_MS, self._poll_open_case_request)
        except Exception:
            pass

    def _on_restore_from_tray(self):
        """Restore the application window from the system tray."""
        self.bring_to_foreground()
        if hasattr(self, "_pending_notification_callback") and self._pending_notification_callback:
            cb = self._pending_notification_callback
            self._pending_notification_callback = None
            try:
                cb()
            except Exception as e:
                logger.warning(f"Error executing pending notification callback: {e}")

    def _on_quit_from_tray(self):
        """Fully quit the application from the system tray context menu."""
        self.after(0, self.on_quit_app)

    def _confirm_quit_with_open_checkout_tasks(self) -> bool:
        """Ask for confirmation before quitting if enabled and checkout tasks remain undone."""
        if getattr(self, "_e2e_shutting_down", False):
            return True
        cs = getattr(getattr(self, "profile", None), "checkout_settings", None)
        if cs is None or not getattr(cs, "warn_open_tasks_on_quit", False):
            return True

        from services.checkout_task_service import CheckoutTaskService

        open_tasks = CheckoutTaskService.get_open_tasks_for_date(cs)
        if not open_tasks:
            return True

        try:
            if not self.winfo_viewable() or self.state() == WINDOW_STATE_ICONIC:
                self.deiconify()
                self._apply_remembered_window_state()
        except Exception:
            pass

        task_lines = [f"• {t.get('text', '')}" for t in open_tasks[:CHECKOUT_QUIT_WARN_MAX_TASKS]]
        if len(open_tasks) > CHECKOUT_QUIT_WARN_MAX_TASKS:
            task_lines.append(
                tr(
                    "checkout_panel.quit_warn_more",
                    "… und {count} weitere",
                    count=len(open_tasks) - CHECKOUT_QUIT_WARN_MAX_TASKS,
                )
            )
        tasks_text = "\n".join(task_lines)

        from ui.dialogs.confirm_dialog import ask_confirmation

        confirmed = ask_confirmation(
            self,
            message=tr(
                "checkout_panel.quit_warn_msg",
                "Im Feierabend-Panel sind noch {count} unerledigte Aufgaben offen:\n{tasks}\n\nMöchtest du die App trotzdem beenden?",
                count=len(open_tasks),
                tasks=tasks_text,
            ),
            title=tr("checkout_panel.quit_warn_title", "Unerledigte Aufgaben im Feierabend-Panel"),
            confirm_text=tr("checkout_panel.quit_warn_confirm_btn", "Trotzdem beenden"),
            cancel_text=tr("common.cancel", "Abbrechen"),
        )
        if not confirmed:
            if not getattr(self, "_is_checkout_visible", False):
                self.show_checkout_panel()
            return False
        return True

    def on_quit_app(self):
        """Fully quit the application via the in-app Beenden button."""
        if not self._confirm_quit_with_open_checkout_tasks():
            return
        logger.info("Quitting application...")
        if self.is_view_built(LayoutMode.COCKPIT.value):
            self.cockpit_view.save_sash_widths()
        self.storage_service.save_profile(self.profile)
        self.storage_service.flush_all_saves()
        self.tray_service.stop()
        self.destroy()

    def _start_quick_capture_hotkey(self) -> None:
        # Tests start the whole app; they must not grab a hotkey of the real desktop.
        if "PYTEST_CURRENT_TEST" in os.environ:
            return
        service = GlobalHotkeyService(QUICK_CAPTURE_HOTKEY)
        if not service.start():
            logger.warning("Quick-capture hotkey %s is not available.", QUICK_CAPTURE_HOTKEY)
            return
        self._global_hotkey = service
        self._poll_quick_capture_hotkey()

    def _poll_quick_capture_hotkey(self) -> None:
        service = self.__dict__.get("_global_hotkey")
        if service is None:
            return
        if service.consume():
            self.open_quick_capture_dialog()
        self._hotkey_poll_id = self.after(QUICK_CAPTURE_POLL_MS, self._poll_quick_capture_hotkey)

    def _stop_quick_capture_hotkey(self) -> None:
        poll_id = self.__dict__.get("_hotkey_poll_id")
        if poll_id is not None:
            try:
                self.after_cancel(poll_id)
            except Exception:
                pass
            self._hotkey_poll_id = None
        service = self.__dict__.get("_global_hotkey")
        if service is not None:
            service.stop()
            self._global_hotkey = None

    def destroy(self):
        from services.i18n_service import get_i18n
        self._stop_quick_capture_hotkey()
        # Stop the hourly scoring timer first: if it fires during shutdown it
        # calls self.after() on an already destroyed root and raises TclError.
        timer = getattr(self, "_scoring_timer", None)
        if timer is not None:
            try:
                timer.cancel()
            except Exception as timer_err:
                logger.warning(f"Could not cancel scoring timer: {timer_err}")
            self._scoring_timer = None
        listener = getattr(self, "ntfy_listener", None)
        if listener is not None:
            try:
                listener.stop()
            except Exception as listener_err:
                logger.warning(f"Could not stop ntfy listener: {listener_err}")
            self.ntfy_listener = None
        update_timer = self.__dict__.get("_update_check_timer_id")
        if update_timer is not None:
            try:
                self.after_cancel(update_timer)
            except Exception:
                pass
            self._update_check_timer_id = None
        unlock_timer = self.__dict__.get("_unlock_check_timer_id")
        if unlock_timer is not None:
            try:
                self.after_cancel(unlock_timer)
            except Exception:
                pass
            self._unlock_check_timer_id = None
        try:
            get_i18n().unregister_listener(self.on_language_changed)
        except Exception:
            pass
        super().destroy()
