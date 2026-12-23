"""列印 PDF（殘值處理清冊）：固定用同一組設定，不用再開 PDF 程式一項一項選。

設定：全部頁面、1 份、彩色、A4 橫向、雙面（翻轉長邊）、只縮小超過紙張的頁面（其他照實際大小、置中）、
連同 PDF 上的標註（螢光筆、註解、圖章）一起印。
做法：PyMuPDF 把每一頁轉成圖（含標註），用 Windows 內建的列印功能（GDI）送到印表機，不需要另外安裝程式。
"""
from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image

SETTINGS = "全部頁面、1 份、彩色、A4 橫向、雙面（翻轉長邊）、縮小超過大小的頁面、文件和標註"
MAX_DPI = 300  # 印表機解析度再高也只轉到 300 DPI（表格文字夠清楚，檔案不會太大）

# DEVMODE（印表機設定）用到的常數
DM_ORIENTATION, DM_PAPERSIZE, DM_COPIES, DM_COLOR, DM_DUPLEX = 0x1, 0x2, 0x100, 0x800, 0x1000
DMORIENT_LANDSCAPE, DMPAPER_A4, DMCOLOR_COLOR = 2, 9, 2
DMDUP_VERTICAL = 2  # 雙面、翻轉長邊（依紙張的長邊，和橫向直向無關）
DC_DUPLEX, DC_COLORDEVICE = 7, 32
ERROR_CANCELLED = 1223


class PrintError(RuntimeError):
    pass


class DEVMODE(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", ctypes.c_uint16), ("dmDriverVersion", ctypes.c_uint16),
        ("dmSize", ctypes.c_uint16), ("dmDriverExtra", ctypes.c_uint16), ("dmFields", ctypes.c_uint32),
        ("dmOrientation", ctypes.c_int16), ("dmPaperSize", ctypes.c_int16), ("dmPaperLength", ctypes.c_int16),
        ("dmPaperWidth", ctypes.c_int16), ("dmScale", ctypes.c_int16), ("dmCopies", ctypes.c_int16),
        ("dmDefaultSource", ctypes.c_int16), ("dmPrintQuality", ctypes.c_int16), ("dmColor", ctypes.c_int16),
        ("dmDuplex", ctypes.c_int16), ("dmYResolution", ctypes.c_int16), ("dmTTOption", ctypes.c_int16),
        ("dmCollate", ctypes.c_int16), ("dmFormName", ctypes.c_wchar * 32), ("dmLogPixels", ctypes.c_uint16),
        ("dmBitsPerPel", ctypes.c_uint32), ("dmPelsWidth", ctypes.c_uint32), ("dmPelsHeight", ctypes.c_uint32),
        ("dmDisplayFlags", ctypes.c_uint32), ("dmDisplayFrequency", ctypes.c_uint32), ("dmICMMethod", ctypes.c_uint32),
        ("dmICMIntent", ctypes.c_uint32), ("dmMediaType", ctypes.c_uint32), ("dmDitherType", ctypes.c_uint32),
        ("dmReserved1", ctypes.c_uint32), ("dmReserved2", ctypes.c_uint32), ("dmPanningWidth", ctypes.c_uint32),
        ("dmPanningHeight", ctypes.c_uint32)]


class _DOCINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_int), ("lpszDocName", ctypes.c_wchar_p), ("lpszOutput", ctypes.c_wchar_p),
                ("lpszDatatype", ctypes.c_wchar_p), ("fwType", ctypes.c_uint32)]


class _PRINTER_INFO_4(ctypes.Structure):
    _fields_ = [("pPrinterName", ctypes.c_wchar_p), ("pServerName", ctypes.c_wchar_p), ("Attributes", ctypes.c_uint32)]


@dataclass
class Paper:
    """印表機的紙張（單位：點，左上角是可列印範圍的左上角）。"""
    w: int       # 可列印範圍
    h: int
    full_w: int  # 整張紙
    full_h: int
    off_x: int   # 可列印範圍離紙邊多遠
    off_y: int
    dpi_x: int
    dpi_y: int


