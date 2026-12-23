"""審核模式逐欄處理（開畫面）：一頁有好幾個問題時，處理完這一頁的全部才跳下一筆。
在欄位框上拖「已修改」只算那一格；Enter 先標不一致的欄位，需確認的（例如編號重複）留在這頁等使用者按；
Space 其餘無異常；取消整頁已修改時，一格一格標的也一起取消；紀錄存檔、重開沿用。只用假資料。

假清冊把 123 的廠牌改成 BBX：第1頁只有廠牌不一致；第2頁廠牌、型式、單價不一致，另外編號和第1頁重複（需確認）。"""
import json
from types import SimpleNamespace

from 共用 import UI, check, core, eq, finish, has, section

u = UI("25_審核逐欄", register_override={"123": {"廠牌": "BBX"}})
app = u.app


def page(n):
    return next(i for i, (row, _) in app.results.items() if row[0].page == n)


def fstat(idx, name):
    """套用人工確認後，某頁某欄位的判定。"""
    return next(d[5] for d in app._eff(idx)[1] if d[2] == name)


def field_xy(name):
    """預覽圖上這個欄位值格的中心（畫布上的座標）；不在畫面上就先捲過去。"""
    f = app.results[app.shown][0][0]
    k = app._zoom * (f.scale or 1.0)
    bx, by, bw, bh = f.boxes[name][1]
    c = app.canvas
    region = [float(v) for v in str(c.cget("scrollregion")).split()] or [0, 0, 1, 1]
    full_h = max(1.0, region[3] - region[1])
    y_abs = (by + bh / 2) * k
    if not (c.canvasy(0) + 60 <= y_abs <= c.canvasy(0) + c.winfo_height() - 20):
        c.yview_moveto(max(0.0, (y_abs - c.winfo_height() / 2) / full_h))
        app.update()
    return int((bx + bw / 2) * k - c.canvasx(0)), int(y_abs - c.canvasy(0))


def drag_fixed(name):
    x, y = field_xy(name)
    u.drag(app.canvas, x, y, 0, -90)  # 往上拖＝已修改（預設）
    u.pump(400)


def r0(u):
    u.start(True, r1)


def r1(u):
    p1, p2 = page(1), page(2)
    eq((app._row_status(p1), app._row_status(p2)), ("不一致", "不一致"), "第1、2頁要審核")
    section("進入審核")
    app.enter_review()
    u.pump(500)
    eq(app.shown, p1, "從第1頁開始")

    section("拖在欄位框上的已修改只算那一格；這頁處理完才跳")
    drag_fixed("廠牌")
    eq(fstat(p1, "廠牌"), "已修改", "第1頁廠牌標成已修改")
    eq(app._row_status(p1), "已修改", "第1頁只有這一格：整頁變已修改")
    has(app._eff(p1)[0][3], "【已修改：廠牌】", "說明寫哪一格改過")
    eq(app.shown, p2, "第1頁處理完：跳到第2頁")
    drag_fixed("型式")
    eq(fstat(p2, "型式"), "已修改", "第2頁型式標成已修改")
    eq((fstat(p2, "廠牌"), fstat(p2, "單價")), ("不一致", "不一致"), "其他格不動")
    eq(app.shown, p2, "還有別的欄位沒處理：留在第2頁")
    has(app.lbl_rv_hint.cget("text"), "還有 2 個欄位要處理", "提示還剩幾格")
    texts = [w.cget("text") for box in app.rv_issues.winfo_children() for w in box.winfo_children()]
    check(any(t.startswith("型式") and "已修改" in t for t in texts) or any("紙本已修改" in t for t in texts),
          "處理過的欄位還列在右邊（打 ✓）", texts[:8])

    section("Enter：先標不一致的欄位，需確認的留在這頁")
    has(app.rv_btns["fixed"].cget("text"), "已修改：廠牌、單價", "按鈕寫會標哪幾格")
    u.key("Return")
    u.pump(400)
    eq((fstat(p2, "廠牌"), fstat(p2, "單價")), ("已修改", "已修改"), "廠牌、單價標成已修改")
    eq(app._row_status(p2), "需確認", "編號重複（需確認）還沒處理")
    eq(app.shown, p2, "還有需確認：留在第2頁")
    has(app.lbl_rv_hint.cget("text"), "還有要確認的", "提示還有要確認的")
    has(app.rv_btns["ok"].cget("text"), "其餘欄位無異常", "Space 的按鈕改叫「其餘欄位無異常」")

    section("Space：其餘無異常，這頁處理完才跳")
    u.key("space")
    u.pump(400)
    eq(app._row_status(p2), "已修改", "改過的格保留已修改，整頁是已修改")
    eq(fstat(p2, "型式"), "已修改", "整頁無異常不會蓋掉已修改的格")
    has(app.lbl_rv_key.cget("text"), "全部處理完了", "沒有待處理的頁了")

    section("取消整頁已修改：一格一格標的也一起取消")
    app.exit_review()
    u.pump(300)
    f2 = app.results[p2][0][0]
    check(app.ov.has_fixed_fields(f2), "第2頁有一格一格的已修改紀錄")
    app.toggle_fixed(p2)
    u.pump(200)
    check(not app.ov.has_fixed_fields(f2), "取消後欄位的已修改紀錄也清掉")
    eq(app._row_status(p2), "已確認無誤", "剩下按過的整頁無異常")
    eq(fstat(p2, "廠牌"), "已確認無誤", "廠牌回到整頁無異常")

    section("存檔、重開沿用")
    saved = json.loads((core.data_path(core.OVERRIDE_FILE)).read_text(encoding="utf-8"))
    check(any(k.startswith(f"{f2.file}|1|廠牌|") for k in saved.get("fixed_fields", {})),
          "第1頁廠牌的已修改存在人工確認紀錄（fixed_fields）", list(saved.get("fixed_fields", {}))[:3])
    ov2 = core.Overrides(core.data_path(core.OVERRIDE_FILE))
    row1, det1 = app.results[p1]
    eq(core.effective(row1, det1, ov2)[0][2], "已修改", "重新讀紀錄：第1頁還是已修改")

    section("框重疊時：處理完的那格退到後面")
    u.select(p1)
    u.pump(300)
    f1 = app.results[p1][0][0]
    f1.boxes["名稱"] = (f1.boxes["名稱"][0], f1.boxes["廠牌"][1])  # 模擬辨識錯誤：名稱的值格和廠牌的疊在一起
    app._show(p1)
    u.pump(300)
    x, y = field_xy("廠牌")
    at = lambda: app._field_at(SimpleNamespace(x=x, y=y))  # noqa: E731
    eq(fstat(p1, "廠牌"), "已修改", "第1頁廠牌已處理")
    eq(at(), "名稱", "疊在一起的地方點到的是沒處理過的名稱（廠牌退到後面）")
    order = app._box_order(f1.boxes, {d[2]: d[5] for d in app._eff(p1)[1]})
    eq(order[0], "廠牌", "處理過的廠牌最先畫（在最下面）")
    app._select_field("廠牌")
    app.unmark()  # 取消廠牌的已修改：又變成待處理
    u.pump(300)
    eq(fstat(p1, "廠牌"), "不一致", "取消後廠牌又是不一致")
    eq(at(), "廠牌", "待處理的廠牌回到最上面")
    order = app._box_order(f1.boxes, {d[2]: d[5] for d in app._eff(p1)[1]})
    eq(order[-1], "廠牌", "待處理的最後畫（在最上面）")
    u.close()


u.run(r0)
finish()
