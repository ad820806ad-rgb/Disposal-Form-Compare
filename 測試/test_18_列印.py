"""列印殘值處理清冊：
- 位置計算、設定值、標註（不用印表機）
- 視窗操作（假的印表機，不會真的印）
- Windows：用「Microsoft Print to PDF」真的印到檔案，檢查頁數、橫向、內容和標註（沒有這台印表機就略過這段）
只用假資料。"""
import sys
import threading
import time

import pymupdf

from 共用 import LEDGER_PDF, OUT, UI, check, eq, finish, has, section, walk
import 列印 as pr  # noqa: E402

section("位置：實際大小置中，超過才縮小")
A4 = pr.Paper(6816, 4760, 7016, 4960, 100, 100, 600, 600)  # 600 DPI、A4 橫向、四邊各留 100 點
x0, y0, x1, y1 = pr.place(841.97, 594.99, A4)
check(x0 >= 0 and y0 >= 0 and x1 <= 6816 and y1 <= 4760, "A4 滿版：縮小到可列印範圍內", (x0, y0, x1, y1))
check(abs((x1 - x0) / (y1 - y0) - 841.97 / 594.99) < .002, "等比例，不變形")
eq(round((x1 - x0) / (841.97 / 72 * 600) * 100), 96, "縮小成 96%（和 PDF 程式一樣）")
x0, y0, x1, y1 = pr.place(420, 297, A4)
eq(x1 - x0, 3500, "比紙小的頁面照實際大小，不放大")
check(abs((x0 + A4.off_x) - (A4.full_w - x1 - A4.off_x)) <= 1, "置中")

section("固定的設定")
dm = pr.DEVMODE()
pr.apply_settings(dm)
eq((dm.dmOrientation, dm.dmPaperSize, dm.dmCopies, dm.dmColor, dm.dmDuplex), (2, 9, 1, 2, 2),
   "橫向、A4、1 份、彩色、雙面翻轉長邊")

section("標註會一起印")
OUT.mkdir(exist_ok=True)
marked = OUT / "18_有標註.pdf"
with pymupdf.open(LEDGER_PDF) as d, pymupdf.open(LEDGER_PDF) as d2:
    d.insert_pdf(d2)  # 兩頁
    a = d[0].add_rect_annot(pymupdf.Rect(300, 200, 420, 300))
    a.set_colors(stroke=(1, 0, 0), fill=(1, 0, 0))
    a.update()
    d.save(marked)


def red(im):
    return sum(1 for r, g, b in im.convert("RGB").resize((421, 297)).getdata() if r > 200 and g < 80 and b < 80)


with pymupdf.open(marked) as d:
    im = pr.render(d[0], pr.place(d[0].rect.width, d[0].rect.height, A4), A4)
    check(red(im) > 500, "轉出來的圖有標註（紅色方塊）", red(im))
    check(im.width <= 3600, "圖最多 300 DPI", im.size)