def apply_settings(dm):
    """把固定的列印設定寫進 DEVMODE。"""
    dm.dmOrientation, dm.dmPaperSize, dm.dmCopies = DMORIENT_LANDSCAPE, DMPAPER_A4, 1
    dm.dmColor, dm.dmDuplex = DMCOLOR_COLOR, DMDUP_VERTICAL
    dm.dmFields |= DM_ORIENTATION | DM_PAPERSIZE | DM_COPIES | DM_COLOR | DM_DUPLEX


def place(width_pt, height_pt, paper: Paper):
    """一頁要印在哪裡：(x0, y0, x1, y1)。實際大小、置中；超過可列印範圍才等比例縮小。"""
    w, h = width_pt / 72 * paper.dpi_x, height_pt / 72 * paper.dpi_y
    s = min(1.0, paper.w / w, paper.h / h)
    w, h = max(1, int(w * s)), max(1, int(h * s))
    x = min(max(0, round((paper.full_w - w) / 2) - paper.off_x), paper.w - w)  # 對紙張置中，但不超出可列印範圍
    y = min(max(0, round((paper.full_h - h) / 2) - paper.off_y), paper.h - h)
    return x, y, x + w, y + h


def render(page, box, paper: Paper):
    """一頁 PDF（含標註）→ 要印的圖。"""
    z = min(1.0, MAX_DPI / max(paper.dpi_x, paper.dpi_y))
    mat = pymupdf.Matrix((box[2] - box[0]) * z / page.rect.width, (box[3] - box[1]) * z / page.rect.height)
    pix = page.get_pixmap(matrix=mat, colorspace=pymupdf.csRGB, alpha=False, annots=True)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def page_count(path) -> int:
    with pymupdf.open(path) as doc:
        return doc.page_count


# ---------------------------------------------------------------- Windows


_api = None


def _win():
    """(winspool, gdi32)；參數型別設好（64 位元的代碼不能當成 int 傳）。"""
    global _api
    if sys.platform != "win32":
        raise PrintError("只有 Windows 可以列印")
    if _api is None:
        c = ctypes
        P, W, D, I, B = c.c_void_p, c.c_wchar_p, c.c_uint32, c.c_int, c.c_int
        spool, gdi = c.WinDLL("winspool.drv", use_last_error=True), c.WinDLL("gdi32", use_last_error=True)
        for lib, name, res, *args in (
                (spool, "EnumPrintersW", B, D, W, D, P, D, P, P), (spool, "GetDefaultPrinterW", B, P, P),
                (spool, "OpenPrinterW", B, W, P, P), (spool, "ClosePrinter", B, P),
                (spool, "DocumentPropertiesW", c.c_long, P, P, W, P, P, D),
                (spool, "DeviceCapabilitiesW", I, W, W, c.c_uint16, P, P),
                (gdi, "CreateDCW", P, W, W, W, P), (gdi, "DeleteDC", B, P), (gdi, "GetDeviceCaps", I, P, I),
                (gdi, "StartDocW", I, P, P), (gdi, "EndDoc", I, P), (gdi, "AbortDoc", I, P),
                (gdi, "StartPage", I, P), (gdi, "EndPage", I, P)):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = res, args
        _api = spool, gdi
    return _api


def printers():
    """(印表機名稱清單, 預設印表機或 "")。"""
    spool, _ = _win()
    need, n = ctypes.c_uint32(), ctypes.c_uint32()
    flags = 0x2 | 0x4  # 本機＋連線的網路印表機
    spool.EnumPrintersW(flags, None, 4, None, 0, ctypes.byref(need), ctypes.byref(n))
    names = []
    if need.value:
        buf = ctypes.create_string_buffer(need.value)
        if not spool.EnumPrintersW(flags, None, 4, buf, need.value, ctypes.byref(need), ctypes.byref(n)):
            raise PrintError(f"讀不到印表機清單（{ctypes.FormatError(ctypes.get_last_error())}）")
        names = [i.pPrinterName for i in ctypes.cast(buf, ctypes.POINTER(_PRINTER_INFO_4))[:n.value]]
    size = ctypes.c_uint32(0)
    spool.GetDefaultPrinterW(None, ctypes.byref(size))
    default = ""
    if size.value:
        b = ctypes.create_unicode_buffer(size.value)
        if spool.GetDefaultPrinterW(b, ctypes.byref(size)):
            default = b.value
    return sorted(names), default


