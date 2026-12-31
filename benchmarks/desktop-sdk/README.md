# 開発 SDK から都市検索とテキストメモを起動する

Apple Silicon Mac の GUI セッション、Metal、同じソースから作った macOS 開発 SDK を使います。SDK の生成は naxus の README.ja.md に従います。各例のビルドには Python、追加のオブジェクト指定、試験ホストは不要です。

```sh
export NAXUS_SDK=/absolute/path/to/development-sdk
export NAXUS_COMPILER=/absolute/path/to/naxus/compiler
export PATH="$NAXUS_SDK/bin:$PATH"
cd "$NAXUS_COMPILER/examples/store-desktop"
naxus build
NX_UI_PAINT_STAGE=4 naxus run

cd "$NAXUS_COMPILER/examples/text-editor"
naxus build
naxus run
```

Release では各コマンドに `--release` を付けます。都市検索は同じ実行ファイルで未指定・0 が標準、4 が独自の入力と描画です。隣の store の features を共有します。メモも App.run から DesktopHost.open を呼びます。作業ディレクトリの documents 直下の .txt を一覧にし、検索欄と左右の編集欄を同じ窓に表示します。保存は実際のファイルを変更します。従来の [標準編集版と独自編集版](../desktop-dock/README.md) も比較用に残しています。

## 回帰と計測

naxus-benchmarks 直下から新しい出力ディレクトリを指定します。macOS の開発ツール、Python 3、上記の環境変数が必要です。性能測定は他の高負荷試験から分離してください。

```sh
dest="$PWD/out/desktop-sdk"
python3 -B benchmarks/desktop-sdk/run.py "$dest"
python3 -B benchmarks/desktop-sdk/run.py "$dest" --measure
```

ビルドだけを確認する場合は、別の新規出力先を指定し、最初のコマンドに `--build-only` を付けます。窓は開きません。どちらの例でも実行ファイルの共通の入口と編集欄を確認し、旧文書 API と旧ホストが残っていれば失敗します。

通常版は別プロセスから起動し、OS 経由で終了を要求して終了コードを確認します。観測用の別ビルドに限り observe.o を追加します。アプリの窓とイベントループを使い、合成編集、48 件の一覧とページ送り、編集ペインの分離・再結合、専用ファイルの読込と保存、終了時の弱参照を検査します。観測を外した再ビルドは元の実行ファイルとバイト単位で照合します。アプリ名と入口の変更、デスクトップ依存を外した再ビルドも検査します。

メモの描画設定は段階 4 です。M31.20 で使用した旧文書ウィンドウとは画面構成も処理も異なります。計測は観測用 Release を各 1 回予熱し、順番を反転しながら各 10 回起動します。samples.json の各行は次の 4 項目をミリ秒で記録します。集計は列ごとの中央値です。

1. 子プロセス起動要求から初回表示処理と Core Animation の flush まで。メモは一覧反映を含みます。
2. 合成した挿入・削除の呼び出しから復帰まで。同期描画を含みます。
3. 同じ開始点から状態反映、表示処理、flush まで。2 と 3 は最初の 2 操作を除く 20 操作の中央値です。
4. 幅を 20 ポイント変えて戻す操作ごとの配置・再描画と flush。最初の 2 操作を除く 10 操作の中央値です。

入力待ち、実画面への提示時刻、GPU 単独の時間は取得しません。各回の操作対象は都市検索の「京」とメモの「京都・改行・大阪」です。計測中はファイルを変更しません。

実パネル取消と Apple 日本語 IME を試す場合は、ほかの GUI 試験を終了し、すでに日本語入力が選択されている環境で `python3 -B benchmarks/desktop-sdk/ime.py "$dest-ime"` を実行します。新規コピーを使い、開く・保存パネルを取り消します。編集欄の分離と再結合後、前面と入力先を確認してアプリ内のキューに仮想キーを送ります。入力ソースの変更やシステム全体へのキー送信は行いません。前提条件を満たせない試行は未確認です。こちらも `--build-only` を付けると起動や入力をせず、観測用ビルドまでを検査できます。
