# FGP-5 フォースゲージ リアルタイムモニター

Nidec Shimpo FGP-5(デジタルフォースゲージ)をUSBシリアル接続して、
測定値をリアルタイムでグラフ表示・記録するツールです。

公式アプリの「文字サイズを変えられない」「グラフ表示をカスタムできない」といった
かゆいところに応えるために、自分用に作りました。**コードは1行も自分で書いていません。**
Claude Codeに日本語で要望を伝えて作らせたものです。

> 生産技術一筋15年、製造現場で働きながら、自分が欲しいアプリをAIで作って公開しています。
> 「製作者＝ユーザー」がコンセプトです。実際に自分で使っているものだけを紹介しています。

## できること

- リアルタイムグラフ表示(直近20秒スクロール)
- 現在値を別ウィンドウで大きく表示
- COMポート自動検出・接続テスト
- CSV記録(スタート/ストップ、タイムスタンプ付き)
- フォントサイズ調整
- **デモモード**(実機なしでも動作確認できます)

## セットアップ

```bash
python3 -m venv .venv
source .venv/bin/activate    # Windowsは .venv\Scripts\activate
pip install -r requirements.txt
python3 fgp5_monitor.py
```

実機がない場合は、起動後に「デモモード」をONにしてください。模擬データ(サイン波+ノイズ)で動作を確認できます。
`pyserial`が未インストールの環境でも、デモモードは問題なく動きます。

## 対応機器

Nidec Shimpo FGP-5(通信方式: ポーリング、9600bps、8N1)。
他のシリアル通信の測定器・センサーでも、通信仕様さえ分かれば同じ構造で流用できます
(通信仕様はメーカーの説明書PDFをAIに読ませるだけで抽出できます)。

## おまけ: 検証レポート自動生成ツール

`report_tool/fgp5_report.py` は、FGP-5で記録したCSVを読み込んで、
統計値算出とグラフ付きExcelレポートを自動出力するツールです。
サンプルCSV(`report_tool/sample_fgp5.csv`)同梱なので、実機なしで試せます。

```bash
python3 report_tool/fgp5_report.py report_tool/sample_fgp5.csv
```

## ライセンス

MIT License. 自由に使ってください。
「うちの現場に合わせてカスタマイズしたい」という相談があれば、
[現場AI改善ラボ](https://genba-ai-lab.claudecodegemba.workers.dev) まで。
