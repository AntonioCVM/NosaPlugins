# -*- coding: utf-8 -*-
"""
NOSAWindow — Base WPF window class for all NOSA pyRevit plugins.

Provides:
  - NOSA theme (Century Gothic, #FF5F00 accent, light/dark)
  - Per-plugin config persistence (JSON)
  - Standard result reporting
  - Loading/progress helpers
  - Shared log panel helpers
"""
import os
import sys

from pyrevit.forms import WPFWindow
import System.Windows

from nosa_utils.json_io import read_json, write_json
from nosa_utils.theme import ThemeManager
from nosa_utils.logging import Logger
from nosa_utils.telemetry import log_swallowed
from nosa_utils.strings import t
_LOG = u'nosa_utils.base_window'

logger = Logger()


def _create_nosa_window(window_class, args, kwargs):
    """Instantiate a NOSAWindow subclass, reporting init failures; None if it failed."""
    from pyrevit import forms
    name = getattr(window_class, '__name__', 'NOSA plugin')
    win = None
    try:
        win = window_class(*args, **kwargs)
    except TypeError as e:
        try:
            msg = unicode(e)  # IronPython 2.7
        except NameError:
            msg = str(e)  # CPython 3
        if u'2 given' in msg and (u'3 arguments' in msg or u'3 argument' in msg):
            try:
                from pyrevit import revit
                uidoc = getattr(revit, 'uidoc', None)
                if uidoc is not None:
                    win = window_class(*(args + (uidoc,)), **kwargs)
                else:
                    raise
            except Exception:
                forms.alert(
                    u'{} failed to initialise:\n{}'.format(name, e),
                    title=t(u'window.error.title'))
                return None
        else:
            forms.alert(
                u'{} failed to initialise:\n{}'.format(name, e),
                title=t(u'window.error.title'))
            return None
    except Exception as e:
        # Prefer full traceback — IronPython NameError often shows only
        # the bare name (e.g. "Name"), which is useless alone.
        detail = u'{}'.format(e)
        try:
            import traceback
            detail = u'{}\n\n{}'.format(e, traceback.format_exc())
        except Exception:
            log_swallowed(_LOG, u'_create_nosa_window')
        forms.alert(
            u'{} failed to initialise:\n{}'.format(name, detail),
            title=t(u'window.error.title'))
        return None
    if not getattr(win, '_init_ok', True):
        try:
            win.Close()
        except Exception:
            log_swallowed(_LOG, u'_create_nosa_window')
        return None
    return win


def _record_launch(window_class, win):
    try:
        from nosa_utils import usage as _usage
        name = getattr(window_class, '__name__', 'NOSA plugin')
        _key = _usage.resolve_launch_key(
            window_class, getattr(win, '_plugin_key', None) or name)
        _usage.record(_key)
    except Exception:
        log_swallowed(_LOG, u'_record_launch')


def launch_nosa_window(window_class, *args, **kwargs):
    """
    Instantiate a NOSAWindow subclass and show it.
    Surfaces init / ShowDialog failures via forms.alert (avoids blank AzureAD window).
    """
    from pyrevit import forms
    name = getattr(window_class, '__name__', 'NOSA plugin')
    win = _create_nosa_window(window_class, args, kwargs)
    if win is None:
        return None
    try:
        win.ShowDialog()
    except Exception as e:
        forms.alert(
            u'{} error while open:\n{}'.format(name, e),
            title=t(u'window.error.title'))
        return win
    _record_launch(window_class, win)
    return win


def launch_nosa_window_modeless(window_class, *args, **kwargs):
    """
    Show a NOSAWindow subclass modeless, one instance per Revit session:
    a second click brings the open window forward. The window must run
    every model change through an ExternalEvent, and the calling
    script.py must set __persistentengine__ = True.
    """
    key = u'NOSA.modeless.{}'.format(getattr(window_class, '__name__', 'window'))
    domain = System.AppDomain.CurrentDomain
    existing = domain.GetData(key)
    if existing is not None:
        try:
            if existing.IsLoaded:
                existing.Activate()
                return existing
        except Exception:
            log_swallowed(_LOG, u'launch_nosa_window_modeless')
    win = _create_nosa_window(window_class, args, kwargs)
    if win is None:
        return None
    domain.SetData(key, win)
    win.Closed += lambda sender, e: domain.SetData(key, None)
    win.Show()
    _record_launch(window_class, win)
    return win


