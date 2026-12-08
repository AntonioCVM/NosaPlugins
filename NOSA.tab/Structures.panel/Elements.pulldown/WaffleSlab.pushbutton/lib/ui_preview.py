# -*- coding: utf-8 -*-
"""WaffleSlab 2D preview: real outline, openings, voids and solid zones before creation."""
import os, sys, math
import System.Windows
import System.Windows.Media as SWM
import System.Windows.Shapes as SWS
import System.Windows.Controls as SWC
from System.Windows import Thickness, Window
from System.Windows.Media import SolidColorBrush, Color

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__),
                                     '..', '..', '..', '..', '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

from nosa_utils.base_window import NOSAWindow

_ACCENT     = SolidColorBrush(Color.FromRgb(255, 95, 0))
_RIB_FILL   = SolidColorBrush(Color.FromArgb(90, 100, 149, 237))
_VOID_FILL  = SolidColorBrush(Color.FromRgb(232, 232, 232))
_ZONE_FILL  = SolidColorBrush(Color.FromArgb(60, 255, 152, 0))
_ZONE_LINE  = SolidColorBrush(Color.FromRgb(255, 152, 0))
_ZONE_NOTE  = u'Solid zones shown with the automatic radius; you can change it in the next step.'


class WafflePreviewWindow(NOSAWindow):
    """Shows the slab that will be created; params in mm, preview geometry in metres."""

    def __init__(self, params, preview):
        xaml = os.path.join(os.path.dirname(__file__), 'ui_preview.xaml')
        NOSAWindow.__init__(self, xaml, 'waffle_preview')
        self.params     = params
        self.preview    = preview or {}
        self.confirmed  = False
        if self.preview.get('error'):
            self.BtnConfirm.IsEnabled = False
        self.PreviewCanvas.Loaded += self._canvas_changed
        self.PreviewCanvas.SizeChanged += self._canvas_changed
        self._update_quant()

    def _canvas_changed(self, sender, args):
        self._draw_preview()

    def _polygon(self, pts, sx, sy, fill, stroke, thickness):
        shape = SWS.Polygon()
        points = SWM.PointCollection()
        for x, y in pts:
            points.Add(System.Windows.Point(sx(x), sy(y)))
        shape.Points = points
        shape.Fill = fill
        shape.Stroke = stroke
        shape.StrokeThickness = thickness
        return shape

    def _draw_preview(self):
        """Draw the slab on the canvas at its current size."""
        canvas = self.PreviewCanvas
        canvas.Children.Clear()

        cw = canvas.ActualWidth
        ch = canvas.ActualHeight
        if cw <= 0 or ch <= 0:
            return

        error = self.preview.get('error')
        if error:
            msg = SWC.TextBlock()
            msg.Text = error
            msg.FontSize = 12
            msg.Foreground = _ACCENT
            msg.TextWrapping = System.Windows.TextWrapping.Wrap
            msg.Width = max(1.0, cw - 40)
            SWC.Canvas.SetLeft(msg, 20)
            SWC.Canvas.SetTop(msg, 20)
            canvas.Children.Add(msg)
            return

        bbox = self.preview.get('bbox')
        outer = self.preview.get('outer') or []
        if not bbox or len(outer) < 3:
            return

        bx0, by0, bx1, by1 = bbox
        W = (bx1 - bx0) or 1.0
        H = (by1 - by0) or 1.0

        scale  = min(cw * 0.9 / W, ch * 0.9 / H)
        off_x  = (cw - W * scale) / 2.0
        off_y  = (ch - H * scale) / 2.0

        def sx(x_m): return (x_m - bx0) * scale + off_x
        def sy(y_m): return ch - ((y_m - by0) * scale + off_y)

        canvas.Children.Add(self._polygon(outer, sx, sy, _RIB_FILL, _ACCENT, 2))
        for hole in self.preview.get('holes') or []:
            if len(hole) >= 3:
                canvas.Children.Add(
                    self._polygon(hole, sx, sy, SWM.Brushes.White, _ACCENT, 1.5))

        void_size = self.preview.get('void_size') or 0.0
        void_px = max(1.0, void_size * scale)
        for xv, yv in self.preview.get('voids') or []:
            void = SWS.Rectangle()
            void.Width  = void_px
            void.Height = void_px
            void.Fill   = _VOID_FILL
            void.Stroke = SWM.Brushes.LightGray
            void.StrokeThickness = 0.5
            SWC.Canvas.SetLeft(void, sx(xv - void_size / 2.0))
            SWC.Canvas.SetTop(void, sy(yv + void_size / 2.0))
            canvas.Children.Add(void)

        for cx, cy, r in self.preview.get('zones') or []:
            dot = SWS.Ellipse()
            dot.Width  = max(4.0, r * scale * 2)
            dot.Height = max(4.0, r * scale * 2)
            dot.Fill   = _ZONE_FILL
            dot.Stroke = _ZONE_LINE
            dot.StrokeThickness = 1
            SWC.Canvas.SetLeft(dot, sx(cx) - dot.Width / 2.0)
            SWC.Canvas.SetTop(dot, sy(cy) - dot.Height / 2.0)
            canvas.Children.Add(dot)

        leg_items = [
            (_RIB_FILL,  u'Ribs (between voids)'),
            (_VOID_FILL, u'Voids'),
            (_ZONE_FILL, u'Solid zone around columns (automatic radius)'),
        ]
        for i, (brush, text) in enumerate(leg_items):
            box = SWS.Rectangle()
            box.Width  = 12; box.Height = 12
            box.Fill   = brush
            box.Stroke = SWM.Brushes.Gray
            box.StrokeThickness = 0.5
            SWC.Canvas.SetLeft(box, 10)
            SWC.Canvas.SetTop(box, 10 + i * 20)
            canvas.Children.Add(box)
            lbl = SWC.TextBlock()
            lbl.Text     = text
            lbl.FontSize = 10
            lbl.Opacity  = 0.7
            SWC.Canvas.SetLeft(lbl, 26)
            SWC.Canvas.SetTop(lbl, 10 + i * 20 - 1)
            canvas.Children.Add(lbl)

    def _update_quant(self):
        """Show net area, void count, concrete volume and void-soffit formwork."""
        error = self.preview.get('error')
        if error:
            self.TxtQuant.Text = error
            return
        try:
            area      = self.preview.get('area') or 0.0
            n_voids   = len(self.preview.get('voids') or [])
            void_size = self.preview.get('void_size') or 0.0
            depth     = self.params.get('canto', 300) / 1000.0
            topping   = self.params.get('losa', 50) / 1000.0

            void_area   = n_voids * void_size * void_size
            concrete_m3 = area * topping + (area - void_area) * (depth - topping)

            self.TxtQuant.Text = (
                u'Area: {:.1f} m²  |  Voids: {}  |  Concrete: {:.2f} m³  |  '
                u'Formwork (void soffits): {:.1f} m²'.format(
                    area, n_voids, concrete_m3, void_area) + u'\n' + _ZONE_NOTE)
        except Exception as e:
            self.TxtQuant.Text = u'Quantification error: {}'.format(e)

    def Confirm_Click(self, sender, args):
        self.confirmed = True
        self.DialogResult = True

    def Cancel_Click(self, sender, args):
        self.confirmed = False
        self.DialogResult = False
