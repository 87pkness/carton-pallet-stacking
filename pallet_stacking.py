#!/usr/bin/env python3
"""紙箱棧板堆疊計算工具 / Carton pallet stacking calculator.

Computes a pallet loading pattern for rectangular cartons, reports packing
statistics, and draws an odd/even interlocking layer diagram.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Iterable, Sequence

# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Box:
    """A rectangle on the pallet plane, origin at the layout's bottom-left."""

    x: int
    y: int
    w: int
    h: int

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def top(self) -> int:
        return self.y + self.h


@dataclass
class LayerLayout:
    boxes: list[Box]
    name: str

    @property
    def count(self) -> int:
        return len(self.boxes)

    @property
    def width(self) -> int:
        if not self.boxes:
            return 0
        return max(b.right for b in self.boxes) - min(b.x for b in self.boxes)

    @property
    def height(self) -> int:
        if not self.boxes:
            return 0
        return max(b.top for b in self.boxes) - min(b.y for b in self.boxes)

    def normalized(self) -> "LayerLayout":
        """Shift the packing so its bounding box starts at (0, 0)."""
        if not self.boxes:
            return self
        dx = min(b.x for b in self.boxes)
        dy = min(b.y for b in self.boxes)
        if dx == 0 and dy == 0:
            return self
        return LayerLayout(
            [Box(b.x - dx, b.y - dy, b.w, b.h) for b in self.boxes],
            self.name,
        )


@dataclass
class PackResult:
    carton_l: int
    carton_w: int
    carton_h: int
    pallet_w: int
    pallet_h: int
    max_height: int
    odd: LayerLayout
    even: LayerLayout
    layers: int
    stack_w: int
    stack_h: int
    stack_height: int
    overhang_x: int
    overhang_y: int
    margin_x: int
    margin_y: int
    utilisation: float

    @property
    def boxes_per_layer(self) -> int:
        return self.odd.count

    @property
    def total_boxes(self) -> int:
        # Alternate odd/even; if the last layer is odd-numbered it uses `odd`.
        if self.layers == 0:
            return 0
        n_odd = (self.layers + 1) // 2
        n_even = self.layers // 2
        return n_odd * self.odd.count + n_even * self.even.count


# ---------------------------------------------------------------------------
# Layout search
# ---------------------------------------------------------------------------


def _grid(box_w: int, box_h: int, pallet_w: int, pallet_h: int) -> list[Box]:
    nx, ny = pallet_w // box_w, pallet_h // box_h
    return [
        Box(i * box_w, j * box_h, box_w, box_h)
        for j in range(ny)
        for i in range(nx)
    ]


