# -*- coding: utf-8 -*-
import os
import sys

import System.Windows
import System.Windows.Media as SWM
import System.Windows.Shapes as SWS
import System.Windows.Controls as SWC
from System.Windows.Media import SolidColorBrush, Color
from pyrevit import forms

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

from nosa_utils.base_window import NOSAWindow

from nosa_utils.bootstrap import load_module
_logic = load_module('waffleslab_logic', os.path.join(os.path.dirname(__file__), 'logic.py'))
_preview = load_module('waffleslab_ui_preview', os.path.join(os.path.dirname(__file__), 'ui_preview.py'))


class WaffleSlabWindow(NOSAWindow):

    def __init__(self, doc, uidoc, output):
        xaml = os.path.join(os.path.dirname(__file__), 'ui.xaml')
        NOSAWindow.__init__(self, xaml, 'waffleslab')
        self.doc = doc
        self.uidoc = uidoc
        self.output = output

        cfg = _logic.load_config(output)
        self.TxtGridSpacing.Text = str(cfg.get('default_intereje', 800))
        self.TxtRibWidth.Text    = str(cfg.get('default_ancho_nervio', 120))
        self.TxtTotalDepth.Text    = str(cfg.get('default_canto', 300))
        self.TxtToppingThickness.Text     = str(cfg.get('default_losa', 50))
        self.TxtRadiusFactor.Text = _logic.format_radius_factor(
            cfg.get('radio_macizado_factor', _logic.DEFAULT_CONFIG['radio_macizado_factor']))

        saved = self.LoadConfig()
        self.ApplyTheme(saved.get('dark_mode', False))
        self.ChkDarkMode.IsChecked = saved.get('dark_mode', False)

        self.LogLine(u'Waffle Slab ready — enter parameters and click Create.')

        self.TxtGridSpacing.TextChanged += lambda s, a: self._refresh_inline_preview()
        self.TxtRibWidth.TextChanged    += lambda s, a: self._refresh_inline_preview()
        self.InlinePreviewCanvas.SizeChanged += lambda s, a: self._refresh_inline_preview()

    def _refresh_inline_preview(self):
        canvas = self.InlinePreviewCanvas
        canvas.Children.Clear()
        grid_spacing, width, hint = _logic.inline_preview_dims(self.TxtGridSpacing.Text, self.TxtRibWidth.Text)
        if hint:
            self.TxtPreviewDims.Text = hint
            return

        W = 5.0
        H = 5.0
        cw = max(200.0, canvas.ActualWidth or 380.0)
        ch = max(100.0, canvas.ActualHeight or 200.0)
        scale = min(cw * 0.88 / W, ch * 0.88 / H)
        ox = (cw - W * scale) / 2.0
        oy = (ch - H * scale) / 2.0

        def add_rect(x0, y0, x1, y1, fill, stroke=None, thickness=0.0):
            # plan metres, clipped to the example slab, y up
            x0, x1 = max(0.0, x0), min(W, x1)
            y0, y1 = max(0.0, y0), min(H, y1)
            if x1 <= x0 or y1 <= y0:
                return
            rect = SWS.Rectangle()
            rect.Width = max(1.0, (x1 - x0) * scale)
            rect.Height = max(1.0, (y1 - y0) * scale)
            rect.Fill = fill
            if stroke is not None:
                rect.Stroke = stroke
                rect.StrokeThickness = thickness
            SWC.Canvas.SetLeft(rect, x0 * scale + ox)
            SWC.Canvas.SetTop(rect, ch - (y1 * scale + oy))
            canvas.Children.Add(rect)

        rib_fill = SolidColorBrush(Color.FromArgb(90, 100, 149, 237))
        void_fill = SolidColorBrush(Color.FromArgb(55, 200, 200, 200))
        half = width / 2.0
        x = 0.0
        while x <= W + grid_spacing * 0.5:
            add_rect(x - half, 0.0, x + half, H, rib_fill)
            add_rect(0.0, x - half, W, x + half, rib_fill)
            x += grid_spacing

        void_former = grid_spacing - width
        xv = grid_spacing / 2.0
        while xv < W:
            yv = grid_spacing / 2.0
            while yv < H:
                add_rect(xv - void_former / 2.0, yv - void_former / 2.0,
                         xv + void_former / 2.0, yv + void_former / 2.0,
                         void_fill, SWM.Brushes.LightGray, 0.5)
                yv += grid_spacing
            xv += grid_spacing

        add_rect(0.0, 0.0, W, H, SolidColorBrush(Color.FromArgb(12, 255, 95, 0)),
                 SolidColorBrush(Color.FromRgb(255, 95, 0)), 1.5)

        n_bays = int(W / grid_spacing)
        void_pct = (void_former / grid_spacing) ** 2 * 100
        self.TxtPreviewDims.Text = (
            u'Example 5×5 m slab — spacing {:.0f} mm · rib {:.0f} mm · '
            u'{:.0f}% voids ({}×{} bays)'.format(
                grid_spacing * 1000, width * 1000, void_pct, n_bays, n_bays))

    def _read_params(self):
        try:
            params = {
                'intereje': int(self.TxtGridSpacing.Text.strip()),
                'ancho_nervio': int(self.TxtRibWidth.Text.strip()),
                'canto': int(self.TxtTotalDepth.Text.strip()),
                'losa': int(self.TxtToppingThickness.Text.strip()),
            }
        except ValueError:
            forms.alert(u'Enter whole numbers for all dimensions (mm).')
            return None
        factor, error = _logic.parse_radius_factor(self.TxtRadiusFactor.Text)
        if error:
            forms.alert(error)
            return None
        params['radio_macizado_factor'] = factor
        return params

    def Create_Click(self, sender, args):
        params = self._read_params()
        if not params:
            return

        _logic.save_config({
            'default_intereje': params['intereje'],
            'default_ancho_nervio': params['ancho_nervio'],
            'default_canto': params['canto'],
            'default_losa': params['losa'],
            'radio_macizado_factor': params.get('radio_macizado_factor', 1.5),
        }, self.output)

        valid, message, warnings = _logic.validate_parameters(
            params['intereje'], params['ancho_nervio'], params['canto'], params['losa'])
        if not valid:
            forms.alert(u'Invalid parameters:\n\n{}'.format(message))
            return

        self.LogLine(u'Validation: {}'.format(message))
        for w in warnings:
            self.LogLine(u'Warning: {}'.format(w))

        self.Hide()
        try:
            if self.RbRect.IsChecked:
                boundary = _logic.create_rectangular_boundary(self.uidoc)
            else:
                boundary = _logic.select_boundary_curves(self.doc, self.uidoc)
        finally:
            self.Show()

        if not boundary:
            return

        self.LogLine(u'Area defined with {} curves'.format(len(boundary)))

        self.Hide()
        try:
            chosen = _logic.choose_zone_config(self.doc, params, boundary)
        finally:
            self.Show()
        if not chosen:
            self.LogLine(u'Cancelled at the solid-zone choice.')
            return

        try:
            if not _logic.show_preview(self.doc, params, boundary, _preview.WafflePreviewWindow):
                self.LogLine(u'Creation cancelled at preview.')
                return
        except Exception as ex:
            self.LogLine(u'Preview unavailable: {}'.format(ex))

        self.SetLoading(True, u'Creating waffle slab…')
        try:
            creator = _logic.WaffleSlabBuilder(self.doc, params, self.output)
            success = creator.generate_waffle_slab(boundary)
        finally:
            self.SetLoading(False)

        if success:
            self.LogLine(u'Main floor: {}'.format('Yes' if creator.main_slab else 'No'))
            self.LogLine(u'Compression slab: {}'.format('Yes' if creator.topping_slab else 'No'))
            self.LogLine(u'Voids created: {}'.format(creator.openings_created))
            if creator.openings_failed:
                self.LogLine(u'Voids failed: {}'.format(creator.openings_failed))
            self.LogLine(u'Solid zones (columns): {}'.format(len(creator.columns)))
            forms.alert(
                u'Waffle slab created.\n\n'
                u'Main floor: {}\n'
                u'Compression slab: {}\n'
                u'Voids: {}\n'
                u'Failed voids: {}'.format(
                    'Yes' if creator.main_slab else 'No',
                    'Yes' if creator.topping_slab else 'No',
                    creator.openings_created,
                    creator.openings_failed,
                ),
                title=u'Success',
            )
        else:
            forms.alert(u'Failed to create waffle slab. See log for details.')


def run(doc, uidoc, output):
    win = WaffleSlabWindow(doc, uidoc, output)
    win.ShowDialog()
