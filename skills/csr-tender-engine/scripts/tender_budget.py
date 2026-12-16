#!/usr/bin/env python3
"""Deterministic budget math for CHES tender bids. Standard library only.

Why this exists: the operator's rule is zero tolerance for addition errors. A subtotal or
total is never typed by hand into a proposal. Build the lines here, print the table
from here, and run `assert_stated` against any figure that already appears in a
document before you trust it.

Usage:
    python3 tender_budget.py selftest      # reproduces known bids, flags known errors
    python3 tender_budget.py capacity <children> <effective_minutes> <doctor_min> <optometrist_min> <nurse_min>
        e.g. capacity 1200 300 10 10 5  ->  30 children/day, 40 camp days
    from tender_budget import Budget, rent_vs_buy, daily_capacity, inr
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


def rnd(x) -> int:
    """Round half up to a whole rupee (Python's round() is banker's rounding)."""
    return int(Decimal(str(x)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def inr(n, symbol: bool = True) -> str:
    """Indian digit grouping: 2679795 -> ₹26,79,795."""
    n = rnd(n)
    neg = n < 0
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return ("-" if neg else "") + ("₹" if symbol else "") + s


@dataclass
class Line:
    cat: str            # category letter, e.g. "A"
    name: str           # "Cost Component & Activity"
    ground: str         # "Unit Description & Ground Reality"
    qty: float          # "Scope / Qty"
    unit: str           # "camp days", "months", "lump sum"
    rate: int           # "Unit Rate (₹)"
    source: str = ""    # where the rate came from (quote / earlier bid / listing / estimate)

    @property
    def total(self) -> int:
        return rnd(self.qty * self.rate)


class MismatchError(AssertionError):
    pass


class Budget:
    """A bid budget. Categories hold lines; percentage lines sit on direct cost."""

    def __init__(self, title: str, categories: dict[str, str]):
        self.title = title
        self.categories = dict(categories)
        self.lines: list[Line] = []
        self.pct_lines: list[tuple[str, float]] = []   # (label, percent of direct)
        self.gst_pct: float = 0.0

    # ---- building -------------------------------------------------------
    def add(self, cat, name, ground, qty, unit, rate, source="") -> Line:
        if cat not in self.categories:
            raise KeyError(f"unknown category {cat!r}")
        line = Line(cat, name, ground, qty, unit, int(rate), source)
        self.lines.append(line)
        return line

    def zero(self, cat, name, why, qty=1, unit="lump sum") -> Line:
        """Keep an optimised-away item as a Rs 0 row with the reason (never delete it)."""
        return self.add(cat, name, why, qty, unit, 0, "optimised to zero")

    def pct(self, label: str, percent: float) -> None:
        self.pct_lines.append((label, percent))

    def gst(self, percent: float = 18.0) -> None:
        self.gst_pct = percent

    # ---- totals ---------------------------------------------------------
    def subtotal(self, cat: str) -> int:
        return sum(l.total for l in self.lines if l.cat == cat)

    @property
    def direct(self) -> int:
        return sum(l.total for l in self.lines)

    def pct_amount(self, percent: float) -> int:
        return rnd(self.direct * percent / 100)

    @property
    def total_excl_gst(self) -> int:
        return self.direct + sum(self.pct_amount(p) for _, p in self.pct_lines)

    @property
    def gst_amount(self) -> int:
        return rnd(self.total_excl_gst * self.gst_pct / 100)

    @property
    def grand_total(self) -> int:
        return self.total_excl_gst + self.gst_amount

    # ---- cash flow ------------------------------------------------------
    def milestones(self, split=(35, 35, 20, 10), base: str = "excl") -> list[int]:
        """Split the contract value. The last milestone absorbs rounding so the sum is exact."""
        if sum(split) != 100:
            raise ValueError("milestone split must sum to 100")
        total = self.total_excl_gst if base == "excl" else self.grand_total
        parts = [rnd(total * s / 100) for s in split[:-1]]
        parts.append(total - sum(parts))
        return parts

    def day1_check(self, outflows: dict[str, int], advance_pct: float = 35, base: str = "excl") -> dict:
        """Cash-flow fortress test: the Day-1 advance must exceed months 1-2 committed outflow."""
        total = self.total_excl_gst if base == "excl" else self.grand_total
        advance = rnd(total * advance_pct / 100)
        out = sum(outflows.values())
        return {"advance": advance, "outflow": out, "cushion": advance - out, "ok": advance > out}

    # ---- audit ----------------------------------------------------------
    def assert_stated(self, **stated: int) -> None:
        """Compare figures already written in a document to the computed ones.

        Keys: total, direct, grand, or sub_<CATEGORY> (e.g. sub_B). Raises MismatchError listing every gap.
        """
        computed = {"total": self.total_excl_gst, "direct": self.direct, "grand": self.grand_total}
        for cat in self.categories:
            computed[f"sub_{cat}"] = self.subtotal(cat)
        bad = []
        for key, value in stated.items():
            if key not in computed:
                raise KeyError(key)
            if computed[key] != value:
                bad.append(f"{key}: document says {inr(value)}, lines add to {inr(computed[key])} "
                           f"(gap {inr(computed[key] - value)})")
        if bad:
            raise MismatchError("; ".join(bad))

    # ---- output ---------------------------------------------------------
    def table_md(self) -> str:
        """the operator's Golden Commercial Table: six columns, Rs 0 rows kept."""
        out = ["| S.No. | Cost Component & Activity | Unit Description & Ground Reality | Scope / Qty | Unit Rate (₹) | Total Value (₹) |",
               "|:---:|:---|:---|:---:|:---:|:---:|"]
        n = 0
        for cat, label in self.categories.items():
            rows = [l for l in self.lines if l.cat == cat]
            if not rows:
                continue
            out.append(f"| **{cat}.** | **{label}** | | | | |")
            for l in rows:
                n += 1
                qty = f"{l.qty:g} {l.unit}"
                out.append(f"| {n}. | {l.name} | {l.ground} | {qty} | {inr(l.rate)} | {inr(l.total)} |")
            out.append(f"| | **SUBTOTAL {cat}** | | | | **{inr(self.subtotal(cat))}** |")
        out.append(f"| | **TOTAL DIRECT FIELD OUTLAY** | | | | **{inr(self.direct)}** |")
        for label, p in self.pct_lines:
            n += 1
            out.append(f"| {n}. | {label} | Percentage of direct field outlay | {p:g}% | Flat | {inr(self.pct_amount(p))} |")
        out.append(f"| | **TOTAL (EXCLUDING GST)** | | | | **{inr(self.total_excl_gst)}** |")
        if self.gst_pct:
            out.append(f"| | GST @ {self.gst_pct:g}% | | | | {inr(self.gst_amount)} |")
            out.append(f"| | **GRAND TOTAL (INCLUDING GST)** | | | | **{inr(self.grand_total)}** |")
        return "\n".join(out)


