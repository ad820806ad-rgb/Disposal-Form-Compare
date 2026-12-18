"""財產／物品標籤（Word）：A4 一頁 27 張（3 欄 × 9 列），和「產生文件（清冊、移動單、標籤）」程式的標籤相同。

每張標籤：
     臺北市政府消防局
     財產:3140101-03-0000186
     名稱:（最多 16 字）
     購置:106/09/01 可報廢:114/09/01
     廠牌:（廠牌＋型式規格，最多 16 字）
     保管單位:…

紙張：
- 專用標籤紙：上邊界 18 mm、列高 30 mm、字 8 pt、不印格線（標籤紙已經裁好）
- 白紙：上邊界 17 mm、列高 29.8 mm、字 9 pt、印格線（印出來自己剪）
"""
from __future__ import annotations

from dataclasses import dataclass

ORG = "臺北市政府消防局"
PAPERS = ("專用標籤紙", "白紙")
PER_PAGE, COLS, ROWS = 27, 3, 9
FONT = "標楷體"
NOTICE = "本程式製作的標籤提供同仁平時自行剪貼黏於財產及物品使用，以便利於隨時更新及維護保管財產及物品"


@dataclass
class Label:
    kind: str        # 財產／物品
    code: str        # 編號
    sub: str         # 分號
    name: str = ""
    brand: str = ""
    model: str = ""
    bought: str = ""     # 購置日期
    scrap_ok: str = ""   # 可報廢日期
    unit: str = ""       # 保管單位
    keeper: str = ""     # 保管人

    def text(self) -> str:
        sub = str(self.sub or "").strip()
        desc = f"{self.brand or ''}{self.model or ''}"
        return (f" {ORG}\n {self.kind}:{self.code}-{sub.zfill(7)}\n 名稱:{(self.name or '')[:16]}\n"
                f" 購置:{self.bought or ''} 可報廢:{self.scrap_ok or ''}\n 廠牌:{desc[:16]}\n 保管單位:{self.unit or ''}")


def from_register_item(it) -> Label:
    """報廢比對.RegisterItem → Label。"""
    v = it.values
    return Label(it.kind, v.get("編號", ""), v.get("分號", ""), v.get("名稱", ""), v.get("廠牌", ""), v.get("型式", ""),
                 v.get("購置日期", ""), v.get("可報廢日期", ""), v.get("保管單位", ""), v.get("保管人", ""))


def build(labels: list[Label], paper: str = "專用標籤紙"):
    """產生 Word 文件（python-docx Document）。"""
    from docx import Document
    from docx.enum.table import WD_ALIGN_VERTICAL
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt

    plain = paper == "白紙"
    doc = Document()
    pages = max(1, (len(labels) + PER_PAGE - 1) // PER_PAGE)
    for page in range(pages):
        if page:
            doc.add_page_break()
        sec = doc.sections[-1]
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.top_margin = Mm(17 if plain else 18)
        sec.left_margin, sec.bottom_margin = Mm(3), Mm(0)
        table = doc.add_table(rows=ROWS, cols=COLS, **({"style": "Table Grid"} if plain else {}))
        table.autofit = False
        table.allow_autofit = False
        for row in table.rows:
            row.height = Mm(29.8 if plain else 30)
        for i in range(PER_PAGE):
            cell = table.cell(i // COLS, i % COLS)
            cell.width = Mm(70)
            para = cell.paragraphs[0]
            para.alignment = WD_ALIGN_PARAGRAPH.LEFT
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            k = page * PER_PAGE + i
            if k < len(labels):
                run = para.add_run(labels[k].text())
                run.font.size = Pt(9 if plain else 8)
                run.font.name = FONT
                run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
            else:
                para.add_run(" \n \n \n \n \n")  # 空白標籤：保持列高
    return doc


def save(labels: list[Label], path, paper: str = "專用標籤紙"):
    build(labels, paper).save(str(path))
    return path