if sys.platform == "win32":
    section("真的印（Microsoft Print to PDF）")
    names, default = pr.printers()
    print("  印表機：", names, "預設：", default)
    name = "Microsoft Print to PDF"
    if name not in names:
        print("  （沒有這台印表機，略過）")
    else:
        dst = OUT / "18_印出來.pdf"
        dst.unlink(missing_ok=True)
        sent = []
        eq(pr.print_pdf(marked, name, progress=lambda i, n: sent.append((i, n)), output=dst.resolve()), 2, "送出 2 頁")
        eq(sent, [(1, 2), (2, 2)], "每頁回報進度")
        print("  雙面：", pr.can_duplex(name))
        t0, n = time.time(), 0
        while time.time() - t0 < 30 and not n:  # 等列印服務寫完檔案
            time.sleep(.5)
            try:
                n = pr.page_count(dst)
            except Exception:
                n = 0
        eq(n, 2, "印出來是 2 頁")
        if n:
            with pymupdf.open(dst) as d:
                w, h = d[0].rect.width, d[0].rect.height
                check(w > h and abs(w - 842) < 4 and abs(h - 595) < 4, "A4 橫向", (w, h))
                pix = d[0].get_pixmap(dpi=72)
                from PIL import Image
                out = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                out.save(OUT / "18_印出來.png")
                check(red(out) > 500, "印出來有標註、有顏色", red(out))
                dark = [sum(out.convert("L").crop((x, 0, x + pix.width // 2, pix.height)).histogram()[:128])
                        for x in (0, pix.width // 2)]
                check(min(dark) > 100, "左右兩邊都有內容（沒有被切掉）", dark)
        try:
            pr.print_pdf(marked, "沒有這台印表機")
            check(False, "印表機不存在要報錯")
        except pr.PrintError as e:
            has(e, "打不開", "印表機不存在：說明原因")
else:
    try:
        pr.printers()
        check(False, "不是 Windows 要報錯")
    except pr.PrintError:
        check(True, "不是 Windows：說明不能列印")

u = UI("18_列印")
app = u.app
jobs, gate = [], threading.Event()


def fake_print(path, printer, progress=None, stop=None, output=None):
    n = pr.page_count(path)
    for i in range(1, n + 1):
        gate.wait(5)
        if stop.is_set():
            return 0
        progress(i, n)
    jobs.append((path.name, printer))
    if printer == "壞掉的":
        raise pr.PrintError("沒有紙")
    return n


u.ui.printing.printers = lambda: (["事務機", "單面機", "壞掉的"], "事務機")
u.ui.printing.can_duplex = lambda p: p != "單面機"
u.ui.printing.print_pdf = fake_print


def r0(u):
    u.start(True, lambda u: u.start(False, r1))


def r1(u):
    section("位置：第二輪比對完才出現")
    check(app.btn_print.master is app.panels[4]["btns"], "在第 5 步（第二輪比對）")
    u.step(3)
    check(not app.btn_print.winfo_ismapped(), "第 4 步（下載殘值處理清冊）沒有列印")
    u.step(4)
    check(app.btn_print.winfo_ismapped(), "第二輪比對完：第 5 步出現「列印殘值處理清冊…」")
    section("視窗")
    (u.w / "殘值處理清冊" / "壞檔.pdf").write_bytes(b"x")
    marked2 = u.w / "殘值處理清冊" / "第二份.pdf"
    marked2.write_bytes(marked.read_bytes())
    app._refresh_counts_of_inputs()
    n = len(u.dialogs())
    u.click(app.btn_print)
    dlg = u.wait_dialog(n)
    w = app.pr
    eq(w["var"].get(), "事務機", "先選預設印表機")
    has(w["btn"].cget("text"), "2 份檔案，共 3 頁", "預設全部檔案，打不開的不算")
    check(any("雙面（翻轉長邊）" in str(x.cget("text")) for x in walk(dlg) if isinstance(x, u.ui.ttk.Label)), "寫出固定的設定")
    u.shot("列印.png", dlg)
    u.pick(w["cb"], "單面機")
    has(w["lbl_dup"].cget("text"), "單面", "不能雙面的印表機會提醒")
    u.pick(w["cb"], "事務機")
    eq(w["lbl_dup"].cget("text").strip(), "", "可以雙面就不提醒")

    section("列印、停止")
    u.click(w["btn"])
    eq(str(w["btn"].cget("state")), "disabled", "送印中不能再按")
    u.click(w["btn_close"])  # 停止列印
    gate.set()
    u.pump(500)
    eq(jobs, [], "停止：沒有印出")
    has(w["lbl"].cget("text"), "取消", "寫已取消")
    u.click(w["btn"])
    u.pump(600)
    eq(sorted(jobs), sorted([("假減損單.pdf", "事務機"), ("第二份.pdf", "事務機")]), "兩份都送到選的印表機")
    has(w["lbl"].cget("text"), "已送到「事務機」，共 3 頁", "寫送出幾頁")
    u.pick(w["cb"], "壞掉的")
    u.click(w["btn"])
    u.pump(600)
    has(w["lbl"].cget("text"), "沒有紙", "失敗時寫原因")
    u.click(w["btn_close"])
    check(not dlg.winfo_exists(), "關閉視窗")
    u.close()


u.run(r0)
finish()
