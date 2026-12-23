# -*- coding: utf-8 -*-
"""مزوّدا صور لـ QML: أيقونات خطّية (SVG مرسومة محلياً بأي لون) وصفحات الكتاب الأصلي."""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

# أيقونات بنمط خطي موحّد (24×24، سماكة 1.7) — مرسومة يدوياً، لا تُحمّل من الإنترنت
ICONS = {
    "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1V9.5"/>',
    "scan": '<path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2"/>'
            '<path d="M7 8h10M7 12h10M7 16h6"/>',
    "add": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>'
           '<path d="M12 11v7M8.5 14.5h7"/>',
    "archive": '<rect x="2.5" y="3" width="19" height="5" rx="1.5"/><path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"/>'
               '<path d="M10 12h4"/>',
    "backup": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/>'
              '<path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "settings": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/>'
                '<circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
           'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5M12 3v12"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "trash": '<path d="M3 6h18M8 6V4h8v2M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14"/><path d="M10 11v6M14 11v6"/>',
    "edit": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "alert": '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>'
             '<path d="M12 9v4M12 17h.01"/>',
    "info": '<circle cx="12" cy="12" r="9.5"/><path d="M12 16v-5M12 8h.01"/>',
    "minus": '<path d="M6 12h12"/>',
    "calendar": '<rect x="3" y="4.5" width="18" height="17" rx="2"/><path d="M16 2.5v4M8 2.5v4M3 10h18"/>',
    "inbox": '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1z"/>',
    "send": '<path d="m22 2-11 11"/><path d="M22 2 15 22l-4-9-9-4z"/>',
    "layers": '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>',
    "clock": '<circle cx="12" cy="12" r="9.5"/><path d="M12 7v5l3 2"/>',
    "chevron_left": '<path d="m15 18-6-6 6-6"/>',
    "chevron_right": '<path d="m9 18 6-6-6-6"/>',
    "chevron_down": '<path d="m6 9 6 6 6-6"/>',
    "rotate_cw": '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
    "rotate_ccw": '<path d="M4 11a8 8 0 1 1 2.3 5.7"/><path d="M4 4v7h7"/>',
    "refresh": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "sparkle": '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
    "skip": '<path d="m5 4 10 8-10 8z"/><path d="M19 5v14"/>',
    "eye": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "compare": '<path d="M8 3v18M16 3v18"/><path d="m4 7 4-4 4 4M12 17l4 4 4-4"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5M12 15V3"/>',
    "restore": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/>',
    "cpu": '<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/>'
           '<path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
    "building": '<path d="M3 21h18M5 21V7l7-4 7 4v14"/><path d="M9 10h1M14 10h1M9 14h1M14 14h1M10 21v-3h4v3"/>',
    "text": '<path d="M4 7V5h16v2M9 19h6M12 5v14"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "filter": '<path d="M3 4h18l-7 8.5V19l-4 2v-8.5z"/>',
    "printer": '<path d="M6 9V3h12v6"/><rect x="3" y="9" width="18" height="8" rx="2"/>'
               '<path d="M6 14h12v7H6z"/><path d="M17 12h.01"/>',
    "share": '<circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/>'
             '<path d="m8.2 10.8 7.6-4.5M8.2 13.2l7.6 4.5"/>',
    "copy": '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9"/><path d="M19 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h5"/>',
    "add_zoom": '<path d="M12 6v12M6 12h12"/>',
    "logo": '<path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H15l5 5v11.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19.5z"/>'
            '<path d="M15 3v5h5"/><path d="m8.5 14 2.5 2.5 4.5-5"/>',
}


def render_icon(name, color="#000000", size=24, stroke=1.7):
    body = ICONS.get(name, ICONS["info"])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
           f'stroke-linejoin="round">{body}</svg>')
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size, size))
    p.end()
    return img


class IconProvider(QQuickImageProvider):
    """image://icon/<name>/<RRGGBB> — sourceSize يحدد الدقة."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, ident, size, requested):
        parts = ident.split("/")
        name = parts[0]
        color = "#" + parts[1] if len(parts) > 1 and parts[1] else "#1B2437"
        px = max(requested.width(), requested.height(), 24) if requested.isValid() else 48
        return render_icon(name, color, px)


class PageProvider(QQuickImageProvider):
    """image://page/<token>/<رقم الصفحة> — صفحة الملف الأصلي (PDF أو صورة) دون أي اتصال."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.paths = {}            # token → path
        self.rotations = {}        # token → {رقم الصفحة: زاوية باتجاه عقارب الساعة}
        self._cache = {}

    def register(self, token, path, rotations=None):
        self.paths[token] = path
        self.rotations[token] = dict(rotations or {})
        self._cache = {k: v for k, v in self._cache.items() if k[0] == token}

    def requestImage(self, ident, size, requested):
        token, _, page = ident.partition("/")
        page_no = int(page.split("?")[0] or 1)
        key = (token, page_no)
        if key in self._cache:
            return self._cache[key]
        path = self.paths.get(token)
        img = QImage(10, 10, QImage.Format.Format_RGB888)
        img.fill(QColor("white"))
        if path:
            try:
                img = page_image(path, page_no,
                                 rotation=self.rotations.get(token, {}).get(page_no, 0))
            except Exception:
                pass
        self._cache[key] = img
        return img


def page_image(path, page_no, dpi=130, rotation=0):
    img = _page_image(path, page_no, dpi)
    rotation = int(rotation or 0) % 360
    if rotation:
        from PySide6.QtGui import QTransform
        img = img.transformed(QTransform().rotate(rotation))
    return img


def _page_image(path, page_no, dpi=130):
    if path.lower().endswith(".pdf"):
        import pymupdf
        with pymupdf.open(path) as d:
            pix = d[page_no - 1].get_pixmap(dpi=dpi)
            fmt = QImage.Format.Format_RGB888 if pix.n == 3 else QImage.Format.Format_RGBA8888
            return QImage(pix.samples, pix.width, pix.height, pix.stride, fmt).copy()
    from PIL import Image
    with Image.open(path) as im:
        im.seek(page_no - 1)
        im = im.convert("RGB")
        im.thumbnail((1400, 1900))
        data = im.tobytes("raw", "RGB")
        return QImage(data, im.width, im.height, im.width * 3, QImage.Format.Format_RGB888).copy()


