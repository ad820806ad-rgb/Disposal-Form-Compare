"""柔和極簡（霧藍）主題：用 PIL 畫好圓角、陰影、漸層的圖，再用 ttk 的 image element（九宮格）套到按鈕、卡片、標籤上。

圖的邊角是透明的；ttk 會用樣式的 background 當底色，所以同一個按鈕放在白色卡片上要用「S.」開頭的樣式
（S.Accent.TButton 等），放在灰藍底上用原本的樣式。比對介面.py 的 _fit_styles 會自動換。
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter, ImageTk

SS = 4  # 超取樣倍率：圓角邊緣平滑

# 霧藍配色（所有文字色都對底色檢查過 WCAG AA 對比 4.5 以上）
P = dict(
    bg="#EDF1F6", surface="#FFFFFF", subtle="#F4F6FA", border="#DCE2EA",
    text="#1D2633", text2="#5A6676", primary="#3B5FC4", primary_text="#FFFFFF", link="#2D52B3",
    sel="#E1E9FA", sel_text="#1D2633",
    ok="#1C7448", ok_bg="#E0F2E8", bad="#B42318", bad_bg="#FDE6E3", chk="#8A5100", chk_bg="#FDEFD2",
    ok_box="#3FA36B", bad_box="#E0473A", chk_box="#E39B1B", shadow="#9AA8BC",
)


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexs(c):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in c[:3])


def mix(a, b, t):
    a, b = rgb(a), rgb(b)
    return hexs([a[i] * (1 - t) + b[i] * t for i in range(3)])


def lighten(c, t):
    return mix(c, "#FFFFFF", t)


def darken(c, t):
    return mix(c, "#000000", t)


def box(w, h, r, fill, margin=(0, 0, 0, 0), border=None, shadow=None, grad=None, hilite=False, edge=None,
        inset=None):
    """透明底上的圓角盒子（RGBA）。shadow=(顏色, 不透明度, 模糊, dy)；grad=(上, 下)；edge=底部暗邊顏色。"""
    ml, mt, mr, mb = margin
    W, H = ml + w + mr, mt + h + mb
    big = lambda v: int(round(v * SS))
    out = Image.new("RGBA", (big(W), big(H)), (0, 0, 0, 0))
    rect = (big(ml), big(mt), big(ml + w) - 1, big(mt + h) - 1)

    def rr(rc, rad):
        m = Image.new("L", out.size, 0)
        ImageDraw.Draw(m).rounded_rectangle(rc, radius=rad, fill=255)
        return m

    def paint(color, mask, alpha=1.0):
        layer = Image.new("RGBA", out.size, rgb(color) + (0,))
        layer.putalpha(mask.point(lambda v: int(v * alpha)))
        out.alpha_composite(layer)

    if shadow:
        col, a, blur, dy = shadow
        m = rr((rect[0], rect[1] + big(dy), rect[2], rect[3] + big(dy)), big(r))
        paint(col, m.filter(ImageFilter.GaussianBlur(big(blur))), a)
    body = rr(rect, big(r))
    if border:
        paint(border, body)
        body = rr((rect[0] + SS, rect[1] + SS, rect[2] - SS, rect[3] - SS), big(r) - SS)
    if grad:
        g = Image.new("RGBA", out.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        top, bot = rgb(grad[0]), rgb(grad[1])
        for y in range(rect[1], rect[3] + 1):
            t = (y - rect[1]) / max(1, rect[3] - rect[1])
            gd.line([(0, y), (out.size[0], y)], fill=tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)) + (255,))
        g.putalpha(body)
        out.alpha_composite(g)
    else:
        paint(fill, body)
    if edge:  # 立體按鈕：底部較暗的邊
        cut = rr((rect[0], rect[1], rect[2], rect[3] - big(2)), big(r))
        paint(edge, Image.composite(Image.new("L", out.size, 0), rr(rect, big(r)), cut))
    if hilite:  # 立體按鈕：頂部一條高光
        cut = rr((rect[0], rect[1] + big(1.2), rect[2], rect[3]), big(r))
        paint("#FFFFFF", Image.composite(Image.new("L", out.size, 0), rr(rect, big(r)), cut), 0.55)
    if inset:  # 按下：內凹陰影
        ring = rr(rect, big(r))
        hole = rr((rect[0] + big(2), rect[1] + big(3), rect[2] + big(2), rect[3] + big(3)), big(r))
        ring = Image.composite(Image.new("L", out.size, 0), ring, hole).filter(ImageFilter.GaussianBlur(big(1.5)))
        paint(inset, Image.composite(ring, Image.new("L", out.size, 0), rr(rect, big(r))), 0.6)
    return out.resize((W, H), Image.LANCZOS)


STATES = ("disabled", "pressed", "active", "focus", "alternate", "selected", "readonly", "hover")


def same_bg(color):
    """所有狀態都用同一個底色（給 style.map 用）。"""
    return [(st, color) for st in STATES] + [("", color)]


class Soft:
    """建立所有圖片樣式。sc：螢幕縮放（Windows 150% → 1.5）。"""

    def __init__(self, root, style, sc=1.0, font=("Microsoft JhengHei UI", 10)):
        self.root, self.st, self.sc, self.font = root, style, sc, font
        self.imgs = []

    def px(self, v):
        return max(1, int(round(v * self.sc)))

    def keep(self, im):
        ph = ImageTk.PhotoImage(im, master=self.root)  # 指定屬於哪個視窗（不然會建到 Tk 的預設視窗，開第二個視窗時找不到圖）
        self.imgs.append(ph)
        return ph

    def _element(self, name, images, border, padding):
        """images：[(狀態, 圖)]，第一個是預設。"""
        first, *rest = images
        spec = []
        for state, im in rest:
            spec.append((state, self.keep(im)))
        self.st.element_create(name, "image", self.keep(first[1]), *spec, border=border, padding=padding, sticky="nsew")

    def button(self, name, kind, pad=(14, 6), font=None):
        """kind：primary（立體）、secondary（平面有框）、ghost（文字按鈕，滑過才有底）。"""
        p, px = P, self.px
        r = px(10)
        h = px(24)  # 九宮格的最小高度；實際高度由文字和內距決定
        w = 2 * r + px(60)  # 中間留寬一點（貼磚次數少，畫得快）
        if kind == "primary":
            c = p["primary"]
            m = (px(6), px(3), px(6), px(9))  # 四周留空間給陰影（陰影超出圖片會被切成方塊）
            def raised(col, a):
                return box(w, h, r, col, m, grad=(lighten(col, .22), darken(col, .06)), hilite=True,
                           edge=darken(col, .3), shadow=(darken(col, .25), a, px(2.5), px(2)))
            imgs = [("", raised(c, .45)), ("disabled", box(w, h, r, mix(c, p["surface"], .55), m)),
                    ("pressed", box(w, h, r, darken(c, .1), (m[0], m[1] + px(2), m[2], m[3] - px(2)), inset=darken(c, .5))),
                    ("active", raised(lighten(c, .08), .55))]
            fg, dis_fg = p["primary_text"], lighten(c, .85)
        elif kind == "secondary":
            m = (px(1), px(1), px(1), px(1))
            f = p["subtle"]
            imgs = [("", box(w, h, r, f, m, border=p["border"])),
                    ("disabled", box(w, h, r, f, m, border=mix(p["border"], p["surface"], .4))),
                    ("pressed", box(w, h, r, mix(f, p["border"], .7), m, border=mix(p["border"], p["text2"], .3))),
                    ("active", box(w, h, r, mix(f, p["border"], .35), m, border=mix(p["border"], p["text2"], .25)))]
            fg, dis_fg = p["text"], mix(p["text2"], p["surface"], .45)
        else:  # ghost
            m = (0, 0, 0, 0)
            imgs = [("", Image.new("RGBA", (w, h), (0, 0, 0, 0))),
                    ("pressed", box(w, h, r, mix(p["subtle"], p["border"], .6), m)),
                    ("active", box(w, h, r, p["subtle"], m))]
            fg, dis_fg = p["link"], mix(p["text2"], p["surface"], .45)
        el = name.replace(".TButton", "") + ".softbg"
        border = (m[0] + r, m[1] + h // 2, m[2] + r, m[3] + h // 2 - 1)
        self._element(el, imgs, border, (m[0] + px(pad[0]), m[1] + px(pad[1]), m[2] + px(pad[0]), m[3] + px(pad[1])))
        self.st.layout(name, [(el, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
        self.st.configure(name, foreground=fg, padding=0, anchor="center", font=font or self.font,
                          background=p["bg"], borderwidth=0)
        # 停用、滑過、按下時底色不能變（clam 主題預設會換底色，圓角外就露出方塊）
        self.st.map(name, foreground=[("disabled", dis_fg)], background=same_bg(p["bg"]))

    def card(self, name, fill=None, bgcol=None, radius=14, shadow=True):
        """圓角卡片（ttk.Frame 樣式）。內容要留 padding（約半徑）免得蓋到圓角。"""
        p, px = P, self.px
        r = px(radius)
        m = (px(4), px(3), px(4), px(6)) if shadow else (0, 0, 0, 0)
        # 中間留大一點：ttk 會用中間那塊「貼磚」填滿整張卡片，太小要貼幾千次，畫面會很慢
        im = box(2 * r + 240, 2 * r + 240, r, fill or p["surface"], m, border=mix(p["border"], p["surface"], .3),
                 shadow=(p["shadow"], .25, px(4), px(2)) if shadow else None)
        el = name.replace(".TFrame", "") + ".softbg"
        self._element(el, [("", im)], (m[0] + r, m[1] + r, m[2] + r, m[3] + r), (m[0], m[1], m[2], m[3]))
        self.st.layout(name, [(el, {"sticky": "nsew"})])
        self.st.configure(name, background=bgcol or p["bg"])
        return m

    def chip(self, name, fill, fg, border=None, bgcol=None):
        """狀態膠囊（ttk.Label 樣式），例如「✓ 一致 16」。"""
        px = self.px
        h = px(26)
        r = h // 2
        im = box(2 * r + 40, h, r, fill, border=border)
        el = name.replace(".TLabel", "") + ".softbg"
        self._element(el, [("", im)], (r, h // 2, r, h // 2 - 1), (px(11), px(2), px(11), px(2)))
        self.st.layout(name, [(el, {"sticky": "nsew", "children": [("Label.label", {"sticky": "nsew"})]})])
        self.st.configure(name, foreground=fg, background=bgcol or P["bg"], anchor="center",
                          font=(self.font[0], self.font[1], "bold"))
