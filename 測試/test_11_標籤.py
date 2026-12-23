"""標籤（開畫面）：右上「產生標籤…」開視窗，選保管單位／保管人、紙張，按「產生 Word 標籤…」，檢查 Word 內容和版面
（和原「產生文件」程式相同：A4、3 欄 × 9 列、標楷體、白紙印格線）。也可以印這次需求單上的品項。只用假資料。"""
from docx import Document

from 共用 import UI, check, eq, finish, has, section  # noqa: I001（共用 會把程式資料夾加進 sys.path）
import 標籤 as labels  # noqa: E402

u = UI("11_標籤")
app = u.app


def doc_info(path):
    d = Document(str(path))
    cells = [c.text for t in d.tables for r in t.rows for c in r.cells]
    run = next(r for p in d.tables[0].rows[0].cells[0].paragraphs for r in p.runs)
    return d, [c for c in cells if c.strip()], run


def r1(u):
    section("產生標籤視窗")
    n = len(u.dialogs())
    u.click(app.btn_labels)
    u.wait_dialog(n)
    check(app._labels_shown(), "按右上「產生標籤…」開視窗")
    lb = app.lb
    has(lb["lbl_n"].cget("text"), "請選擇保管單位或保管人", "還沒選時提示要選")
    eq(str(lb["btn_go"].cget("state")), "disabled", "還沒選時不能按產生")
    eq(list(lb["cb_unit"].cget("values")), ["總務科"], "保管單位清單來自清冊")
    eq(list(lb["cb_keeper"].cget("values")), ["李大華", "王小明"], "保管人清單來自清冊")

    section("依保管單位")
    u.pick(lb["cb_unit"], "總務科")
    eq(lb["var_unit"].get(), "總務科", "下拉選單點選保管單位")
    has(lb["lbl_n"].cget("text"), "共 2 張標籤，1 頁", "總務科現存 2 筆（已減損的不印）")
    u.pick(lb["cb_keeper"], "王小明")
    has(lb["lbl_n"].cget("text"), "共 1 張標籤", "再選保管人：剩 1 筆")
    u.click(lb["rb_paper"]["白紙"])
    eq(lb["var_paper"].get(), "白紙", "選白紙")
    u.click(lb["btn_go"])
    check(u.saved_as.exists(), "存成 Word 檔", u.saved_as)
    eq(u.opened, [str(u.saved_as)], "產生後打開 Word 檔")
    has(u.last_msg(), "自行剪貼黏於財產及物品", "提醒標籤用途（和原程式相同）")
    d, cells, run = doc_info(u.saved_as)
    eq(len(d.tables), 1, "1 頁 1 個表格")
    eq((len(d.tables[0].rows), len(d.tables[0].columns)), (9, 3), "3 欄 × 9 列")
    eq(cells, [" 臺北市政府消防局\n 財產:123456789-0000123\n 名稱:AAA\n 購置:101/01/01 可報廢:109/01/01\n"
               " 廠牌:BBBCCC\n 保管單位:總務科"], "標籤內容")
    eq(d.tables[0].style.name, "Table Grid", "白紙印格線")
    eq(run.font.size.pt, 9, "白紙 9 pt")
    eq(run.font.name, "標楷體", "標楷體")
    sec = d.sections[0]
    eq((round(sec.page_width.mm), round(sec.page_height.mm), round(sec.top_margin.mm)), (210, 297, 17), "A4、上邊界 17 mm")

    section("這次需求單上的品項＋專用標籤紙")
    u.saved_as.unlink()
    u.click(lb["rb_forms"])
    eq(lb["var_src"].get(), "forms", "選這次需求單上的品項")
    has(lb["lbl_n"].cget("text"), "共 2 張標籤", "需求單 3 頁：123 重複只印一次，加 999")
    u.click(lb["rb_paper"]["專用標籤紙"])
    u.click(lb["btn_go"])
    d, cells, run = doc_info(u.saved_as)
    eq([c.split("\n")[1] for c in cells], [" 財產:123456789-0000123", " 財產:123456789-0000999"], "兩張標籤")
    check(d.tables[0].style is None or d.tables[0].style.name != "Table Grid", "專用標籤紙不印格線",
          d.tables[0].style.name if d.tables[0].style else None)
    eq(run.font.size.pt, 8, "專用標籤紙 8 pt")
    eq(round(d.sections[0].top_margin.mm), 18, "上邊界 18 mm")

    section("只印勾選的幾張")
    tv = lb["tree"]
    keys = list(tv.get_children())
    eq(len(keys), 2, "勾選清單列出 2 筆")
    eq([tv.set(k, "chk") for k in keys], ["☑", "☑"], "預設全部勾選")
    u.click_row(tv, keys[1], "#1")
    eq(tv.set(keys[1], "chk"), "☐", "點一下取消勾選")
    has(lb["lbl_n"].cget("text"), "共 1 張標籤，1 頁（勾了 1 / 2 筆）", "張數只算勾選的")
    u.saved_as.unlink()
    u.click(lb["btn_go"])
    d, cells, run = doc_info(u.saved_as)
    eq([c.split("\n")[1] for c in cells], [" 財產:123456789-0000123"], "Word 只有勾選的那張")
    u.click(lb["btn_none"])
    eq([tv.set(k, "chk") for k in keys], ["☐", "☐"], "全不選")
    eq(str(lb["btn_go"].cget("state")), "disabled", "都沒勾不能按產生")
    has(lb["lbl_n"].cget("text"), "都沒勾", "提示要勾")
    u.click(lb["btn_all"])
    has(lb["lbl_n"].cget("text"), "共 2 張標籤", "全選")
    u.click(lb["ent_q"])
    u.type("999")
    u.pump(150)
    eq(len(tv.get_children()), 1, "搜尋 999 只列 1 筆")
    u.click(lb["btn_none"])
    has(lb["lbl_n"].cget("text"), "共 1 張標籤", "全不選只作用在搜尋列出來的")
    lb["var_q"].set("")
    u.pump(100)
    eq(len(tv.get_children()), 2, "清掉搜尋又列出 2 筆，勾選狀態保留")
    eq([tv.set(k, "chk") for k in keys], ["☑", "☐"], "勾選狀態保留")
    tv.focus_set()
    tv.selection_set(keys)
    u.key("space")
    eq([tv.set(k, "chk") for k in keys], ["☑", "☑"], "選好幾列按空白鍵一起勾")

    section("用編號、分號搜尋整份清冊")
    u.click(lb["rb_search"])
    eq(list(tv.get_children()), [], "還沒加入：清單是空的")
    has(lb["lbl_n"].cget("text"), "請輸入編號或分號", "提示要輸入")
    u.click(lb["ent_id"])
    u.type("6789")
    u.pump(400)
    has(lb["lbl_find"].cget("text"), "找到 3 筆", "編號打一部分就找得到")
    u.click(lb["ent_sub"])
    u.type("0124")
    u.pump(400)
    has(lb["lbl_find"].cget("text"), "找到 1 筆", "再加分號（前面的 0 不算）")
    u.key("Return")
    eq([tv.set(k, "code") for k in tv.get_children()], ["123456789-124"], "Enter 加入清單，不用選保管單位／保管人")
    has(lb["lbl_find"].cget("text"), "已經在清單裡", "加過的不會再加一次")
    u.click(lb["ent_sub"])
    u.key("End")
    for _ in range(4):
        u.key("BackSpace", ms=0)
    u.type("999")
    u.pump(400)
    u.click(lb["btn_add"])
    rows = [(tv.set(k, "code"), tv.set(k, "chk")) for k in tv.get_children()]
    eq(rows, [("123456789-124", "☑"), ("123456789-999", "☐")], "第二次搜尋接在後面；已減損的先不勾")
    has(tv.set(tv.get_children()[1], "name"), "已減損", "寫出已減損")
    u.click_row(tv, tv.get_children()[1], "#1")
    has(lb["lbl_n"].cget("text"), "共 2 張標籤", "勾了就一起印")
    u.shot("搜尋清冊.png", app.lb["frame"])
    u.saved_as.unlink()
    u.click(lb["btn_go"])
    d, cells, run = doc_info(u.saved_as)
    eq([c.split("\n")[1] for c in cells], [" 財產:123456789-0000124", " 財產:123456789-0000999"], "Word 是兩次搜尋加入的品項")
    u.click(lb["btn_clear"])
    eq(list(tv.get_children()), [], "清空清單")
    u.close()


u.run(lambda u: u.start(True, r1))

section("很多張：自動分頁")
many = [labels.Label("物品", "5010101", str(i), "名稱很長很長很長很長很長很長很長很長", "牌", "型", "100/01/01", "", "某科")
        for i in range(1, 29)]
d = labels.build(many, "專用標籤紙")
eq(len(d.tables), 2, "28 張 → 2 頁")
has(d.tables[0].rows[0].cells[0].text, "物品:5010101-0000001", "物品用「物品」開頭、分號補 0 到 7 位")
eq(d.tables[0].rows[0].cells[0].text.split("\n")[2], " 名稱:" + "名稱很長很長很長很長很長很長很長很長"[:16], "名稱最多 16 字")
eq(d.tables[1].rows[0].cells[1].text.strip(), "", "第 2 頁只有 1 張，其他空白")
eq(round(d.tables[1].rows[0].height.mm), 30, "列高 30 mm")
finish()
