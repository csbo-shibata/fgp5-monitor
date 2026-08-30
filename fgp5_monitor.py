"""
FGP5 フォースゲージ リアルタイムモニター
Nidec Shimpo FGP-5 をUSB-シリアル接続してリアルタイムにグラフ表示する
"""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
matplotlib.rcParams['font.family'] = 'Hiragino Sans'

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk
import io
import threading
import time
import math
import random
import csv
import datetime
try:
    import serial
    import serial.tools.list_ports
    PYSERIAL_AVAILABLE = True
except ImportError:
    PYSERIAL_AVAILABLE = False
from collections import deque

# ダークテーマ カラー定義
BG_DARK   = "#1e1e1e"   # ウィンドウ背景
BG_ROW    = "#2a2a2a"   # コントロール行
BG_BTN    = "#3a3a3a"   # ボタン背景
FG_WHITE  = "#f0f0f0"   # 通常テキスト
FG_GRAY   = "#888888"   # 薄いテキスト
FG_GREEN  = "#00cc66"   # 接続OK
FG_ORANGE = "#ff8800"   # デモ・警告
FG_RED    = "#ff4444"   # RECなど

# 通信設定
BAUD_RATE       = 9600
SAMPLE_INTERVAL = 0.1
DATA_POINTS     = 200
GRAPH_UPDATE_MS = 200

# フォントサイズ設定
FONT_SIZE_MIN = 8
FONT_SIZE_MAX = 20
FONT_SIZE_DEF = 11


