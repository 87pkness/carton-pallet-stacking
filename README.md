# 紙箱棧板堆疊計算工具

給定紙箱長寬高與棧板平面尺寸，計算可行的棧板堆法：比較單向齊排與雙區塊混合擺放，並將奇偶層轉向交錯，讓上下層接縫錯開。程式會回報每層箱數、層數、總箱數、堆疊平面、伸出檢查與棧板面積利用率，並輸出類似工廠現場討論用的示意圖。

這個小工具來自紙箱製造現場常見的堆棧需求，目前是命令列程式，不含任何訂單或客戶資料。

## 使用方式

需要 Python 3.9 以上，並安裝相依套件：

```bash
pip install -r requirements.txt
python pallet_stacking.py --box 723 319 357 --pallet 1200 1100 --max-height 2200
```

參數說明：

| 參數 | 意義 |
| --- | --- |
| `--box L W H` | 紙箱長、寬、高（mm）。第三個數字作為堆疊高度。 |
| `--pallet W H` | 棧板平面尺寸（mm）。 |
| `--max-height N` | 最大堆高（mm，不含棧板本身）。 |
| `--output PATH` | 可選，輸出 PNG 路徑。預設為 `pallet_<L>x<W>x<H>.png`。 |

`--box 723 319 357` 在常見的 1200×1100 mm 棧板上，會得到每層 4 箱、6 層共 24 箱、堆高 2142 mm（不含棧板）的交錯堆法。

## 範例輸出

![723×319×357 mm 紙箱在 1200×1100 mm 棧板上的奇偶層示意圖](examples/pallet_723x319x357.png)

上圖左側為奇數層、右側為偶數層（轉向交錯）。圖上標有棧板尺寸、堆疊平面，以及每箱底面尺寸。

## 計算方式摘要

- **單向齊排**：紙箱底面以長邊沿 X 或沿 Y 排滿。
- **雙區塊混合**：將棧板左右或上下分成兩區，一區用一種朝向、另一區用轉向後的朝向，盡量多放。
- **交錯層**：在奇數層最佳解的基礎上，優先將整層旋轉 90°（放得下才用），否則旋轉 180°，減少上下層直通接縫。
- **層數**：`最大堆高 ÷ 紙箱高度`（向下取整），堆高不含棧板厚度。
- **伸出檢查**：堆疊平面若大於棧板，會標出超出量；否則回報四面留白。
- **利用率**：每層紙箱底面積加總 ÷ 棧板面積。

圖中的中文標籤會優先使用 *Noto Sans CJK TC*，系統沒有這個字型時會改用其他常見 CJK 字型。

## 後續規劃

- 做成簡單的網頁介面，方便在現場直接輸入尺寸、下載示意圖。
- 接上 Grok API，從訂單或詢價文字中讀取紙箱規格再計算堆法。
- 支援混裝不同尺寸、預留捆帶與防滑空間，以及輸出堆棧說明單。

---

# Carton pallet stacking calculator

A small command-line tool that finds a practical loading pattern for rectangular cartons on a pallet. It compares simple block layouts and two-block mixed orientations, then alternates odd and even layers so seams do not line up. It prints boxes per layer, layers, total boxes, stack size, an overhang check, and pallet area utilisation, and it saves a PNG diagram.

```bash
pip install -r requirements.txt
python pallet_stacking.py --box 723 319 357 --pallet 1200 1100 --max-height 2200
```

See the sample diagram under [`examples/`](examples/pallet_723x319x357.png). Planned follow-ups include a web UI and using the Grok API to read carton sizes from order text.

MIT License. Copyright 2026 87pkness.
