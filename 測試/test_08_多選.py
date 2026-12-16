"""多選（開畫面）：清單多選後按鈕／右鍵套用到全部、有的有有的沒有時一律打開、更正編號只能一頁、
Ctrl+A、右鍵在範圍內保留多選、「無法登錄」分頁抽除整張單、一次改很多頁只存一次檔。只用假資料。"""
from 共用 import UI, check, core, eq, finish, has, section

saves = [0]
_save = core.Overrides.save


def counting_save(self):
    if self.path and not getattr(self, "_hold", 0):
        saves[0] += 1
    _save(self)


core.Overrides.save = counting_save
u = UI("08_多選")
app = u.app


class Ev:
    def __init__(self, idx):
        bb = app.tree.bbox(str(idx))
        self.x, self.y, self.x_root, self.y_root = bb[0] + 5, bb[1] + 3, 0, 0


def r1(u):
    section("選 3 頁")
    u.select(0, 1, 2)
    eq(app.lbl_r2.cget("text"), "已選 3 頁：", "按鈕列左邊顯示已選頁數")
    eq(str(app.btn_correct.cget("state")), "disabled", "更正編號停用")
    eq(str(app.btn_mark_field.cget("state")), "disabled", "欄位標記停用")
    eq(app.btn_exclude.cget("text"), "⊘ 抽除", "抽除按鈕")
    saves[0] = 0
    app.toggle_notreg()
    app.update()
    eq(u.results(), ["無法登錄"] * 3, "3 頁一起標無法登錄")
    eq(saves[0], 1, "只存 1 次檔")
    eq(app.btn_notreg.cget("text"), "↺ 取消無法登錄", "全部都是 → 按鈕變成取消")
    app.toggle_notreg()
    app.update()
    check("無法登錄" not in u.results(), "再按一次一起取消")

    section("有的有、有的沒有")
    u.select(0)
    app.toggle_notreg()
    app.update()
    u.select(0, 1)
    eq(app.btn_notreg.cget("text"), "✖ 無法登錄", "混合時按鈕是「無法登錄」")
    app.toggle_notreg()
    app.update()
    eq(u.results()[:2], ["無法登錄", "無法登錄"], "按下去兩頁都變成無法登錄")
    check(u.results()[2] != "無法登錄", "沒選的第3頁不受影響")

    section("已登錄、已修改")
    u.select(0, 1, 2)
    app.toggle_registered()
    app.update()
    check(all(app.ov.is_registered(app.results[i][0][0]) for i in range(3)), "3 頁一起已登錄")
    check("無法登錄" not in u.results(), "標已登錄時無法登錄一起取消")
    app.correct_key()
    has(u.last_msg(), "一次只能改一頁", "多選時按更正會提示")
    app._select_all_pages()
    app.update()
    eq(len(app.tree.selection()), 3, "Ctrl+A 全選")
    app.toggle_fixed()
    app.update()
    eq(u.results(), ["一致", "已修改", "已修改"], "全選勾已修改：一致的頁跳過")
    app.toggle_registered()
    app.update()

    section("右鍵")
    app.menu.tk_popup = lambda *a: None
    u.select(0, 1)
    app._page_menu(Ev(1))
    app.update()
    eq(app.tree.selection(), ("0", "1"), "在選取範圍內按右鍵：保留多選")
    eq(app.menu.entrycget(6, "label"), "⊘ 抽除選取的 2 頁", "選單寫出頁數")
    app._page_menu(Ev(2))
    app.update()
    eq(app.tree.selection(), ("2",), "在範圍外按右鍵：只選那一頁")
    eq(app.menu.entrycget(6, "label"), "⊘ 抽除此頁（誤放的需求單）", "單頁的選單文字")

    section("「無法登錄」分頁抽除整張單")
    u.select(0, 1, 2)
    app.toggle_notreg()
    app.update()
    app._import_lookup("#PTOOL減損單號結果\n123456789\t123\tA1130001\t113/05/02\t\t113年度第一批報廢\n", None)
    app.update()
    tv = app.tree_nr
    g = tv.get_children()[0]
    eq(tv.item(g, "text"), "A1130001", "第一組是 A1130001")
    tv.selection_set(g)
    app.update()
    app._exclude_from_nr()
    app.update()
    has(u.msgs[-1][2], "抽除選取的 2 頁", "抽除前確認頁數")
    eq(u.results(), ["已抽除", "已抽除", "無法登錄"], "那張單底下的 2 頁都抽除")
    eq(app.nb.tab(3, "text"), "無法登錄（1）", "分頁跟著更新")
    u.select(0, 1)
    eq(app.btn_exclude.cget("text"), "↺ 恢復", "選已抽除的頁：按鈕是恢復")
    app.toggle_exclude()
    app.update()
    eq(u.results(), ["無法登錄"] * 3, "一起恢復")
    u.close()


u.run(lambda u: u.start(True, r1))
finish()
