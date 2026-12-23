"""一張需求單寫一段分號（開畫面）：0000123-0000125 拆成 3 件、每件一列，各自和清冊比對、各自標記；
登錄清單合併成一段；同一張的每一件，確認無誤、已修改會連動；改整段分號（件數變了）會整個重新比對；還原；第二輪每件各自對殘值處理清冊。
假資料：假需求單_一段分號.pdf 是假需求單第 1 頁把分號改成「0000123-0000125」（假清冊有 123、124，沒有 125）；
假需求單_跳號分號.pdf 分號是「0000123-4、0000126」（連號一段再跳號）；
假需求單_漏讀橫線.pdf 分號用標楷體寫「0000123－0000125」（辨識常把「－」整個漏掉，和「0000123、0000125」分不出來）。"""
from 共用 import D, UI, check, core, eq, finish, has, section

section("分號一段的寫法")
eq(core.sub_range("0000001-0000009"), [f"000000{k}" for k in range(1, 10)], "0000001-0000009 → 9 件")
eq(core.sub_range("0000001~0000003"), ["0000001", "0000002", "0000003"], "~ 也可以")
eq(core.sub_range("0000001至3"), ["0000001", "0000002", "0000003"], "至、迄號只寫後面幾位也可以")
eq(core.sub_range("0000123"), None, "一個分號不拆")
eq(core.sub_range("000-0123"), None, "多讀到一個「-」不拆（迄號位數比起號多）")
eq(core.sub_range("0000009-0000001"), None, "迄號比起號小不拆")
eq(core.sub_range("0000001-0000003、0000005、0000007-0000009"),
   ["0000001", "0000002", "0000003", "0000005", "0000007", "0000008", "0000009"], "連號、跳號、再連號")
eq(core.sub_range("0000001-3，5，7-9"), core.sub_range("0000001-0000003、0000005、0000007-0000009"),
   "後面的號碼只寫後幾位、用逗號分隔也可以")
eq(core.sub_range("0000123 一 0000124 、 0000126"), ["0000123", "0000124", "0000126"], "「-」被讀成「一」、前後有空白也可以")
eq(core.sub_range("0000,123"), None, "一個分號中間多讀到逗號不拆（會有分號 0）")
eq(core.sub_range("0000001-3、x"), None, "有一段看不懂就整個不拆")
eq(core._ranges(core.sub_range("0000001-3、5、7-9")), "1-3,5,7-9", "登錄清單合併回 1-3,5,7-9")

section("中間的符號整個沒讀到")
# 0000123-0000125 和 0000123、0000125 漏讀符號後一模一樣（實際辨識測過：細明體、標楷體的「、」也會漏掉），猜成一段會多出 0000124
eq(core.sub_range("0 0 0 0 1 2 3 0 0 0 0 1 2 5"), None, "黏在一起、不連號：可能是「-」也可能是「、」，不猜")
check(core.ambiguous_subs("0 0 0 0 1 2 3 0 0 0 0 1 2 5"), "不猜的會提示用更正自己填")
eq(core.sub_range("0 0 0 0 1 2 3 0 0 0 0 1 2 4"), ["0000123", "0000124"], "剛好連號（「-」「、」結果一樣）→ 拆開")
eq(core.sub_range("0000123 0000124、0000126"), ["0000123", "0000124", "0000126"], "跳號的那一段連號也可以")
eq(core.sub_range("0000123 0000125、0000127"), None, "跳號裡有一段分不出來就整個不拆")
eq(core.sub_range("00001230000125"), None, "中間沒有空白的不猜")
eq(core.sub_range("0000123 9"), None, "迄號只寫後幾位、「-」又沒讀到的不猜（可能是旁邊多一個字）")
eq(core.sub_range("0000123 0000124 0000126"), None, "「-」和「、」都沒讀到：分不出怎麼拆，不拆")
check(core.ambiguous_subs("0000123 0000124 0000126"), "這種會提示用更正自己填")
reg0 = core.Register([])
row = core.Matcher(None, reg0).check(core.FormResult("x.pdf", 1, ok=True, values={"編號": "123456789", "分號": "0000123 0000124 0000126"}))[0]
eq(row[2], "需確認", "分不出來的是需確認（不是清冊找不到）")
has(row[3], "分不出是一段還是跳號", "說明寫要自己填")

section("跳號的假需求單（辨識到拆開）")
from 共用 import workdir  # noqa: E402
w = workdir("19_一段分號_跳號", forms=(D / "假需求單_跳號分號.pdf",))
f = core.read_forms(w / "需求單掃描" / "假需求單_跳號分號.pdf", None)[0]
eq([c.values["分號"] for c in core.split_form(f)], ["0000123", "0000124", "0000126"], "「0000123-4、0000126」拆成 3 件")
w = workdir("19_一段分號_漏讀", forms=(D / "假需求單_漏讀橫線.pdf",))
f = core.read_forms(w / "需求單掃描" / "假需求單_漏讀橫線.pdf", None)[0]
eq(len(core.split_form(f)), 1, "標楷體「0000123－0000125」辨識沒讀到「－」：分不出來，不拆（一列）")
check(core.ambiguous_subs(f.values.get("分號")), "提示用更正自己填", f.values.get("分號"))