def can_duplex(printer) -> bool:
    """這台印表機（驅動程式）有沒有雙面列印。"""
    spool, _ = _win()
    return spool.DeviceCapabilitiesW(printer, None, DC_DUPLEX, None, None) == 1


def _devmode(printer):
    """印表機目前的設定，套上固定的列印設定後給驅動程式檢查過。回傳放 DEVMODE 的緩衝區。"""
    spool, _ = _win()
    h = ctypes.c_void_p()
    if not spool.OpenPrinterW(printer, ctypes.byref(h), None):
        raise PrintError(f"印表機「{printer}」打不開（{ctypes.FormatError(ctypes.get_last_error())}）")
    try:
        size = spool.DocumentPropertiesW(None, h, printer, None, None, 0)
        if size <= 0:
            raise PrintError(f"讀不到印表機「{printer}」的設定")
        buf = ctypes.create_string_buffer(max(size, ctypes.sizeof(DEVMODE)))
        if spool.DocumentPropertiesW(None, h, printer, buf, None, 2) < 0:  # DM_OUT_BUFFER
            raise PrintError(f"讀不到印表機「{printer}」的設定")
        apply_settings(DEVMODE.from_buffer(buf))
        if spool.DocumentPropertiesW(None, h, printer, buf, buf, 2 | 8) < 0:  # ｜DM_IN_BUFFER：驅動程式合併、檢查
            raise PrintError(f"印表機「{printer}」不接受這組列印設定")
        return buf
    finally:
        spool.ClosePrinter(h)


def print_pdf(path, printer, progress=None, stop=None, output=None) -> int:
    """印一份 PDF（一個列印工作）。progress(第幾頁, 共幾頁) 每送出一頁呼叫一次；stop.is_set() 就取消整份。
    output：印到檔案（測試用，例如 Microsoft Print to PDF）。回傳印了幾頁；取消時回傳 0。"""
    from PIL import ImageWin
    _, gdi = _win()
    dm = _devmode(printer)
    with pymupdf.open(path) as doc:
        dc = gdi.CreateDCW("WINSPOOL", printer, None, dm)
        if not dc:
            raise PrintError(f"印表機「{printer}」連不上")
        started = False
        try:
            cap = lambda i: gdi.GetDeviceCaps(dc, i)  # noqa: E731
            paper = Paper(cap(8), cap(10), cap(110), cap(111), cap(112), cap(113), cap(88), cap(90))
            info = _DOCINFO(ctypes.sizeof(_DOCINFO), Path(path).name, str(output) if output else None, None, 0)
            if gdi.StartDocW(dc, ctypes.byref(info)) <= 0:
                err = ctypes.get_last_error()
                if err == ERROR_CANCELLED:  # 例如印到 PDF 時，在存檔視窗按了取消
                    return 0
                raise PrintError(f"印表機「{printer}」不能開始列印（{ctypes.FormatError(err)}）")
            started = True
            for n, page in enumerate(doc, 1):
                if stop is not None and stop.is_set():
                    return 0
                box = place(page.rect.width, page.rect.height, paper)
                im = render(page, box, paper)
                if gdi.StartPage(dc) <= 0:
                    raise PrintError(f"第 {n} 頁送不出去")
                ImageWin.Dib(im).draw(ImageWin.HDC(dc), box)
                if gdi.EndPage(dc) <= 0:
                    raise PrintError(f"第 {n} 頁送不出去")
                if progress:
                    progress(n, doc.page_count)
            if gdi.EndDoc(dc) <= 0:
                raise PrintError("列印工作沒有完成")
            started = False
            return doc.page_count
        finally:
            if started:
                gdi.AbortDoc(dc)
            gdi.DeleteDC(dc)
