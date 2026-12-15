# -*- coding: utf-8 -*-
"""QRCode pushbutton: WPF code-behind (generation and titleblock placement)."""

import os
import shutil
import sys
import traceback

import System
import System.Windows
import System.Windows.Media as Media
import System.Windows.Input as Input
from nosa_utils.telemetry import log_error, log_swallowed
_LOG = u'qrcode'

# ---------------------------------------------------------------------------
# Ensure the lib/ folder is on the path (local lib for qr_generator; extension lib for nosa_utils)
# ---------------------------------------------------------------------------
_local_lib = os.path.dirname(__file__)
if _local_lib not in sys.path:
    sys.path.insert(0, _local_lib)

_ext_lib = os.path.abspath(os.path.join(_local_lib, '..', '..', '..', '..', 'lib'))
if _ext_lib not in sys.path:
    sys.path.insert(0, _ext_lib)

import qr_generator   # noqa: E402
from nosa_utils import qr_encoder, qr_vector
from nosa_utils.base_window import NOSAWindow


def _clean_url(url):
    return qr_encoder.clean_share_url(url)


def _load_tb_logic():
    """
    Execute tb_logic.py directly from source every time.

    Uses compile() + exec() so no .pyc bytecode cache, sys.modules entry,
    or importlib cache is ever consulted.  Works in IronPython 2.7 (.NET 4.8)
    and IronPython 3.x (.NET 8) – both Revit 2024 and 2026/2027.
    """
    import types
    tb_path = os.path.join(_local_lib, 'tb_logic.py')
    mod = types.ModuleType('_tb_logic_live')
    mod.__file__ = tb_path
    if _local_lib not in sys.path:
        sys.path.insert(0, _local_lib)
    with open(tb_path, 'rb') as fh:
        src = fh.read()
    exec(compile(src, tb_path, 'exec'), mod.__dict__)  # noqa: S102
    return mod


def _path_to_wpf_bitmap(png_path):
    """Load a PNG file into a WPF BitmapImage without keeping the file open."""
    from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
    from System import Uri, UriKind

    bmp = BitmapImage()
    bmp.BeginInit()
    bmp.UriSource  = Uri(png_path, UriKind.Absolute)
    bmp.CacheOption = BitmapCacheOption.OnLoad
    bmp.EndInit()
    bmp.Freeze()
    return bmp


# ---------------------------------------------------------------------------
# Window
# ---------------------------------------------------------------------------

