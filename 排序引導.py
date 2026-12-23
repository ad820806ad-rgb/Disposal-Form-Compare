"""紙本排序引導：把照掃描順序疊好的需求單，照殘值處理清冊的順序排好（分堆發牌法，程式一張一張告訴你放第幾堆）。

做法（基數排序）：每張紙要排到的位置 r（0 起算）用 k 進位表示，從個位數開始，一輪看一位：
整疊從最上面一張一張拿，放到「第 d 堆」最上面（正面朝上）；發完一輪照指定順序把堆疊起來，再發下一輪。
每一輪發牌都會讓同一堆裡的順序上下顛倒，所以每輪疊起來的順序（第 1 堆在上或第 k 堆在上）由程式算好，
最後一輪疊完，由上到下就是清冊順序。k 堆、N 張要發的輪數是 N 用 k 進位的位數（k² ≥ N 就兩輪）。

只有少數幾張位置不對時，不用整疊重發：把那幾張抽出來、插回正確的位置就好（make_moves）。
"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from itertools import product


@dataclass
class Pass:
    deal: list        # 這一輪由上往下拿到的每一張：(sheet, 堆號 0 起算)
    top_first: bool   # 疊起來時：True＝第 1 堆在最上面；False＝第 k 堆在最上面


def n_passes(n: int, k: int) -> int:
    p, cap = 1, k
    while cap < n:
        p, cap = p + 1, cap * k
    return p


def _simulate(stack, pos, k, passes, orders):
    plan = []
    for p in range(passes):
        piles = [[] for _ in range(k)]
        deal = []
        for s in stack:
            d = (pos[s] // k ** p) % k
            piles[d].append(s)  # 放到那一堆最上面
            deal.append((s, d))
        idx = range(k) if orders[p] else range(k - 1, -1, -1)
        stack = [s for j in idx for s in reversed(piles[j])]  # 每一堆由上到下＝發的相反順序
        plan.append(Pass(deal, orders[p]))
    return plan, stack


def make_plan(stack: list, target: list, k: int):
    """stack：現在由上到下的紙（任意可比較的識別碼）；target：排好之後由上到下的順序（同一組紙）。
    回傳 [Pass, …]；照著做完由上到下就是 target。"""
    if sorted(map(str, stack)) != sorted(map(str, target)):
        raise ValueError("stack 和 target 不是同一組紙")
    k = max(2, int(k))
    pos = {s: i for i, s in enumerate(target)}
    passes = n_passes(len(stack), k)
    for orders in product((True, False), repeat=passes):  # 每輪疊法上下兩種，挑會排對的（最後一輪固定第 1 堆在上比較好記）
        plan, final = _simulate(list(stack), pos, k, passes, orders)
        if final == list(target):
            return plan
    raise AssertionError("排不出來")  # 理論上不會發生（測試涵蓋）


MAX_PILES = 16   # 桌上最多擺得下的堆數
INSERT_COST = 3  # 「抽出」「插回」都要在整疊裡找位置，比發一張慢：一次當成發 3 張來比


def suggest_piles(n: int) -> int:
    """建議幾堆：輪數最少（最少兩輪，最多 16 堆）的最少堆數。100 張 → 10 堆 2 輪；250 張 → 16 堆 2 輪；300 張 → 7 堆 3 輪。"""
    rounds = max(2, n_passes(n, MAX_PILES))
    return next(k for k in range(2, MAX_PILES + 1) if n_passes(n, k) <= rounds)


def misplaced(stack: list, target: list) -> set:
    """最少要動哪幾張，其他的留在原位就已經照順序（留下的＝最長遞增子序列）。"""
    pos = {s: i for i, s in enumerate(target)}
    tails, ends, prev = [], [], {}  # tails[L]：長度 L+1 的遞增子序列最小的結尾位置；ends[L]：那張紙
    for s in stack:
        i = bisect_left(tails, pos[s])
        prev[s] = ends[i - 1] if i else None
        tails[i:i + 1], ends[i:i + 1] = [pos[s]], [s]
    keep, s = set(), ends[-1] if ends else None
    while s is not None:
        keep.add(s)
        s = prev[s]
    return set(stack) - keep


@dataclass
class Move:
    sheet: object    # 要抽出的紙
    at: int          # 抽出前從上面數第幾張（1 起算）
    under: object    # 插到這張的下面；None＝放到整疊最上面
    under_at: int    # 抽出之後，那張從上面數第幾張（under 是 None 時為 0）


def make_moves(stack: list, target: list) -> list:
    """「抽出再插回」：只動位置不對的紙，回傳 [Move, …]；一張一張照做完，由上到下就是 target。
    照排好後的順序處理，要插到下面的那張（target 的前一張）這時一定已經在正確的位置，插的位置一路往下。"""
    now, out, bad = list(stack), [], misplaced(stack, target)
    for i, s in enumerate(target):
        if s not in bad:
            continue
        at = now.index(s)
        now.pop(at)
        under = target[i - 1] if i else None
        j = now.index(under) + 1 if i else 0
        now.insert(j, s)
        out.append(Move(s, at + 1, under, j))
    return out


def insert_is_faster(n_bad: int, n: int, k: int) -> bool:
    """「抽出再插回」（每張抽、插各一次）比分 k 堆發牌快嗎？"""
    return 2 * n_bad * INSERT_COST <= n * n_passes(n, k)