from nosa_utils.paths import configs_dir

_CONFIGS_ROOT = configs_dir()

_MIN_RESTORED_SIZE = 300.0


def is_usable_window_size(width, height):
    """True when a saved window size is large enough to restore."""
    return width >= _MIN_RESTORED_SIZE and height >= _MIN_RESTORED_SIZE


class NOSAWindow(WPFWindow):
    """
    Base class for all NOSA WPF windows.

    Subclass usage:
        class MyWindow(NOSAWindow):
            def __init__(self, doc):
                NOSAWindow.__init__(self, os.path.join(os.path.dirname(__file__), 'ui.xaml'), 'my_plugin')
                self.doc = doc
                self.InitializeData()
    """

    def __init__(self, xaml_path, plugin_key):
        """
        Args:
            xaml_path  (str): Absolute path to ui.xaml.
            plugin_key (str): Short unique key used for config file name, e.g. 'health_score'.
        """
        self._init_ok = False
        self._plugin_key = plugin_key
        try:
            WPFWindow.__init__(self, xaml_path)
            self._merge_shared_theme()
            self._config_file = os.path.join(_CONFIGS_ROOT, '_{}.json'.format(plugin_key))
            self._ensure_config_dir()
            self.dark_mode = ThemeManager.load_theme()
            self.ApplyTheme(self.dark_mode)
            self._restore_window_size()
            self.PreviewKeyDown += self._nosa_key_down
            self._init_ok = True
        except Exception as e:
            self._init_ok = False
            from pyrevit import forms
            forms.alert(
                u'{} — XAML / window load failed:\n{}'.format(plugin_key, e),
                title=t(u'window.error.title'))
            raise

    # ------------------------------------------------------------------
    # Shared visual style (NosaTheme.xaml)
    # ------------------------------------------------------------------

    def _merge_shared_theme(self):
        """
        Merge lib/nosa_utils/NosaTheme.xaml into this window's own
        Resources, so every NOSAWindow-based plugin picks up the shared
        button/DataGrid/checkbox/etc. styling without having to paste the
        style block into each plugin's own ui.xaml.

        WPF resolves a resource key by checking the window's own Resources
        first and only falling back to MergedDictionaries — so a plugin
        that already defines its own Style for the same TargetType/key
        keeps that local one untouched; this only fills gaps.

        Deliberately swallows every error here rather than letting it
        propagate: a plugin must still open normally (with whatever
        styling it already had) if the shared theme file is missing,
        moved, or fails to parse for any reason. Never let a shared
        cosmetic resource take down an actual working tool.
        """
        try:
            theme_path = os.path.join(os.path.dirname(__file__), 'NosaTheme.xaml')
            if not os.path.exists(theme_path):
                return
            import clr
            clr.AddReference('PresentationFramework')
            from System.Windows.Markup import XamlReader
            from System.IO import FileStream, FileMode, FileAccess
            stream = FileStream(theme_path, FileMode.Open, FileAccess.Read)
            try:
                shared_dict = XamlReader.Load(stream)
            finally:
                stream.Close()
            self.Resources.MergedDictionaries.Add(shared_dict)
            self._apply_shared_control_styles(shared_dict)
            # Second pass after the window is actually shown: some plugins
            # populate ListBox/DataGrid items (which generate their own
            # ComboBox/CheckBox instances from a DataTemplate) only after
            # __init__ runs, so those didn't exist yet for the first walk
            # above. Re-running once Loaded fires catches those too, and
            # is cheap insurance against the first pass ever missing
            # anything for whatever reason.
            self._nosa_shared_dict = shared_dict
            self.Loaded += self._reapply_shared_control_styles_on_load
        except Exception as e:
            logger.debug("NOSAWindow: could not merge shared theme ({}): {}".format(
                self._plugin_key, e))

    def _reapply_shared_control_styles_on_load(self, sender, args):
        try:
            self._apply_shared_control_styles(self._nosa_shared_dict)
        except Exception as e:
            logger.debug("NOSAWindow: reapply on Loaded failed ({}): {}".format(
                self._plugin_key, e))

    def _apply_shared_control_styles(self, shared_dict):
        """
        Belt-and-braces on top of the MergedDictionaries.Add() above.
        WPF is supposed to resolve implicit (TargetType-only) styles
        dynamically even for elements created before the merge, but that
        wasn't reliably reaching Button in practice across plugins here —
        so this walks the window's logical tree and explicitly assigns
        the shared style to any Button / TextBox / ComboBox / CheckBox /
        RadioButton / DataGrid that doesn't already have its own local
        Style set.

        Only ever touches the Style property, and only when the element
        has no local Style value of its own (ReadLocalValue == Unset) —
        a plugin's own explicit Style="{StaticResource ...}" on a specific
        button is left completely alone. Style changes rendering only:
        Click handlers, bindings, IsChecked, Content — everything that
        makes a control actually DO something — live on separate
        properties this never reads or writes.
        """
        try:
            from System.Windows.Controls import Button, TextBox, ComboBox, CheckBox, RadioButton, DataGrid
            from System.Windows import LogicalTreeHelper, DependencyObject, FrameworkElement, DependencyProperty

            target_types = [Button, TextBox, ComboBox, CheckBox, RadioButton, DataGrid]
            styles = []
            for t in target_types:
                try:
                    s = shared_dict[t]
                except Exception:
                    s = None
                if s is not None:
                    styles.append((t, s))
            if not styles:
                return

            def visit(node):
                for t, style in styles:
                    if isinstance(node, t):
                        try:
                            if node.ReadLocalValue(FrameworkElement.StyleProperty) == DependencyProperty.UnsetValue:
                                node.Style = style
                        except Exception:
                            log_swallowed(_LOG, u'visit')
                        break
                if isinstance(node, DependencyObject):
                    try:
                        for child in LogicalTreeHelper.GetChildren(node):
                            if child is not None:
                                visit(child)
                    except Exception:
                        log_swallowed(_LOG, u'visit')

            visit(self)
        except Exception as e:
            logger.debug("NOSAWindow: could not apply shared control styles ({}): {}".format(
                self._plugin_key, e))

    # ------------------------------------------------------------------
    # Window size persistence (resizable windows only)
    # ------------------------------------------------------------------

    def _nosa_key_down(self, sender, args):
        """Esc closes the window, Enter presses the button marked IsDefault; both leave open menus and text editing alone."""
        try:
            from System.Windows import RoutedEventArgs
            from System.Windows.Input import Key, Keyboard
            from System.Windows.Controls import Button, ComboBox, TextBox, DataGrid, DataGridCell
            focused = Keyboard.FocusedElement
            if args.Key == Key.Escape:
                if isinstance(focused, ComboBox) and focused.IsDropDownOpen:
                    return
                if isinstance(focused, TextBox) and isinstance(focused.Parent, DataGridCell):
                    return
                args.Handled = True
                self.Close()
            elif args.Key == Key.Enter:
                if isinstance(focused, (Button, ComboBox, DataGrid)):
                    return
                if isinstance(focused, TextBox) and focused.AcceptsReturn:
                    return
                default = self._find_default_button(self)
                if default is not None and default.IsEnabled and default.IsVisible:
                    args.Handled = True
                    default.RaiseEvent(RoutedEventArgs(Button.ClickEvent))
        except Exception:
            log_swallowed(_LOG, u'_nosa_key_down')

    def _find_default_button(self, root):
        """The first Button with IsDefault set, searching the visual tree; None if there is none."""
        from System.Windows import Media
        from System.Windows.Controls import Button
        stack = [root]
        while stack:
            node = stack.pop()
            if isinstance(node, Button) and node.IsDefault:
                return node
            for i in range(Media.VisualTreeHelper.GetChildrenCount(node)):
                stack.append(Media.VisualTreeHelper.GetChild(node, i))
        return None

    def _is_resizable(self):
        try:
            return str(self.ResizeMode) in ('CanResize', 'CanResizeWithGrip')
        except Exception:
            return False

    def _restore_window_size(self):
        if not self._is_resizable():
            return
        try:
            cfg = self.LoadConfig()
            w = float(cfg.get('win_w', 0))
            h = float(cfg.get('win_h', 0))
            if is_usable_window_size(w, h):
                sw = System.Windows.SystemParameters.PrimaryScreenWidth
                sh = System.Windows.SystemParameters.PrimaryScreenHeight
                self.Width  = min(w, sw)
                self.Height = min(h, sh)
        except Exception:
            log_swallowed(_LOG, u'_restore_window_size')
        try:
            self.Closing += self._nosa_save_window_size
        except Exception:
            log_swallowed(_LOG, u'_restore_window_size')

    def _nosa_save_window_size(self, sender, args):
        if not self._is_resizable():
            return
        try:
            w, h = float(self.ActualWidth), float(self.ActualHeight)
            # A window closed before it was ever shown reports 0 x 0
            if not is_usable_window_size(w, h):
                return
            cfg = self.LoadConfig()
            cfg['win_w'] = w
            cfg['win_h'] = h
            self.SaveConfig(cfg)
        except Exception:
            log_swallowed(_LOG, u'_nosa_save_window_size')

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------

    def ApplyTheme(self, dark_mode):
        self.dark_mode = dark_mode
        colors = ThemeManager.get_colors(dark_mode)

        def media(c):
            # ThemeManager speaks System.Drawing; WPF brushes need System.Windows.Media colours
            # (assigning the Drawing colour failed silently, so dark mode never applied — T8, 2026-10-04)
            from System.Windows.Media import Color as MediaColor
            return MediaColor.FromArgb(c.A, c.R, c.G, c.B)
        from System.Windows.Media import SolidColorBrush
        for key, name in (("BgColor", 'bg'), ("PanelColor", 'panel'), ("TextColor", 'text'),
                          ("AccentColor", 'accent'), ("BorderColor", 'border')):
            try:
                brush = self.Resources[key]
                if brush.IsFrozen:
                    # WPF freezes a brush a style or template shares: a new one, every DynamicResource follows it
                    # (2026-10-18: dark mode left the panels white)
                    self.Resources[key] = SolidColorBrush(media(colors[name]))
                else:
                    brush.Color = media(colors[name])
            except Exception as e:
                logger.debug("NOSAWindow.ApplyTheme {}: {}".format(key, e))

    def Theme_Toggled(self, sender, args):
        """Wire CheckBox.Click="Theme_Toggled" in XAML for dark-mode toggle."""
        chk = sender
        new_mode = chk.IsChecked == True
        if new_mode != self.dark_mode:
            ThemeManager.save_theme(new_mode)
            self.ApplyTheme(new_mode)
            cfg = self.LoadConfig()
            cfg['dark_mode'] = new_mode
            self.SaveConfig(cfg)

    # ------------------------------------------------------------------
    # Config persistence
    # ------------------------------------------------------------------

    def _ensure_config_dir(self):
        if not os.path.exists(_CONFIGS_ROOT):
            try:
                os.makedirs(_CONFIGS_ROOT)
            except (OSError, IOError) as e:
                logger.debug("NOSAWindow: could not create config dir: {}".format(e))

    def SaveConfig(self, data):
        """Persist dict to plugin config file."""
        try:
            write_json(self._config_file, data)
        except (OSError, IOError, TypeError, ValueError) as e:
            logger.debug("NOSAWindow.SaveConfig ({}): {}".format(self._plugin_key, e))

    def LoadConfig(self):
        """Load plugin config dict; returns {} on any error."""
        try:
            if os.path.exists(self._config_file):
                return read_json(self._config_file)
        except Exception as e:
            logger.debug("NOSAWindow.LoadConfig ({}): {}".format(self._plugin_key, e))
        return {}

    # ------------------------------------------------------------------
    # Loading / progress
    # ------------------------------------------------------------------

    def _tint_loading_panel(self):
        """Overlay background follows the theme: the XAML hard-codes a light veil."""
        try:
            from System.Windows.Media import Color as MediaColor, SolidColorBrush
            c = ThemeManager.get_colors(bool(getattr(self, 'dark_mode', False)))['bg']
            self.LoadingPanel.Background = SolidColorBrush(MediaColor.FromArgb(0xCC, c.R, c.G, c.B))
        except Exception:
            log_swallowed(_LOG, u'_tint_loading_panel')

    def SetLoading(self, is_loading, message=None):
        """
        Toggle a loading overlay named 'LoadingPanel' (Visibility) and an
        optional status label named 'TxtStatus'.  Both are optional — if the
        control doesn't exist the call is silently ignored.
        """
        message = message or t(u'loading.default')
        vis = System.Windows.Visibility
        state = vis.Visible if is_loading else vis.Collapsed
        if is_loading:
            self._tint_loading_panel()
        try:
            self.LoadingPanel.Visibility = state
        except Exception:
            log_swallowed(_LOG, u'SetLoading')
        try:
            self.ProcessBar.IsIndeterminate = is_loading
        except Exception:
            log_swallowed(_LOG, u'SetLoading')
        if message:
            try:
                (self.TxtLoadingMsg if hasattr(self, 'TxtLoadingMsg') else self.TxtStatus).Text = message
            except Exception:
                log_swallowed(_LOG, u'SetLoading')
        if is_loading:
            self._paint_now()

    def _paint_now(self):
        """Let WPF draw what was just changed: the work that follows blocks the UI thread."""
        try:
            import System
            from System.Windows.Threading import DispatcherPriority
            self.Dispatcher.Invoke(System.Action(lambda: None), DispatcherPriority.Render)
        except Exception:
            log_swallowed(_LOG, u'_paint_now')

    def SetProgress(self, current, total, message=None):
        """
        Determinate progress on 'ProcessBar' (0..total) with optional status
        text on 'TxtStatus'. Pumps the WPF dispatcher so the bar repaints
        during long loops. Both controls are optional — silently ignored
        if absent. Call SetLoading(False) when done to reset.
        """
        try:
            self.ProcessBar.IsIndeterminate = False
            self.ProcessBar.Minimum = 0
            self.ProcessBar.Maximum = max(1, int(total))
            self.ProcessBar.Value   = min(int(current), int(total))
        except Exception:
            log_swallowed(_LOG, u'SetProgress')
        if message:
            try:
                self.TxtStatus.Text = message
            except Exception:
                log_swallowed(_LOG, u'SetProgress')
        try:
            import System
            from System.Windows.Threading import DispatcherPriority
            self.Dispatcher.Invoke(System.Action(lambda: None),
                                   DispatcherPriority.Background)
        except Exception:
            log_swallowed(_LOG, u'SetProgress')

    def LogLine(self, msg):
        """Append a line to a TextBox named 'TxtLog' (optional)."""
        try:
            self.TxtLog.AppendText(msg + "\n")
            self.TxtLog.ScrollToEnd()
        except Exception:
            log_swallowed(_LOG, u'LogLine')

    # ------------------------------------------------------------------
    # Standard result dialog
    # ------------------------------------------------------------------

    def ShowResult(self, created=0, skipped=0, failed=0, extra_lines=None):
        """
        Show a unified result message box.
        Pass extra_lines=['Note: ...'] for additional context.
        """
        from pyrevit import forms
        msg = "Created: {}\nSkipped: {}\nFailed:  {}".format(created, skipped, failed)
        if extra_lines:
            msg += "\n\n" + "\n".join(extra_lines)
        title = t(u'result.title.done' if failed == 0 else u'result.title.errors')
        forms.alert(msg, title=title)

    # ------------------------------------------------------------------
    # Sidebar tab switching (shared pattern)
    # ------------------------------------------------------------------

    def SwitchTab(self, btn_name, tabs_dict):
        """
        tabs_dict: {'BtnTabX': self.GridX, ...}
        Hides all grids, shows the selected one, updates Tag="Selected" on buttons.
        """
        vis = System.Windows.Visibility
        for name, grid in tabs_dict.items():
            grid.Visibility = vis.Collapsed
        if btn_name in tabs_dict:
            tabs_dict[btn_name].Visibility = vis.Visible
        for name in tabs_dict.keys():
            try:
                btn = getattr(self, name)
                btn.Tag = "Selected" if name == btn_name else ""
            except Exception:
                log_swallowed(_LOG, u'SwitchTab')
