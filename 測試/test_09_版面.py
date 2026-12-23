"""版面（開畫面）：拖分隔線、資料夾設定展開，關掉再開會記住；1280×760 小視窗時按鈕都看得到。只用假資料。"""
import json

from 共用 import UI, check, core, eq, finish, section

u = UI("09_版面")


def table_ok(u, label, rows=5):
    """展開的欄位表至少看得到 rows 列，下面的按鈕也還在畫面上。"""
    app = u.app
    u.pump(300)
    tv = app.tree_f
    rh = int(u.ui.ttk.Style().lookup("Treeview", "rowheight") or 30)
    kids = tv.get_children()
    head = tv.bbox(kids[0])[1] if kids and tv.bbox(kids[0]) else rh  # 第一列的位置＝標題列高
    shown = (tv.winfo_height() - head) // rh
    want = rows
    check(tv.winfo_ismapped() and shown >= want, f"{label}：欄位表看得到 {want} 列以上", f"{shown} 列（高 {tv.winfo_height()}）")
    bottom = app.winfo_rooty() + app.winfo_height()
    for b in (app.btn_fixed, app.btn_correct):
        if b.winfo_manager():
            check(b.winfo_ismapped() and b.winfo_rooty() + b.winfo_height() <= bottom, f"{label}：「{b.cget('text')}」還在畫面上")


def r1(u):
    app = u.app
    section("記住版面")
    u.select(2)
    u.click(app.btn_notreg)
    check(app.chips["無法登錄"].winfo_ismapped(), "有無法登錄時顯示統計")
    u.click(app.btn_folders)
    check(app.folder_grid.winfo_ismapped(), "資料夾設定展開")
    # 真的用滑鼠拖分隔線
    sx, sy = app.pw.sash_coord(0)
    u.drag(app.pw, sx + 2, app.pw.winfo_height() // 2, int(app.pw.winfo_width() * 0.30) - sx, 0)
    check(not app._fields_open and not app.tree_f.winfo_ismapped(), "細項欄位表預設收合")
    u.select(1)
    u.click(app.btn_fields)  # 展開欄位表後，上下的分隔線才是自己拖的位置
    check(app.tree_f.winfo_ismapped(), "按「顯示全部欄位」展開")
    # 資料夾設定展開時空間最少（150% 縮放、最大化時只剩約 4 列；預覽圖不再縮）
    table_ok(u, "資料夾設定展開時", rows=4)
    vx, vy = app.vp.sash_coord(0)
    u.drag(app.vp, app.vp.winfo_width() // 2, vy + 2, 0, int(app.vp.winfo_height() * 0.60) - vy)
    app._save_layout()  # 關程式時會做的事（_on_close）
    data = json.loads((core.HERE / core.DATA_DIR / core.LAYOUT_FILE).read_text(encoding="utf-8"))
    check(data, "關掉時存了版面設定", data)
    u.close()


u.run(lambda u: u.start(True, r1))

u2 = UI.__new__(UI)  # 同一個工作資料夾再開一次（不清掉版面設定）
u2.__dict__.update(u.__dict__)
u2.app = u.ui.App()
u2.app.report_callback_exception = u2._exc
u2._front()


def r2(u):
    app = u.app
    app.update()
    lr = app.pw.sash_coord(0)[0] / app.pw.winfo_width()
    tb = app.vp.sash_coord(0)[1] / app.vp.winfo_height()
    check(abs(lr - 0.30) < 0.03, "重開後左右比例沿用", f"{lr:.2f}")
    check(abs(app._open_frac() - 0.60) < 0.03, "重開後記得上下比例", f"{app._open_frac():.2f}")
    # 欄位表會太矮時往上推（資料夾設定展開時空間少），不然照存的比例；
    # 預覽圖已經縮到最矮（PREVIEW_MIN_H）就不能再推了，這時欄位表看得到 4 列就好（下面的 table_ok 檢查）
    check(abs(tb - 0.60) < 0.03 or app.tree_f.winfo_height() >= app._table_need() - 8
          or app.vp.sash_coord(0)[1] <= u.ui.PREVIEW_MIN_H + 3,
          "重開後上下比例沿用（欄位表放不下時往上推）", f"{tb:.2f}，表高 {app.tree_f.winfo_height()}")
    table_ok(u, "重開後", rows=4)
    check(app.folder_grid.winfo_ismapped(), "資料夾設定維持展開")
    u.click(app.btn_folders)
    section("1280×760 小視窗（螢幕縮放 150% 時放不下就最大化）")
    u.window(1280, 760)
    app.after(800, lambda: small(u))


def small(u):
    app = u.app
    u.select(1)
    app.update()
    if app._fields_open:
        table_ok(u, "小視窗")
    for b in (app.btn_fixed, app.btn_correct, app.btn_notreg, app.btn_registered):
        right = b.winfo_rootx() + b.winfo_width()
        check(b.winfo_ismapped() and right <= app.winfo_rootx() + app.winfo_width(), f"「{b.cget('text')}」看得到")
    for i, c in enumerate(app.panels):  # 每一步的面板切過去看，按鈕都在面板裡
        u.step(i)
        for b in c["btns"].winfo_children():
            if not b.winfo_manager():  # 「開始審核」只在有待處理時出現
                continue
            right = b.winfo_rootx() + b.winfo_width()
            check(b.winfo_ismapped() and right <= c["frame"].winfo_rootx() + c["frame"].winfo_width() + 2,
                  f"步驟 {i + 1} 按鈕「{b.cget('text')}」看得到")
    check(app.chips["一致"].winfo_ismapped(), "統計數字沒被擠掉")
    u.shot("小視窗.png")
    u.close()


u2.run(lambda u: u.start(True, r2))
finish()
