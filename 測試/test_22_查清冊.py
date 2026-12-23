"""「查清冊…」（開畫面）：不用選需求單，輸入編號、分號就列出清冊上的資料；窄視窗時按鈕不擋到步驟。只用假資料。"""
from 共用 import UI, check, eq, finish, has, real, section

u = UI("22_查清冊", register_override={"124": {"財產名稱": "辦公椅", "保管人": "李大華"}})
app = u.app


def rows():
    tv = app.fd["tree"]
    return [tuple(map(str, tv.item(i, "values"))) for i in tv.get_children()]


def det(k):
    return app.fd["det"][k].cget("text")


def query(a, b):
    u.click(app.fd["btn_clear"])
    for e, t in ((app.fd["ent_id"], a), (app.fd["ent_sub"], b)):
        if t:
            u.click(e)
            u.type(t)
    u.pump(500)


def s0(u):
    section("還沒檢查就能查（起步卡）")
    check(app.start_card.winfo_ismapped(), "在起步卡，還沒有需求單")
    u.click(app.btn_find)
    u.wait(lambda: "清冊共 3 筆" in app.fd["lbl"].cget("text"), s1, "清冊讀好")


def s1(u):
    eq(rows(), [], "還沒輸入：不列")
    query("4567", "")
    has(app.fd["lbl"].cget("text"), "找到 3 筆", "編號打一部分")
    eq([r[0] for r in rows()], ["123456789－123", "123456789－124", "123456789－999"], "依分號排")
    query("", "124")
    eq([r[:2] for r in rows()], [("123456789－124", "辦公椅")], "只填分號")
    eq((det("名稱"), det("廠牌"), det("型式"), det("保管人"), det("保管單位"), det("狀態")),
       ("辦公椅", "BBB", "CCC", "李大華", "總務科", "現存"), "下面列出詳細資料")
    eq(det("這次的需求單"), "沒有", "還沒檢查：沒有對到的需求單")
    query("123456789-0000999", "")
    eq([(r[0], r[5]) for r in rows()], [("123456789－999", "減損")], "直接貼「編號-分號」，看得出已減損")
    query("555", "")
    has(app.fd["lbl"].cget("text"), "沒有符合", "找不到會說")
    eq(det("名稱"), " ", "詳細資料清空")
    u.key("Escape")
    u.pump(200)
    check(not app.fd["dlg"].winfo_exists(), "Esc 關掉")
    u.start(True, s2)


def s2(u):
    section("檢查完：寫出是哪一張需求單")
    app.focus_force()
    real.key(app, "g", ("ctrl",), 400)
    check(app.fd["dlg"].winfo_exists(), "Ctrl+G 打開")
    query("123456789", "")
    eq(app.fd["tree"].selection(), ("0",), "自動選第一筆")
    has(det("這次的需求單"), "第1頁", "寫在哪一頁")
    u.shot("查清冊.png", dlg=app.fd["dlg"])
    u.key("Down")
    eq(app.fd["tree"].selection(), ("1",), "輸入框按 ↓ 換下一筆")
    eq(det("名稱"), "辦公椅", "詳細資料跟著換")
    u.key("Escape")
    u.pump(200)

    section("窄視窗：右上按鈕不擋到步驟")
    for w, h in ((1440, 880), (1280, 760), (1270, 760), (1060, 720), (1024, 700)):
        if u.window(w, h):
            continue  # 螢幕放不下，變成最大化
        u.pump(500)
        s = app.steps[4]
        right = max(s["title"].winfo_rootx() + s["title"].winfo_width(),
                    s["sub"].winfo_rootx() + s["sub"].winfo_width() if s["sub"].winfo_ismapped() else 0)
        need = s["title"].winfo_reqwidth()
        check(right <= app.btn_new.winfo_rootx() and s["title"].winfo_width() >= need,
              f"寬 {w}：第 5 步沒有被擋住", (right, app.btn_new.winfo_rootx(), s["title"].winfo_width(), need))
        check(app.btn_find.winfo_ismapped() and app.btn_find.winfo_width() >= app.btn_find.winfo_reqwidth(), f"寬 {w}：看得到「查清冊…」")
        u.shot(f"寬{w}.png")
    u.close()


u.run(s0)
finish()