class QRCodeWindow(NOSAWindow):
    """Main QR Code Generator window (generation + titleblock placement)."""

    def __init__(self, doc=None, uidoc=None):
        xaml = os.path.join(os.path.dirname(__file__), 'ui.xaml')
        NOSAWindow.__init__(self, xaml, 'qr_code')
        self._doc      = doc    # Revit Document (may be None outside Revit context)
        self._result   = None   # temporary PNG of the last generated code
        self._vector   = None   # qr_vector geometry of the last code when it is a vector code
        self._busy     = False  # titleblock update running: keep the PNG and the controls untouched
        self.Closed   += self._discard_result
        self.ChkDarkMode.IsChecked = bool(self.dark_mode)

    # ------------------------------------------------------------------
    # Cleanup and errors
    # ------------------------------------------------------------------

    def _discard_result(self, sender=None, args=None):
        if self._result and not self._busy:
            qr_generator.discard(self._result)
            self._result = None

    def _log_failure(self, where, error):
        """Write the current exception to nosa_errors.log."""
        try:
            version = self._doc.Application.VersionNumber
        except Exception:
            version = None  # no document: the entry is still written
        log_error(u'QRCode/' + where, u'{}'.format(error), traceback.format_exc(), version)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def TxtUrl_KeyDown(self, sender, args):
        if self._busy:
            return
        if args.Key == Input.Key.Return:
            self._do_generate()

    def Generate_Click(self, sender, args):
        if self._busy:
            return
        self._do_generate()

    def Save_Click(self, sender, args):
        if self._busy or self._result is None:
            return

        import Microsoft.Win32 as Win32

        dlg = Win32.SaveFileDialog()
        dlg.Title      = 'Save NOSA QR Code'
        dlg.Filter     = 'PNG Image (*.png)|*.png'
        dlg.DefaultExt = 'png'
        dlg.FileName   = 'NOSA_QR.png'

        if dlg.ShowDialog() == True:  # noqa: E712
            path = dlg.FileName
            try:
                shutil.copy(self._result, path)
                self._set_status(
                    u'\u2713  Saved \u2192 {}'.format(os.path.basename(path)), ok=True
                )
            except Exception as e:
                self._log_failure(u'Save', e)
                self._set_status(u'The PNG could not be saved: {}'.format(e), error=True)

    # ------------------------------------------------------------------
    # Core logic
    # ------------------------------------------------------------------

    def _do_generate(self):
        url = (self.TxtUrl.Text or '').strip()
        if not url or url == 'https://':
            self._set_status('Please enter a URL or text to encode.', error=True)
            return

        self._set_status(u'Generating\u2026')
        self.BtnGenerate.IsEnabled = False
        self.BtnSave.IsEnabled = False
        self.BtnPlaceTB.IsEnabled = False
        self._discard_result()
        self._vector = None
        self.PreviewImage.Source       = None
        self.PreviewImage.Visibility   = System.Windows.Visibility.Collapsed
        self.RectChecker.Visibility    = System.Windows.Visibility.Collapsed
        self.TxtPlaceholder.Visibility = System.Windows.Visibility.Visible

        self.SetLoading(True, u'Generating the QR code\u2026')
        try:
            # Clean the URL locally (strip SharePoint tracking params)
            url, was_shortened = _clean_url(url)
            direct_note = u''
            if self.ChkDirectPath.IsChecked:
                direct, converted = qr_encoder.direct_path_url(url)
                if converted:
                    url, was_shortened = direct, True
                    direct_note = u'  \u2022  direct folder path (opens only for people with access)'
                else:
                    direct_note = u'  \u2022  no SharePoint library link found: direct path not applied'
            if self.ChkStripE.IsChecked:
                without_id = qr_generator.strip_link_id(url)
                if without_id != url:
                    url, was_shortened = without_id, True
            if was_shortened:
                self.TxtUrl.Text = url

            vector_plan = None
            if self.ChkVector.IsChecked:
                vector_plan = qr_vector.plan(url)
                if not vector_plan.ok:
                    self._set_status(vector_plan.message, error=True)
                    return
                modules = vector_plan.modules
                self._result = qr_generator.generate_vector_preview(vector_plan.geometry)
                self._vector = vector_plan.geometry
            else:
                modules = qr_generator.module_count(url)
                self._result = qr_generator.generate_nosa_qr(url)
                self._vector = None

            bmp = _path_to_wpf_bitmap(self._result)
            self.PreviewImage.Source     = bmp
            self.PreviewImage.Visibility = System.Windows.Visibility.Visible
            self.RectChecker.Visibility  = System.Windows.Visibility.Visible
            self.TxtPlaceholder.Visibility = System.Windows.Visibility.Collapsed

            self.BtnSave.IsEnabled = True
            if self._doc is not None:
                self.BtnPlaceTB.IsEnabled = True

            short_note = u'  \u2022  URL cleaned (extra parameters removed)' if was_shortened else u''
            if vector_plan is not None:
                logo_mm = vector_plan.geometry['logo_width_mm']
                kind = (u'vector  \u2022  {0}\u00d7{0} modules  \u2022  {1} correction  \u2022  '.format(modules, vector_plan.ecc)
                        + (u'logo {:.1f} mm'.format(logo_mm) if logo_mm else u'no logo (the centre is kept for scanning)'))
            else:
                kind = u'1200 dpi  \u2022  {0}\u00d7{0} modules'.format(modules)
            self._set_status(u'\u2713  Ready  \u2022  24\u00d724 mm  \u2022  ' + kind + short_note + direct_note, ok=True)

        except qr_encoder.QRDataTooLong as e:
            self._set_status(u'{} Please use a shorter link.'.format(e), error=True)
        except Exception as e:
            self._log_failure(u'Generate', e)
            self._set_status(u'The QR code could not be generated: {} '
                             u'(details in nosa_errors.log).'.format(e), error=True)
        finally:
            self.SetLoading(False)
            self.BtnGenerate.IsEnabled = True

    def PlaceTitleblocks_Click(self, sender, args):
        """Replace the QR in every unique titleblock family in the project."""
        if self._result is None or self._doc is None:
            return

        self._busy = True
        self.BtnPlaceTB.IsEnabled = False
        self._set_tb_status(u'Updating titleblock families\u2026', ok=False)
        self.SetLoading(True, u'Updating titleblock families\u2026')

        try:
            tb_logic = _load_tb_logic()
            results  = tb_logic.run(self._doc, self._result, self._tb_progress, vector=self._vector)

            ok_count   = sum(1 for _, s, _ in results if s == 'ok')
            skip_count = sum(1 for _, s, _ in results if s == 'skip')
            err_count  = sum(1 for _, s, _ in results if s == 'error')

            summary = u'{} updated'.format(ok_count)
            if skip_count:
                summary += u', {} without a QR image (skipped)'.format(skip_count)
            if err_count:
                summary += u', {} error(s), details in nosa_errors.log'.format(err_count)
            self._set_tb_status(summary,
                                ok=(err_count == 0 and ok_count > 0),
                                error=(err_count > 0 or ok_count == 0))

            icons = {'ok': u'\u2713', 'skip': u'\u25cb', 'error': u'\u2717'}
            lines = [u'{}  {} \u2192 {}'.format(icons[status], name, msg)
                     for name, status, msg in results]
            self._set_status(u'\n'.join(lines),
                             ok=(err_count == 0 and ok_count > 0),
                             error=(err_count > 0 or ok_count == 0))

        except Exception as e:
            self._log_failure(u'PlaceTitleblocks', e)
            self._set_tb_status(u'The titleblocks could not be updated: {} '
                                u'(details in nosa_errors.log).'.format(e), error=True)
        finally:
            self._busy = False
            self.ProcessBar.IsIndeterminate = True
            self.SetLoading(False)
            self.BtnPlaceTB.IsEnabled = True

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------

    def _tb_progress(self, done, total, name):
        try:
            self.TxtLoadingMsg.Text = u'Updating titleblock {} of {}: {}'.format(done + 1, total, name)
            self.ProcessBar.IsIndeterminate = False
            self.ProcessBar.Minimum = 0
            self.ProcessBar.Maximum = max(1, total)
            self.ProcessBar.Value = done
            import System.Windows.Threading as _swt
            self.Dispatcher.Invoke(System.Action(lambda: None), _swt.DispatcherPriority.Background)
        except Exception:
            log_swallowed(_LOG, u'_tb_progress')

    def _set_tb_status(self, msg, ok=False, error=False):
        self.TxtTBStatus.Text = msg
        if error:
            self.TxtTBStatus.Foreground = Media.Brushes.Crimson
        elif ok:
            self.TxtTBStatus.Foreground = Media.SolidColorBrush(
                Media.Color.FromRgb(0x22, 0x88, 0x22)
            )
        else:
            self.TxtTBStatus.Foreground = Media.Brushes.DarkOrange

    def _set_status(self, msg, ok=False, error=False):
        self.TxtStatus.Text = msg
        if error:
            self.TxtStatus.Foreground = Media.Brushes.Crimson
        elif ok:
            self.TxtStatus.Foreground = Media.SolidColorBrush(
                Media.Color.FromRgb(0x22, 0x88, 0x22)
            )
        else:
            self.TxtStatus.Foreground = Media.Brushes.Gray

