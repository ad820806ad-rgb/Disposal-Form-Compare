"""預覽圖拖移選項（開畫面）：按在欄位、靠邊、角落時，四個選項都完整看得到、彼此不重疊、不蓋住按下的欄位。只用假資料。"""
from 共用 import UI, check, eq, finish, real, section

u = UI("24_拖移選項")
app = u.app


def rects(tag):
    c = app.canvas
    return [c.coords(i) for i in c.find_withtag(tag)]


def overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def problems(x, y, field):
    """畫出按在 (x, y) 往上拖的選項，回傳哪裡不對。"""
    c = app.canvas
    app._drag = dict(x=x, y=y, field=field, dir="up", ex=x, ey=y - 50)
    app._draw_gesture()
    boxes, card = rects("gesture_box"), rects("gesture_card")[0]
    vx, vy = c.canvasx(0), c.canvasy(0)
    view = (vx, vy, vx + c.winfo_width(), vy + c.winfo_height())
    bad = []
    if card[0] < view[0] or card[1] < view[1] or card[2] > view[2] or card[3] > view[3]:
        bad.append("外框超出預覽")
    if len(boxes) != 4:
        bad.append(f"{len(boxes)} 個選項")
    if any(b[0] < view[0] or b[1] < view[1] or b[2] > view[2] or b[3] > view[3] for b in boxes):
        bad.append("超出預覽")
    if any(overlap(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:]):
        bad.append("彼此重疊")
    for t, b in zip(c.find_withtag("gesture_text"), boxes):
        tb = c.bbox(t)
        if tb[0] < b[0] or tb[2] > b[2]:
            bad.append("字超出框")
    ox, oy = c.canvasx(x), c.canvasy(y)
    if card[0] < ox < card[2] and card[1] < oy < card[3]:
        bad.append("蓋住按下的位置")
    ax = app._gesture_avoid(app._drag, ox, oy)
    if field and any(overlap(b, ax) for b in boxes):
        bad.append("蓋住欄位")
    c.delete("gesture")
    app._drag = None
    return bad


def sweep(label, fields_clear=True):
    c = app.canvas
    app.update()
    w, h = c.winfo_width(), c.winfo_height()
    bad = {}
    for x in range(2, w, max(1, w // 12)):
        for y in range(2, h, max(1, h // 12)):
            p = problems(x, y, None)
            if p:
                bad[(x, y)] = p
    eq(bad, {}, f"{label}（預覽 {w}×{h}）：按在任何位置（含四邊、四角），選項都完整、不重疊")
    k = app._zoom * (app.results[app.shown][0][0].scale or 1.0)
    bad, n = {}, 0
    for f, bs in app.results[app.shown][0][0].boxes.items():
        for bx, by, bw, bh in bs:
            x, y = (bx + bw / 2) * k - c.canvasx(0), (by + bh / 2) * k - c.canvasy(0)
            if 0 < x < w and 0 < y < h:
                n += 1
                p = [m for m in problems(x, y, f) if fields_clear or m != "蓋住欄位"]
                if p:
                    bad[f] = (p, round(x), round(y), round(bw * k), round(bh * k))
    check(n and not bad, f"{label}：按在每個欄位上（{n} 個位置），選項不蓋住欄位", bad)


def s1(u):
    section("各種視窗大小")
    u.select(0)
    for size in ((1440, 880), (1024, 700)):
        u.window(*size)
        u.pump(500)
        sweep(f"視窗 {size[0]}×{size[1]}")
    section("放大預覽")
    for _ in range(4):
        app._on_zoom_wheel(type("E", (), dict(delta=1, x=200, y=80)))
    u.pump(400)
    check(app._uzoom > 2, "放大到 2 倍以上")
    sweep("放大", fields_clear=False)
    app.reset_zoom()
    u.window(1440, 880)
    u.pump(500)

    section("真的按住拖移（預覽左下角）")
    c = app.canvas
    real.drag(app, c, 12, c.winfo_height() - 12, 30, -60)
    u.pump(150)
    eq(len(rects("gesture_box")), 4, "看得到四個選項")
    u.shot("左下角.png")
    real.drag_release(app)
    u.pump(200)
    eq(rects("gesture_box"), [], "放開後消失")
    u.close()


u.run(lambda u: u.start(True, s1))
finish()