class FGP5Monitor:
    def __init__(self, root):
        self.root = root
        self.root.title("FGP5 フォースゲージ モニター")
        self.root.geometry("960x620")
        self.root.configure(bg=BG_DARK)

        # ダークテーマ用 ttk スタイル
        style = ttk.Style()
        style.theme_use('default')
        style.configure("D.TButton",
            background=BG_BTN, foreground=FG_WHITE,
            font=("Arial", 11), padding=4, relief="flat"
        )
        style.map("D.TButton",
            background=[("active", "#505050")],
            foreground=[("active", FG_WHITE)]
        )
        style.configure("D.TCombobox",
            fieldbackground=BG_BTN, background=BG_BTN,
            foreground=FG_WHITE, selectbackground="#444444"
        )

        self.serial_port   = None
        self.running       = False
        self.demo_mode     = False
        self.lock          = threading.Lock()
        self.data_buffer   = deque([0.0] * DATA_POINTS, maxlen=DATA_POINTS)
        self.current_value = 0.0
        self.photo         = None
        self._demo_t       = 0.0
        self.font_size     = FONT_SIZE_DEF

        # CSV録画
        self.csv_recording = False
        self.csv_file      = None
        self.csv_writer    = None

        # Figure 使い回し用（毎回作成しないためのキャッシュ）
        self._fig      = None
        self._ax       = None
        self._fig_size = (0, 0)

        self._build_ui()
        self._build_value_window()
        self._refresh_ports()
        self.root.after(100, self._update_graph)

    # ─────────────────────────────────────────
    # UI構築（2段レイアウト）
    # ─────────────────────────────────────────
    def _build_ui(self):
        def lbl(parent, text, **kw):
            return tk.Label(parent, text=text, bg=kw.pop('bg', BG_ROW),
                            fg=kw.pop('fg', FG_WHITE), font=("Arial", 11), **kw)

        def btn(parent, text, cmd, **kw):
            return ttk.Button(parent, text=text, command=cmd, style="D.TButton", **kw)

        # ── 1段目：COMポート・接続 ──
        row1 = tk.Frame(self.root, bg=BG_ROW, pady=7)
        row1.pack(fill=tk.X, padx=0)

        lbl(row1, "  COMポート:").pack(side=tk.LEFT)
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(
            row1, textvariable=self.port_var, width=14,
            state='readonly', style="D.TCombobox"
        )
        self.port_combo.pack(side=tk.LEFT, padx=4)

        btn(row1, "更新",    self._refresh_ports).pack(side=tk.LEFT, padx=2)
        self.connect_btn = btn(row1, "接続", self._toggle_connection)
        self.connect_btn.pack(side=tk.LEFT, padx=4)
        btn(row1, "接続テスト", self._test_connection).pack(side=tk.LEFT, padx=4)
        self.demo_btn = btn(row1, "▶ デモ", self._toggle_demo)
        self.demo_btn.pack(side=tk.LEFT, padx=8)

        self.status_label = lbl(row1, "未接続", fg=FG_GRAY, anchor='w')
        self.status_label.pack(side=tk.LEFT, padx=6)

        # ── 2段目：フォントサイズ・CSV ──
        row2 = tk.Frame(self.root, bg=BG_DARK, pady=5)
        row2.pack(fill=tk.X, padx=10, pady=(2, 4))

        lbl(row2, "文字サイズ:", bg=BG_DARK).pack(side=tk.LEFT, padx=(4, 2))
        btn(row2, "A－", self._font_smaller, width=4).pack(side=tk.LEFT, padx=2)
        self.font_size_label = lbl(
            row2, str(self.font_size), bg=BG_DARK, fg=FG_WHITE, width=3
        )
        self.font_size_label.pack(side=tk.LEFT)
        btn(row2, "A＋", self._font_larger, width=4).pack(side=tk.LEFT, padx=2)

        tk.Frame(row2, bg=FG_GRAY, width=1, height=22).pack(side=tk.LEFT, padx=14, pady=2)

        self.rec_btn = btn(row2, "● REC 開始", self._toggle_csv)
        self.rec_btn.pack(side=tk.LEFT, padx=4)
        self.rec_label = tk.Label(row2, text="", bg=BG_DARK, fg=FG_RED, font=("Arial", 10))
        self.rec_label.pack(side=tk.LEFT, padx=6)

        # ── グラフ表示 ──
        self.graph_canvas = tk.Canvas(self.root, bg=BG_DARK, highlightthickness=0)
        self.graph_canvas.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.image_id = self.graph_canvas.create_image(0, 0, anchor='nw')

    # ─────────────────────────────────────────
    # 現在値 別ウィンドウ
    # ─────────────────────────────────────────
    def _build_value_window(self):
        self.val_win = tk.Toplevel(self.root)
        self.val_win.title("現在値")
        self.val_win.geometry("360x200+920+100")
        self.val_win.configure(bg="#111111")
        self.val_win.resizable(True, True)
        # メインを閉じたら一緒に閉じる
        self.val_win.protocol("WM_DELETE_WINDOW", self.on_close)

        tk.Label(
            self.val_win, text="荷重 (N)", font=("Arial", 14),
            fg="#888888", bg="#111111"
        ).pack(pady=(18, 0))

        self.val_big_label = tk.Label(
            self.val_win, text="+0.000",
            font=("Arial", 72, "bold"),
            fg="#00ff88", bg="#111111"
        )
        self.val_big_label.pack(expand=True)

        # 単位ラベル
        tk.Label(
            self.val_win, text="N", font=("Arial", 20),
            fg="#00cc66", bg="#111111"
        ).pack(pady=(0, 18))

    # ─────────────────────────────────────────
    # 接続テスト
    # ─────────────────────────────────────────
    def _test_connection(self):
        if not PYSERIAL_AVAILABLE:
            messagebox.showwarning(
                "デモモードのみ",
                "pyserialがインストールされていません。\n"
                "実機接続には `pip install pyserial` が必要です。\n"
                "実機なしで試すには「デモモード」をONにしてください。"
            )
            return
        port = self.port_var.get()
        if not port:
            messagebox.showwarning("警告", "COMポートを選択してください")
            return
        self.status_label.config(text="テスト中...", fg="#888800")
        self.root.update()
        try:
            test_port = serial.Serial(
                port=port, baudrate=BAUD_RATE,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                bytesize=serial.EIGHTBITS,
                timeout=2
            )
            # '?' を送って応答確認
            test_port.write(b'?')
            response = test_port.read_until(b'\r').decode('ascii', errors='ignore').strip()
            test_port.close()

            if response:
                messagebox.showinfo(
                    "接続テスト成功",
                    f"ポート: {port}\n応答データ: {response}\n\n通信OK！接続ボタンで計測を開始できます。"
                )
                self.status_label.config(text=f"テスト成功: {port}", fg="green")
            else:
                messagebox.showwarning(
                    "応答なし",
                    f"ポート {port} は開けましたが、FGP5からの応答がありませんでした。\nケーブル・電源を確認してください。"
                )
                self.status_label.config(text="応答なし", fg="#cc6600")
        except serial.SerialException as e:
            messagebox.showerror("テスト失敗", f"ポートを開けませんでした:\n{e}")
            self.status_label.config(text="テスト失敗", fg="red")

    # ─────────────────────────────────────────
    # フォントサイズ変更
    # ─────────────────────────────────────────
    def _font_larger(self):
        if self.font_size < FONT_SIZE_MAX:
            self.font_size += 1
            self.font_size_label.config(text=str(self.font_size))
            # 現在値ラベルも連動
            self.value_label.config(font=("Arial", self.font_size + 21, "bold"))

    def _font_smaller(self):
        if self.font_size > FONT_SIZE_MIN:
            self.font_size -= 1
            self.font_size_label.config(text=str(self.font_size))
            self.value_label.config(font=("Arial", self.font_size + 21, "bold"))

    # ─────────────────────────────────────────
    # CSV録画
    # ─────────────────────────────────────────
    def _toggle_csv(self):
        if self.csv_recording:
            self._stop_csv()
        else:
            self._start_csv()

    def _start_csv(self):
        filepath = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSVファイル", "*.csv")],
            initialfile=f"fgp5_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            title="CSVファイルの保存先を選択"
        )
        if not filepath:
            return
        self.csv_file   = open(filepath, 'w', newline='', encoding='utf-8')
        self.csv_writer = csv.writer(self.csv_file)
        self.csv_writer.writerow(["タイムスタンプ", "荷重(N)"])
        self.csv_recording = True
        self.rec_btn.config(text="■ REC 停止")
        self.rec_label.config(text=f"● 録画中: {filepath.split('/')[-1]}")

    def _stop_csv(self):
        self.csv_recording = False
        if self.csv_file:
            self.csv_file.close()
            self.csv_file   = None
            self.csv_writer = None
        self.rec_btn.config(text="● REC 開始")
        self.rec_label.config(text="録画停止")
        self.root.after(3000, lambda: self.rec_label.config(text=""))

    def _write_csv(self, value):
        if self.csv_recording and self.csv_writer:
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            self.csv_writer.writerow([ts, f"{value:.4f}"])

    # ─────────────────────────────────────────
    # デモモード
    # ─────────────────────────────────────────
    def _toggle_demo(self):
        if self.demo_mode:
            self.demo_mode = False
            self.running   = False
            self.demo_btn.config(text="▶ デモ")
            self.status_label.config(text="未接続", fg="gray")
        else:
            if self.serial_port and self.serial_port.is_open:
                self._disconnect()
            self.demo_mode = True
            self.running   = True
            self._demo_t   = 0.0
            self.demo_btn.config(text="■ デモ停止")
            self.status_label.config(text="デモモード動作中", fg="#cc6600")
            threading.Thread(target=self._demo_loop, daemon=True).start()

    def _demo_loop(self):
        while self.running and self.demo_mode:
            v = (
                8.0 * math.sin(2 * math.pi * self._demo_t / 5.0)
                + 2.0 * math.sin(2 * math.pi * self._demo_t / 1.3)
                + random.gauss(0, 0.15)
            )
            v = round(v, 3)
            with self.lock:
                self.current_value = v
                self.data_buffer.append(v)
            self._write_csv(v)
            self._demo_t += SAMPLE_INTERVAL
            time.sleep(SAMPLE_INTERVAL)

    # ─────────────────────────────────────────
    # グラフ更新
    # ─────────────────────────────────────────
    def _update_graph(self):
        with self.lock:
            data = list(self.data_buffer)
            val  = self.current_value

        self._render_graph(data, val)
        self.val_big_label.config(text=f"{val:+.3f}")
        self.root.after(GRAPH_UPDATE_MS, self._update_graph)

    def _render_graph(self, data, val):
        w = self.graph_canvas.winfo_width()
        h = self.graph_canvas.winfo_height()
        if w < 50:
            w, h = 920, 500

        dpi = 100
        fs  = self.font_size
        fw, fh = w / dpi, h / dpi

        # サイズ変更時のみ Figure を作り直す（通常はキャッシュを再利用）
        if self._fig is None or self._fig_size != (fw, fh):
            if self._fig is not None:
                plt.close(self._fig)
            self._fig, self._ax = plt.subplots(figsize=(fw, fh), dpi=dpi)
            self._fig_size = (fw, fh)

        fig, ax = self._fig, self._ax
        ax.cla()

        fig.patch.set_facecolor('#1e1e1e')
        ax.set_facecolor('#2a2a2a')

        times = [i * SAMPLE_INTERVAL for i in range(len(data))]
        ax.plot(times, data, color='#00aaff', linewidth=2)
        ax.set_xlim(0, DATA_POINTS * SAMPLE_INTERVAL)

        non_zero = [d for d in data if d != 0.0]
        if non_zero:
            mn, mx = min(data), max(data)
            margin = max(abs(mn), abs(mx)) * 0.2 + 1.0
            ax.set_ylim(mn - margin, mx + margin)
        else:
            ax.set_ylim(-10, 10)

        ax.axhline(y=0, color='#555555', linewidth=1)
        ax.set_ylabel("力 (N)", fontsize=fs, color=FG_WHITE)
        ax.set_xlabel("時間 (秒)", fontsize=fs - 1, color=FG_WHITE)
        ax.tick_params(labelsize=fs - 1, colors=FG_WHITE)
        for spine in ax.spines.values():
            spine.set_edgecolor('#555555')

        rec_str   = "  REC" if self.csv_recording else ""
        demo_str  = "  [デモ]" if self.demo_mode else ""
        title_clr = FG_ORANGE if self.demo_mode else FG_WHITE
        ax.set_title(
            f"FGP5 リアルタイム計測{demo_str}{rec_str}",
            fontsize=fs + 2, fontweight='bold', color=title_clr
        )
        ax.grid(True, alpha=0.25, linestyle='--', color='#888888')
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png')
        buf.seek(0)

        img = Image.open(buf)
        img.load()

        self.photo = ImageTk.PhotoImage(img)
        self.graph_canvas.itemconfig(self.image_id, image=self.photo)

    # ─────────────────────────────────────────
    # COMポート管理
    # ─────────────────────────────────────────
    def _refresh_ports(self):
        if not PYSERIAL_AVAILABLE:
            self.port_combo['values'] = []
            return
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combo['values'] = ports
        if ports:
            self.port_var.set(ports[0])

    def _toggle_connection(self):
        if self.running and not self.demo_mode:
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        if not PYSERIAL_AVAILABLE:
            messagebox.showwarning(
                "デモモードのみ",
                "pyserialがインストールされていません。\n"
                "実機接続には `pip install pyserial` が必要です。\n"
                "実機なしで試すには「デモモード」をONにしてください。"
            )
            return
        if self.demo_mode:
            self._toggle_demo()
        port = self.port_var.get()
        if not port:
            messagebox.showwarning("警告", "COMポートを選択してください")
            return
        try:
            self.serial_port = serial.Serial(
                port=port, baudrate=BAUD_RATE,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                bytesize=serial.EIGHTBITS,
                timeout=2
            )
            self.running = True
            self.connect_btn.config(text="切断")
            self.status_label.config(text=f"接続中: {port}", fg="green")
            threading.Thread(target=self._polling_loop, daemon=True).start()
        except serial.SerialException as e:
            messagebox.showerror("接続エラー", f"接続できませんでした:\n{e}")

    def _disconnect(self):
        self.running = False
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
        self.connect_btn.config(text="接続")
        self.status_label.config(text="未接続", fg="gray")

    # ─────────────────────────────────────────
    # シリアル通信
    # ─────────────────────────────────────────
    def _polling_loop(self):
        while self.running:
            try:
                self.serial_port.write(b'?')
                raw = self.serial_port.read_until(b'\r').decode('ascii', errors='ignore').strip()
                value = self._parse(raw)
                if value is not None:
                    with self.lock:
                        self.current_value = value
                        self.data_buffer.append(value)
                    self._write_csv(value)
            except (serial.SerialException, OSError):
                self.running = False
                break
            time.sleep(SAMPLE_INTERVAL)

    def _parse(self, text):
        try:
            return float(text.replace('N', '').replace('n', '').strip())
        except ValueError:
            return None

    def on_close(self):
        self.running = False
        self.demo_mode = False
        if self.csv_recording:
            self._stop_csv()
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = FGP5Monitor(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