u = UI("19_一段分號", forms=(D / "假需求單_一段分號.pdf",))
app = u.app


def r1(u):
    section("拆成每一件一列")
    eq([r[1] for r in u.rows()], ["第1頁（1/3）", "第1頁（2/3）", "第1頁（3/3）"], "清單：第1頁的第 1～3 件")
    eq([r[2] for r in u.rows()], ["123456789-0000123", "123456789-0000124", "123456789-0000125"], "每件的編號-分號")
    eq(u.results()[:2], ["一致", "一致"], "123、124 和清冊一致")
    check(u.results()[2] != "一致", "125 清冊沒有 → 有問題", u.results()[2])
    has(u.rows()[2][4], "清冊中找不到", "說明寫清冊找不到")
    has(app.lbl_prog.cget("text"), "完成 1 頁", "進度算 1 頁（不是 3 頁）")
    u.select(1)
    has(app.lbl_page.cget("text"), "第 2／3 件", "右邊標題寫第幾件")
    text = core.registration_list([r for r, _ in app._all_eff()], app.final[3], app.ov)[0]
    eq(text, "#PTOOL財產報廢\n123456789 123-124\n#變賣收入 123456789 123-124 89", "登錄清單：沒問題的合併成一段")

    section("每一件各自標記")
    u.select(2)
    u.click(app.btn_notreg)
    eq(u.results(), ["一致", "一致", "無法登錄"], "只有第 3 件變成無法登錄")
    u.paste_results("#PTOOL報廢結果\n123456789\t123\t成功\t\n123456789\t124\t失敗\t搜尋結果是空的")
    eq(u.results(), ["一致", "無法登錄", "無法登錄"], "登錄結果也是每一件各自對")
    check(app.ov.is_registered(app.results[0][0][0]) and not app.ov.is_registered(app.results[1][0][0]),
          "第 1 件已登錄、第 2 件沒有")

    section("改整段分號（件數變了）")
    u.correct(0, sub="0000123-0000124")
    u.wait_done(r2)


def r2(u):
    eq([r[2] for r in u.rows()], ["123456789-0000123", "123456789-0000124"], "改成 123-124 → 2 件")
    eq(u.results()[0], "一致", "第 1 件的已登錄還在")
    check(app.ov.is_registered(app.results[0][0][0]), "第 1 件的已登錄紀錄沿用")
    u.select(0)
    has(u.field("編號")[5], "已人工確認", "整段改過＝人工確認")
    u.correct(1, button="還原成辨識值")
    u.wait_done(r3)


def r3(u):
    eq(len(u.rows()), 3, "還原整段 → 回到 3 件")
    eq(app.ov.keys, {}, "更正紀錄清掉")
    u.start(False, r4)


def r4(u):
    section("第二輪：每一件各自和殘值處理清冊對")
    # 假減損單只有 123：第 1 件已登錄、在殘值處理清冊上；第 2、3 件是無法登錄，不去殘值處理清冊找
    eq(u.results(), ["一致", "無法登錄", "無法登錄"], "第二輪結果")
    has(app.lbl_prog.cget("text"), "完成 1 頁", "第二輪進度也算 1 頁")
    u.close()


u.run(lambda u: u.start(True, r1))


def l1(u):
    """同一張需求單拆開的每一件：紙本是同一張，確認無誤、已修改要一起標。"""
    a = u.app
    section("同一張拆開的每一件：標記會連動")
    eq(u.results()[:2], ["不一致", "不一致"], "名稱和清冊不同：第 1、2 件都不一致")
    u.select(0)
    u.select_field("名稱")
    u.click(a.btn_mark_field)
    eq(u.results()[:2], ["已確認無誤", "已確認無誤"], "第 1 件的名稱標無異常 → 第 2 件的名稱一起")
    check(u.results()[2] != "已確認無誤", "第 3 件（清冊沒有 125，名稱以外還有問題）不會因為欄位標記就放行", u.results()[2])
    u.select(1)
    u.select_field("名稱")
    a.unmark()
    u.pump(200)
    eq(u.results()[:2], ["不一致", "不一致"], "在第 2 件取消名稱 → 第 1 件也取消")

    u.select(1)
    u.click(a.btn_mark_page)
    eq(u.results(), ["已確認無誤"] * 3, "第 2 件整頁無異常 → 3 件都確認無誤")
    u.select(2)
    a.unmark()
    u.pump(200)
    eq(u.results()[:2], ["不一致", "不一致"], "在第 3 件取消整頁 → 3 件都取消")
    check(u.results()[2] != "已確認無誤", "第 3 件也取消", u.results()[2])

    u.select(0)
    u.click(a.btn_fixed)
    eq(u.results()[:2], ["已修改", "已修改"], "第 1 件已修改 → 同一張的其他件一起")
    print("    （第 3 件：", u.results()[2], "）")
    u.click(a.btn_fixed)
    eq(u.results()[:2], ["不一致", "不一致"], "再按一次一起取消")
    u.close()


u = UI("19_一段分號_連動", forms=(D / "假需求單_一段分號.pdf",),
       register_override={"123": {"財產名稱": "ZZZ"}, "124": {"財產名稱": "ZZZ"}})
u.run(lambda u: u.start(True, l1))
finish()