# ---- stand-alone helpers --------------------------------------------------
def rent_vs_buy(rent_per_day: int, days: int, buy_price: int, units: int = 1, resale: int = 0,
                deposit: int = 0) -> dict:
    """Asset-equity test. Buy when renting costs at least the purchase net of realistic resale.

    `deposit` is cash locked up (not a cost) but it hurts the Day-1 cushion, so it is reported.
    """
    rent_total = rent_per_day * days * units
    buy_net = buy_price * units - resale
    return {"rent_total": rent_total, "buy_net": buy_net, "deposit_locked": deposit,
            "verdict": "BUY" if rent_total >= buy_net else "RENT",
            "saving_if_buy": rent_total - buy_net}


def daily_capacity(effective_minutes: int, minutes_per_child: dict[str, int]) -> int:
    """Throughput of parallel stations is set by the slowest one. Never import 'N a day' from a draft."""
    slowest = max(minutes_per_child.values())
    return effective_minutes // slowest


def camp_days(children: int, per_day: int) -> int:
    return math.ceil(children / per_day)


def vehicle_days(field_days: int, extra_trip_days: int = 0, spare: int = 0) -> int:
    return field_days + extra_trip_days + spare


# ---- self-test -------------------------------------------------------------
def _selftest() -> int:
    fails = 0

    def check(name, got, want):
        nonlocal fails
        ok = got == want
        fails += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {got!r}" + ("" if ok else f"  (wanted {want!r})"))

    check("inr grouping", inr(1234567), "₹12,34,567")
    check("inr small", inr(950), "₹950")

    # Synthetic example A: four lines plus 7% administration (hand check: 100,000 + 20,000 + 180,000 + 50,000 = 350,000; 7% = 24,500)
    ba = Budget("Example A", {"A": "Direct operations"})
    for name, q, r in [("Screening", 1000, 100), ("Kits", 10, 2000), ("Coordinator", 6, 30000), ("Van", 20, 2500)]:
        ba.add("A", name, "", q, "units", r)
    ba.pct("Administration, CA audit, utilisation certificate", 7)
    check("Example A direct", ba.direct, 350000)
    check("Example A total", ba.total_excl_gst, 374500)

    # Synthetic example B: category lumps + 8% + 5% (hand check: 1,600,000 + 128,000 + 80,000 = 1,808,000)
    bb = Budget("Example B", {"A": "Personnel", "B": "Provisions", "C": "Logistics"})
    bb.add("A", "Field personnel", "", 1, "lump", 800000)
    bb.add("B", "Provisions", "", 1, "lump", 500000)
    bb.add("C", "Logistics", "", 1, "lump", 300000)
    bb.pct("Administration, CA audit, utilisation certificate", 8)
    bb.pct("Risk buffer", 5)
    check("Example B total", bb.total_excl_gst, 1808000)
    check("Example B milestones", bb.milestones(), [632800, 632800, 361600, 180800])
    d1 = bb.day1_check({"months 1-2": 400000})
    check("Example B day-1 cushion", d1["cushion"], 232800)

    # A stated category subtotal that does not match its lines is caught (hand check: 100 x (800+800+800+300) = 270,000 against a stated 250,000)
    bc = Budget("Example C", {"B": "Rallies"})
    bc.add("B", "Vehicle hire", "", 100, "days", 800)
    bc.add("B", "Driver", "", 100, "days", 800)
    bc.add("B", "Announcer", "", 100, "days", 800)
    bc.zero("B", "Crew food", "Crew eat at home")
    bc.add("B", "Fuel", "", 100, "days", 300)
    try:
        bc.assert_stated(sub_B=250000)
        check("category mismatch detected", "not detected", "detected")
    except MismatchError as e:
        check("category mismatch detected (gap Rs 20,000)", "gap ₹20,000" in str(e), True)

    # Stated subtotal that does not match its lines (synthetic): lines add to 299,440, document says 284,440
    ma = Budget("sum check", {"A": "All rows"})
    for q, r in [(1, 25000), (20, 5500), (1, 15000), (1, 14000), (10, 2200), (1, 25000), (300, 45), (10, 1500),
                 (1, 10000), (1, 20000), (1, 17465), (1, 12475)]:
        ma.add("A", "row", "", q, "units", r)
    try:
        ma.assert_stated(direct=284440)
        check("subtotal mismatch detected", "not detected", "detected")
    except MismatchError as e:
        check("subtotal mismatch detected (gap Rs 15,000)", "gap ₹15,000" in str(e), True)

    # Asset equity (hand check): rent 200/day x 30 days x 10 units = 60,000; buy 9,000 x 10 = 90,000 less 40,000 resale = 50,000; saving 10,000
    rv = rent_vs_buy(200, 30, 9000, units=10, resale=40000, deposit=20000)
    check("rent vs buy", (rv["verdict"], rv["saving_if_buy"]), ("BUY", 10000))

    # Capacity: 300 effective minutes, doctor and optometrist 10 min, nurse 5 min -> 30 a day
    check("capacity", daily_capacity(300, {"nurse": 5, "optom": 10, "doctor": 10}), 30)
    check("camp days for 1200 at 30/day", camp_days(1200, 30), 40)

    print("\nall passed" if not fails else f"\n{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(_selftest())
    if len(sys.argv) > 1 and sys.argv[1] == "capacity":
        children, eff, doc, opt, nurse = map(int, sys.argv[2:7])
        cap = daily_capacity(eff, {"doctor": doc, "optometrist": opt, "nurse": nurse})
        print(f"{cap} children/day -> {camp_days(children, cap)} camp days for {children} children")
        sys.exit(0)
    print(__doc__)