def _two_block_split_x(a: int, b: int, pallet_w: int, pallet_h: int) -> list[Box]:
    """Left columns of (a × b), remaining width filled with (b × a)."""
    best: list[Box] = []
    if a <= 0 or b <= 0:
        return best
    for k in range(0, pallet_w // a + 1):
        left_w = k * a
        rem = pallet_w - left_w
        left = [
            Box(i * a, j * b, a, b)
            for i in range(k)
            for j in range(pallet_h // b)
        ]
        right = [
            Box(left_w + i * b, j * a, b, a)
            for i in range(rem // b)
            for j in range(pallet_h // a)
        ]
        cand = left + right
        if len(cand) > len(best):
            best = cand
    return best


def _two_block_split_y(a: int, b: int, pallet_w: int, pallet_h: int) -> list[Box]:
    """Bottom rows of (a × b), remaining height filled with (b × a)."""
    best: list[Box] = []
    if a <= 0 or b <= 0:
        return best
    for r in range(0, pallet_h // b + 1):
        bot_h = r * b
        rem = pallet_h - bot_h
        bottom = [
            Box(i * a, j * b, a, b)
            for i in range(pallet_w // a)
            for j in range(r)
        ]
        top = [
            Box(i * b, bot_h + j * a, b, a)
            for i in range(pallet_w // b)
            for j in range(rem // a)
        ]
        cand = bottom + top
        if len(cand) > len(best):
            best = cand
    return best


def _rotate_90_cw(layout: LayerLayout) -> LayerLayout:
    """Rotate 90° clockwise and shift back to (0, 0)."""
    if not layout.boxes:
        return LayerLayout([], layout.name)
    # (x, y, w, h) -> (y, W - x - w, h, w) with W = max right edge
    width = max(b.right for b in layout.boxes)
    boxes = [Box(b.y, width - b.right, b.h, b.w) for b in layout.boxes]
    return LayerLayout(boxes, layout.name).normalized()


def _rotate_180(layout: LayerLayout) -> LayerLayout:
    if not layout.boxes:
        return LayerLayout([], layout.name)
    width = max(b.right for b in layout.boxes)
    height = max(b.top for b in layout.boxes)
    boxes = [Box(width - b.right, height - b.top, b.w, b.h) for b in layout.boxes]
    return LayerLayout(boxes, layout.name).normalized()


def _fits(layout: LayerLayout, pallet_w: int, pallet_h: int) -> bool:
    return layout.width <= pallet_w and layout.height <= pallet_h


def _footprint_area(layout: LayerLayout) -> int:
    return layout.width * layout.height


def _score(layout: LayerLayout, pallet_w: int, pallet_h: int) -> tuple:
    """Higher is better: more boxes, then tighter footprint, then more margin."""
    if not layout.boxes or not _fits(layout, pallet_w, pallet_h):
        return (0, 0, 0)
    margin = (pallet_w - layout.width) + (pallet_h - layout.height)
    # Prefer a smaller bounding box for the same count (less wasted rectangle).
    return (layout.count, -_footprint_area(layout), margin)


def _candidates(a: int, b: int, pallet_w: int, pallet_h: int) -> Iterable[LayerLayout]:
    """Generate simple block patterns, both orientations, and 2-block mixes."""
    yield LayerLayout(_grid(a, b, pallet_w, pallet_h), "單向齊排（長邊沿 X）")
    yield LayerLayout(_grid(b, a, pallet_w, pallet_h), "單向齊排（長邊沿 Y）")

    splits = (
        (_two_block_split_x, a, b, "雙區塊（左右分割，左為 {0}×{1}）"),
        (_two_block_split_x, b, a, "雙區塊（左右分割，左為 {0}×{1}）"),
        (_two_block_split_y, a, b, "雙區塊（上下分割，下為 {0}×{1}）"),
        (_two_block_split_y, b, a, "雙區塊（上下分割，下為 {0}×{1}）"),
    )
    for fn, w, h, label in splits:
        boxes = fn(w, h, pallet_w, pallet_h)
        yield LayerLayout(boxes, label.format(w, h))


def _interlock(odd: LayerLayout, pallet_w: int, pallet_h: int) -> LayerLayout:
    """Even layer: prefer a 90° turn when it still fits, otherwise 180°."""
    rotated90 = _rotate_90_cw(odd)
    if _fits(rotated90, pallet_w, pallet_h):
        rotated90.name = "交錯層（旋轉 90°）"
        return rotated90
    rotated180 = _rotate_180(odd)
    rotated180.name = "交錯層（旋轉 180°）"
    return rotated180


def pack(
    carton_l: int,
    carton_w: int,
    carton_h: int,
    pallet_w: int,
    pallet_h: int,
    max_height: int,
) -> PackResult:
    if min(carton_l, carton_w, carton_h, pallet_w, pallet_h, max_height) <= 0:
        raise ValueError("所有尺寸與最大堆高都必須為正整數。")

    best: LayerLayout | None = None
    best_score = (-1, 0, 0)
    for cand in _candidates(carton_l, carton_w, pallet_w, pallet_h):
        cand = cand.normalized()
        score = _score(cand, pallet_w, pallet_h)
        if score > best_score:
            best = cand
            best_score = score

    if best is None or best.count == 0:
        raise ValueError(
            f"紙箱底面 {carton_l}×{carton_w} mm 無法放入棧板 {pallet_w}×{pallet_h} mm。"
        )

    even = _interlock(best, pallet_w, pallet_h)
    layers = max_height // carton_h
    stack_w = max(best.width, even.width)
    stack_h = max(best.height, even.height)
    stack_height = layers * carton_h
    overhang_x = max(0, stack_w - pallet_w)
    overhang_y = max(0, stack_h - pallet_h)
    margin_x = max(0, pallet_w - stack_w)
    margin_y = max(0, pallet_h - stack_h)
    utilisation = (best.count * carton_l * carton_w) / (pallet_w * pallet_h) * 100

    return PackResult(
        carton_l=carton_l,
        carton_w=carton_w,
        carton_h=carton_h,
        pallet_w=pallet_w,
        pallet_h=pallet_h,
        max_height=max_height,
        odd=best,
        even=even,
        layers=layers,
        stack_w=stack_w,
        stack_h=stack_h,
        stack_height=stack_height,
        overhang_x=overhang_x,
        overhang_y=overhang_y,
        margin_x=margin_x,
        margin_y=margin_y,
        utilisation=utilisation,
    )


# ---------------------------------------------------------------------------
# Reporting and drawing
# ---------------------------------------------------------------------------


def setup_chinese_font() -> str | None:
    """Use Noto Sans CJK TC when present; otherwise try common CJK fallbacks."""
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    candidates = (
        "Noto Sans CJK TC",
        "Noto Sans CJK SC",
        "Noto Sans CJK JP",
        "Noto Sans CJK HK",
        "Noto Serif CJK TC",
        "Noto Serif CJK SC",
        "Source Han Sans TW",
        "Source Han Sans TC",
        "WenQuanYi Zen Hei",
        "Microsoft JhengHei",
        "PingFang TC",
        "Heiti TC",
        "SimHei",
        "Arial Unicode MS",
    )
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in available:
            plt.rcParams["font.family"] = name
            plt.rcParams["axes.unicode_minus"] = False
            return name
    plt.rcParams["axes.unicode_minus"] = False
    return None


def format_report(result: PackResult) -> str:
    r = result
    if r.overhang_x or r.overhang_y:
        overhang = (
            f"有伸出（寬邊超出 {r.overhang_x} mm，長邊超出 {r.overhang_y} mm）"
        )
    else:
        overhang = (
            f"未伸出（寬向兩側各留 {r.margin_x / 2:g} mm，"
            f"長向兩側各留 {r.margin_y / 2:g} mm）"
        )

    lines = [
        f"紙箱：{r.carton_l} × {r.carton_w} × {r.carton_h} mm",
        f"棧板：{r.pallet_w} × {r.pallet_h} mm",
        f"最大堆高：{r.max_height} mm（不含棧板）",
        "",
        f"建議堆法：{r.odd.name}",
        f"交錯層：{r.even.name}",
        f"每層箱數：{r.boxes_per_layer}",
        f"層數：{r.layers}",
        f"總箱數：{r.total_boxes}",
        f"堆疊平面：{r.stack_w} × {r.stack_h} mm",
        f"堆高：{r.stack_height} mm（不含棧板）",
        f"伸出檢查：{overhang}",
        f"棧板面積利用率：{r.utilisation:.1f}%",
    ]
    if r.layers == 0:
        lines.append("注意：紙箱高度已超過最大堆高，層數為 0。")
    return "\n".join(lines)


def draw_diagram(result: PackResult, output: str, dpi: int = 130) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    setup_chinese_font()

    pallet_edge = "#41648a"
    dim_color = "#5b9bd5"
    pw, ph = result.pallet_w, result.pallet_h

    def panel(ax, layout: LayerLayout, title: str) -> None:
        boxes = layout.boxes
        sw, sh = layout.width, layout.height
        ox, oy = (pw - sw) / 2, (ph - sh) / 2
        ax.add_patch(Rectangle((0, 0), pw, ph, fill=False, ec=pallet_edge, lw=2.5))
        for box in boxes:
            ax.add_patch(
                Rectangle(
                    (ox + box.x, oy + box.y),
                    box.w,
                    box.h,
                    fill=False,
                    ec=pallet_edge,
                    lw=3,
                )
            )
            ax.text(
                ox + box.x + box.w / 2,
                oy + box.y + box.h / 2,
                f"{box.w}×{box.h}",
                ha="center",
                va="center",
                fontsize=10,
                color="#555555",
            )
        ax.text(pw / 2, ph + 40, f"{pw} mm", ha="center", fontsize=13)
        ax.text(-60, ph / 2, f"{ph} mm", ha="right", va="center", fontsize=13)
        if sw > 0:
            ax.annotate(
                "",
                xy=(ox, -60),
                xytext=(ox + sw, -60),
                arrowprops=dict(arrowstyle="<|-|>", color=dim_color, lw=2.5),
            )
            ax.text(ox + sw / 2, -120, f"{sw}", ha="center", va="top", fontsize=13)
        if sh > 0:
            ax.annotate(
                "",
                xy=(pw + 60, oy),
                xytext=(pw + 60, oy + sh),
                arrowprops=dict(arrowstyle="<|-|>", color=dim_color, lw=2.5),
            )
            ax.text(pw + 90, oy + sh / 2, f"{sh}", va="center", fontsize=13)
        ax.set_title(title, fontsize=15, pad=28)
        ax.set_xlim(-200, pw + 220)
        ax.set_ylim(-220, ph + 120)
        ax.set_aspect("equal")
        ax.axis("off")

    odd_title = f"奇數層（每層 {result.odd.count} 箱）"
    even_title = f"偶數層（每層 {result.even.count} 箱，轉向交錯）"
    fig, axs = plt.subplots(1, 2, figsize=(14, 7.2))
    panel(axs[0], result.odd, odd_title)
    panel(axs[1], result.even, even_title)
    fig.suptitle(
        (
            f"紙箱 {result.carton_l}×{result.carton_w}×{result.carton_h} mm ／ "
            f"棧板 {result.pallet_w}×{result.pallet_h} mm ／ "
            f"{result.layers} 層共 {result.total_boxes} 箱，"
            f"堆高 {result.stack_height} mm（不含棧板）"
        ),
        fontsize=13,
        y=0.03,
    )
    plt.tight_layout()
    fig.savefig(output, dpi=dpi)
    plt.close(fig)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="計算紙箱在棧板上的堆疊方式，並輸出示意圖。",
    )
    parser.add_argument(
        "--box",
        nargs=3,
        type=int,
        metavar=("L", "W", "H"),
        required=True,
        help="紙箱長、寬、高（mm）。第三個數字作為堆疊高度。",
    )
    parser.add_argument(
        "--pallet",
        nargs=2,
        type=int,
        metavar=("W", "H"),
        required=True,
        help="棧板平面尺寸（mm）。",
    )
    parser.add_argument(
        "--max-height",
        type=int,
        required=True,
        help="最大堆高（mm，不含棧板本身）。",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="輸出 PNG 路徑。預設為 pallet_<L>x<W>x<H>.png。",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=130,
        help="圖檔解析度（預設 130）。",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    l, w, h = args.box
    pw, ph = args.pallet
    try:
        result = pack(l, w, h, pw, ph, args.max_height)
    except ValueError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1

    output = args.output or f"pallet_{l}x{w}x{h}.png"
    draw_diagram(result, output, dpi=args.dpi)
    print(format_report(result))
    print(f"示意圖：{output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
