# Desktop の共通処理と macOS 接続の照合

[課題 #28](https://github.com/naxus-lang/naxus-docs/issues/28) の再現手順です。macOS で本体の `compiler/scripts/bootstrap/build-workspace.py` を使い、ソースと同じ版の開発 SDK を作ります。プレビュー配布物は macOS 接続用のアーカイブを含みません。

## 独立実行と合成入力

[#33](https://github.com/naxus-lang/naxus-docs/issues/33) 以降の開発 SDK では、スタイル値、編集位置と履歴の `int` は 32 ビットです。要素の世代と購読番号は `i64` を維持します。`check.sh` は生成した LLVM IR で両方の幅を検査します。移行前の再現には本体 `a7c9c81` と比較試験 `ecca93e` を組み合わせます。

このリポジトリの直下で、環境変数に絶対パスを設定します。出力先には未作成のディレクトリを指定します。

```sh
export NAXUS_COMPILER="$(cd ../naxus/compiler && pwd)"
export NAXUS_SDK=/path/to/workspace-sdk
out=$(mktemp -d)
bash benchmarks/desktop-core/check.sh "$out/trace"
bash benchmarks/desktop-multiline/check.sh "$out/multiline"
```

`check.sh` は SDK のハッシュを検証し、Debug と Release で次の試験を実行します。

1. 開発 SDK と同じ手順で `compiler/desktop-core` を非公開の Native モジュールとしてビルドし、Naxus 単体試験を実行します。購読規則のソースが SDK と同一で、生成した LLVM IR から `ReactivePolicy.deliver` が呼ばれていることを照合します。要素の再利用・破棄、変更スロット、入力、スタイル・配置、描画と編集を確認します。
2. `trace.nx` だけを入口にしたアプリをビルドします。ソース、生成した LLVM IR、未定義シンボル、実行ファイルのリンク先に Apple フレームワークの型や呼び出しがあれば失敗します。負例は `NSRange`、`objc_msgSend` と、実際に Foundation を使う macOS 版のリンク先です。
3. `trace.m` は開発 SDK に含まれる macOS 接続を呼び出します。購読 1 が 2 を解除した後の通知順は 1、3 で、全解除後の配送は 0 件です。続けて「京𠮷é都」の本文、選択の始点・終点、履歴数、変更通知数を各段階で比較します。逆方向の選択、未確定文字の更新、取消、確定、Undo、Redo を同じ操作順で照合し、解放を弱参照で確認します。

Desktop 単独のリンクに加え、Native core と Desktop の両アーカイブを順序を入れ替えてリンクします。実行ファイルに含まれる解放関数と編集接続のシンボル数を確認し、AddressSanitizer を有効にした接続側から同じ操作を行います。

`desktop-city/run.py`、`desktop-state/run.py`、`desktop-css/run.py`、`desktop-edit/run.py`、`desktop-focus/run.py` はウィンドウを開く回帰試験です。各手順の前提を確認して順に実行します。OS の入力サービスを使う仮想キー試験は [desktop-multiline](../desktop-multiline/README.md) に従います。物理キー、実画面の倍率切替、VoiceOver の読み上げは個別に確認します。

## 編集の遅延と確保

ほかの測定・ビルドを止めた状態で、同じ環境で作った移行前と移行後の開発 SDK を指定します。

```sh
bash benchmarks/desktop-core/measure.sh /path/to/base-sdk "$NAXUS_SDK" "$out/latency"
```

`latency.m` は「日本abc」と改行を繰り返す 60 / 60,000 UTF-16 符号単位の文書の中央に「京」を 128 回挿入し、全 Undo と全 Redo で本文・履歴を照合します。`snapshot=0` は編集だけ、`1` は毎回、不変の表示用文字列を取得するまでの時間です。ウィンドウ、組版、GPU、OS の入力待ちは含みません。

実行順を入れ替えて 11 組を測定します。`paired.txt` には SDK、試行番号、初期長、snapshot、p50 / p95 / p99（ns）、挿入前後の生存ブロック数とバイト数の差を保存します。画面には各列の中央値を表示します。さらに、直前の文書サイズの影響を切り分けるため、文書長と表示取得の組ごとに別プロセスで 3 回反復します。`isolated.txt` では試行番号の次にプロセス内の反復番号を記録します。

保持量はプロセス全体の差で、初期バッファの解放で負になる場合があります。確保イベントは時間測定とは別に、同じ試験プロセスの `malloc_history` を挿入前後に取得して差を求めます。履歴を記録できなければ失敗します。
