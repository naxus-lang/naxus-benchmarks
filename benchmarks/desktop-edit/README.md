# 都市検索の独自入力を比較する

macOS の GUI セッションで [兄弟コンポーネントの都市検索](../desktop-state/README.md) を使います。Apple Silicon、Metal、Command Line Tools、Google Chrome、NXEditing を含む開発 SDK が必要です。benchmarks リポジトリの直下から実行します。自動試験で専用の窓が前面に出ます。

~~~sh
export NAXUS_SDK=/absolute/path/to/development-sdk
export NAXUS_COMPILER="$PWD/../naxus/compiler"
python3 -B benchmarks/desktop-edit/run.py
~~~

[試験](run.py) が最初に出力するフォルダに、次の実行ファイルと記録が残ります。Chrome は一時プロファイルとループバックの自動割当ポートを使います。

- manual-release が独自入力、native/out/release/store-search が通常ビルドの標準版です。両方とも検索語を標準出力に書きます。試験用の文字列だけを使ってください。
- debug.json と release.json は [Web の観測](edit.js)、standard-*.log と custom-*.log は [Native の観測](probe.m) です。先頭が sample の行は順に欄の本文、Store の検索語、結果の行数、累積 Action 数です。
- 同じ .nx と .html の計 10 ファイルと CSS 2 ファイルを照合します。生成した desktop.ll をそのまま両方にリンクし、比較用のコンパイル時にだけ NX_UI_COMPARISON_INPUT を指定します。検索欄が一つの例に限ります。

## 自動検査

初期、京、追加入力の取消、選択置換の取消 2 経路と確定 2 経路、それぞれの後の「京で検索」の計 11 時点を比較します。Chrome は確定後に対応する input を送り、変化のない取消では観測だけを繰り返します。別に isComposing が真の input を送ると Web は中間値でも検索します。実機のブラウザが送るイベント順は測っていません。

- [編集状態](EditBuffer.h) が UTF-16 の選択範囲、起点、変換範囲、横位置と変更前後の履歴を管理します。変換の途中では検索せず、変換終了時に本文が変わると一度だけ通知します。履歴の単位は挿入・削除または一連の変換です。標準版の連続入力のグループ化とは異なります。
- [入力接続](SearchField.h) は NSControl と NSTextInputClient を使います。親から異なる値を受けると履歴を消し、受け取った文字列を選択します。変換中は上書きしません。解除で通知先と編集状態を破棄します。
- [行の描画](SearchLine.h) は同じ CTLine で描画、選択、挿入位置、逆変換、候補矩形を求めます。256 画素幅の可視領域を Metal テクスチャに保持し、[既存の描画面](../desktop-graphics/surface.m) に合成します。本文・選択範囲・変換範囲や書式が変わると行を再生成し、カーソル移動では重なる領域を再利用します。完了を同期的に待つ比較版です。
- [追加検査](checks.h) は日英混在文の Tokyo のドラッグ選択と置換、IOSurface 上の選択色の画素、幅変更と横スクロール後の候補矩形、Shift＋左、編集メニューの合成キーと専用ペーストボードを使います。一般のクリップボードは手操作で確認します。

## 共通 CLI での自動打鍵

[Desktop UI 自動試験 CLI](../../tools/desktop-test/README.md) を使うと、標準版と独自版に同じ操作を送れます。リポジトリ直下から上の環境変数を使って実行します。--release を省略すると最適化なしです。

~~~sh
python3 -B benchmarks/desktop-edit/automation.py --release
python3 -B benchmarks/desktop-edit/automation.py --release --ime
~~~

[通常の 43 手順](search.jsonl) は入力、変換の合成、選択、幅変更、親からの値反映、終了を比較します。続けて [2 欄の 14 手順](../desktop-focus/focus.jsonl) でメモへの移動と検索欄への復帰を検査します。Tab でボタンに移らない設定を前提にしています。

[IME の 39 手順](ime.jsonl) では、Apple 標準の日本語ローマ字入力を使います。先に「京で検索」で検索語を揃えます。右矢印、a、Esc で追加分を取り消した後、Shift＋左、oosaka を送り、「おおさか」の未確定表示を確認します。Esc による空欄への復帰と、再入力後の Space による「大阪」への変換、入力矩形、Enter による確定、変換中の終了を検査します。操作の途中で画面に入力する必要はありません。

2026-12-26 の macOS 27.3.1 で、最適化なし・ありの両方で上記の検査が通りました。IME 使用時に標準版と独自版で各回 IMKCFRunLoopWakeUpReliable のメッセージが 1 件ありました。原因は未特定です。

## 自動試験の範囲外

候補パネルそのものの見え方、物理キー、一般のクリップボードは未確認です。位置や重複表示の異常が疑われるときは manual-release で「東京 Tokyo から大阪 Osaka へ移動します。」を 2 回入力し、幅変更後の文中・文末で確認できます。

対象は日英の単一行です。複数行、双方向文字、アクセシビリティ、異なる表示倍率間の移動、書式付きの変換区切り、複数欄への展開は未検証です。
