"""
FGP-5 計測CSV → Excelレポート自動生成ツール
使い方: python3 fgp5_report.py <CSVファイルパス>
"""

import sys
import csv
import datetime
import statistics
from pathlib import Path
import openpyxl
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side, GradientFill
)
from openpyxl.chart import LineChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.utils import get_column_letter

# ── カラー定義 ──────────────────────────────────
COL_HEADER_BG  = "1E3A5F"   # 濃紺
COL_HEADER_FG  = "FFFFFF"
COL_ROW_ODD    = "F0F4FA"
COL_ROW_EVEN   = "FFFFFF"
COL_ACCENT     = "0070C0"   # 青
COL_GREEN      = "00B050"
COL_RED        = "FF0000"
COL_ORANGE     = "FF8800"
COL_STAT_BG    = "EBF3FB"
COL_TITLE_BG   = "0D1B2A"


def side(color="CCCCCC"):
    return Side(style="thin", color=color)


def full_border(color="CCCCCC"):
    s = side(color)
    return Border(left=s, right=s, top=s, bottom=s)


def load_csv(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for i, row in enumerate(csv.reader(f)):
            if i == 0:
                continue
            try:
                ts  = row[0].strip()
                val = float(row[1].strip())
                rows.append((ts, val))
            except (ValueError, IndexError):
                continue
    return rows


def make_report(csv_path: str):
    data = load_csv(csv_path)
    if not data:
        print("データが読み込めませんでした。")
        return

    values = [v for _, v in data]
    n      = len(values)
    v_max  = max(values)
    v_min  = min(values)
    v_avg  = statistics.mean(values)
    v_std  = statistics.stdev(values)
    v_range = v_max - v_min

    # 計測時間
    try:
        t0 = datetime.datetime.strptime(data[0][0],  "%Y-%m-%d %H:%M:%S.%f")
        t1 = datetime.datetime.strptime(data[-1][0], "%Y-%m-%d %H:%M:%S.%f")
        duration = (t1 - t0).total_seconds()
    except Exception:
        duration = n * 0.1

    out_path = Path(csv_path).with_suffix(".xlsx")
    wb = openpyxl.Workbook()

    # ════════════════════════════════════════
    # シート1：生データ
    # ════════════════════════════════════════
    ws1 = wb.active
    ws1.title = "計測データ"
    ws1.sheet_view.showGridLines = False

    # タイトル行
    ws1.merge_cells("A1:C1")
    c = ws1["A1"]
    c.value = "FGP-5 計測データ"
    c.font  = Font(name="Meiryo", bold=True, size=14, color=COL_HEADER_FG)
    c.fill  = PatternFill("solid", fgColor=COL_TITLE_BG)
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 30

    # サブタイトル
    ws1.merge_cells("A2:C2")
    c = ws1["A2"]
    c.value = f"ファイル: {Path(csv_path).name}　　生成日時: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}"
    c.font  = Font(name="Meiryo", size=9, color="666666")
    c.fill  = PatternFill("solid", fgColor="F5F5F5")
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)

    # ヘッダー
    headers = ["No.", "タイムスタンプ", "荷重 (N)"]
    for col, h in enumerate(headers, 1):
        c = ws1.cell(row=3, column=col, value=h)
        c.font      = Font(name="Meiryo", bold=True, color=COL_HEADER_FG)
        c.fill      = PatternFill("solid", fgColor=COL_HEADER_BG)
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border    = full_border("1E3A5F")
    ws1.row_dimensions[3].height = 22

    # データ行
    for i, (ts, val) in enumerate(data):
        row  = i + 4
        bg   = COL_ROW_ODD if i % 2 == 0 else COL_ROW_EVEN
        fill = PatternFill("solid", fgColor=bg)
        brd  = full_border()

        ws1.cell(row=row, column=1, value=i+1).number_format = "0"
        ws1.cell(row=row, column=2, value=ts)
        val_cell = ws1.cell(row=row, column=3, value=val)
        val_cell.number_format = "0.0000"

        for col in range(1, 4):
            c = ws1.cell(row=row, column=col)
            c.fill   = fill
            c.border = brd
            c.font   = Font(name="Meiryo", size=9)
            c.alignment = Alignment(horizontal="center" if col != 2 else "left",
                                    vertical="center")

        # 最大値・最小値を色付け
        if val == v_max:
            val_cell.font = Font(name="Meiryo", size=9, bold=True, color=COL_RED)
        elif val == v_min:
            val_cell.font = Font(name="Meiryo", size=9, bold=True, color=COL_ACCENT)

    # 列幅
    ws1.column_dimensions["A"].width = 8
    ws1.column_dimensions["B"].width = 26
    ws1.column_dimensions["C"].width = 14

    # ════════════════════════════════════════
    # シート2：グラフ
    # ════════════════════════════════════════
    ws2 = wb.create_sheet("グラフ")
    ws2.sheet_view.showGridLines = False

    # タイトル
    ws2.merge_cells("A1:J1")
    c = ws2["A1"]
    c.value = "FGP-5 荷重推移グラフ"
    c.font  = Font(name="Meiryo", bold=True, size=14, color=COL_HEADER_FG)
    c.fill  = PatternFill("solid", fgColor=COL_TITLE_BG)
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 30

    # グラフ用データを埋め込む（非表示列でもOK）
    ws2["A3"] = "時間(秒)"
    ws2["B3"] = "荷重(N)"
    ws2["A3"].font = ws2["B3"].font = Font(bold=True, name="Meiryo")
    for i, (_, val) in enumerate(data):
        ws2.cell(row=i+4, column=1, value=round(i * 0.1, 1))
        ws2.cell(row=i+4, column=2, value=val)

    chart = LineChart()
    chart.title       = "荷重 タイムライン"
    chart.style       = 10
    chart.y_axis.title = "荷重 (N)"
    chart.x_axis.title = "時間 (秒)"
    chart.width  = 22
    chart.height = 14

    data_ref  = Reference(ws2, min_col=2, min_row=3, max_row=n+3)
    label_ref = Reference(ws2, min_col=1, min_row=4, max_row=n+3)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(label_ref)
    chart.series[0].graphicalProperties.line.solidFill = "0070C0"
    chart.series[0].graphicalProperties.line.width     = 15000

    ws2.add_chart(chart, "A3")

    # ════════════════════════════════════════
    # シート3：統計サマリー
    # ════════════════════════════════════════
    ws3 = wb.create_sheet("統計サマリー")
    ws3.sheet_view.showGridLines = False

    # タイトル
    ws3.merge_cells("A1:C1")
    c = ws3["A1"]
    c.value = "計測統計サマリー"
    c.font  = Font(name="Meiryo", bold=True, size=14, color=COL_HEADER_FG)
    c.fill  = PatternFill("solid", fgColor=COL_TITLE_BG)
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws3.row_dimensions[1].height = 30

    stats = [
        ("計測件数",     f"{n} 件",              None),
        ("計測時間",     f"{duration:.1f} 秒",    None),
        ("最大値",       f"{v_max:+.4f} N",       COL_RED),
        ("最小値",       f"{v_min:+.4f} N",       COL_ACCENT),
        ("平均値",       f"{v_avg:+.4f} N",       COL_GREEN),
        ("標準偏差",     f"{v_std:.4f} N",        None),
        ("レンジ (最大-最小)", f"{v_range:.4f} N", COL_ORANGE),
        ("サンプリング間隔", "100 ms (10 Hz)",    None),
    ]

    for i, (label, value, color) in enumerate(stats):
        row = i + 3
        lc = ws3.cell(row=row, column=1, value=label)
        vc = ws3.cell(row=row, column=3, value=value)

        lc.font = Font(name="Meiryo", bold=True, size=11)
        vc.font = Font(name="Meiryo", size=11,
                       color=color if color else "000000",
                       bold=bool(color))

        for col in [1, 2, 3]:
            c = ws3.cell(row=row, column=col)
            c.fill   = PatternFill("solid", fgColor=COL_STAT_BG if i%2==0 else "FFFFFF")
            c.border = full_border()
            c.alignment = Alignment(horizontal="left" if col==1 else "right",
                                    vertical="center", indent=1)

        ws3.row_dimensions[row].height = 24

    ws3.column_dimensions["A"].width = 26
    ws3.column_dimensions["B"].width = 4
    ws3.column_dimensions["C"].width = 20

    wb.save(out_path)
    print(f"\n✅ レポート生成完了！")
    print(f"   → {out_path}")
    print(f"   シート: 計測データ / グラフ / 統計サマリー")
    return out_path


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "sample_fgp5.csv"
    make_report(path)
