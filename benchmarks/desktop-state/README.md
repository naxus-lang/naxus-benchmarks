# M31.5　都市検索の二つの子と共有 Store

Apple Silicon Mac の GUI セッション、開発 SDK、隣接するコンパイラ、Command Line Tools、Google Chrome を使います。リポジトリ直下で実行します。

~~~sh
export NAXUS_SDK=/absolute/path/to/development-sdk
export NAXUS_COMPILER="$PWD/../naxus/compiler"
python3 -B benchmarks/desktop-state/run.py
~~~

旧ブラウザー例の対照に限り [Web 比較用の SDK](../desktop-city/README.md#web-比較用の-sdk) を自動作成または再利用します。

[実行手順](run.py)の先頭に専用出力先が表示されます。--build-only では GUI を開かずに診断とビルドを行います。手動確認には出力先の native/out/release/store-search を起動します。元の都市検索と同様に試験語が標準出力に出ます。

- 「京で検索」を押すと、入力欄と検索語は「京」、一覧は東京と京都の 2 件になります。「大阪で検索」で入力欄も大阪に変わり、1 件になります。
- 手入力で東京から京都へ変えると、件数は 1 のままで検索語と行が変わります。札幌では 0 件になり、「検索条件をクリア」で空欄と 3 件に戻ります。日本語の変換・取消も試し、赤い閉じるボタンで終了します。

## 比較する動作

[従来の都市検索](../desktop-city/README.md)を一時領域にコピーして [入力欄](search-input.html) と [件数表示](search-summary.html) を親の直下に並べます。宣言の import とテンプレートの並びを逆にして初期化順を検査します。二つの子はそれぞれ value 入力と searched 出力を持ちます。入力欄の value は検索語、件数表示の value は件数です。[件数表示の子](search-summary-component.nx)は検索語を、入力欄の子は件数を同じ Store から購読します。検索処理は元の SearchState に残します。Web と Desktop で .nx と .html の 11 ファイルと CSS 2 ファイルを照合します。

[Chrome の記録](history.js)と [AppKit の記録](probe.m)で初期化、入力直後と反映後、子からの検索、個別の解除と再接続、親のクリア、更新予約中の終了を比較します。子の切断と再接続には試験から内部処理を呼び出します。利用者向けの動的な表示切替はありません。同じ型の子の重複は Desktop の check と build --release で後のタグ位置に診断が出て生成が止まることを確認します。

- 段階 3 の標準入力と段階 4 の独自入力について、各 19 時点で Store の値、表示、通知順、更新予約数、操作による Action 数、購読数、出力接続数、ライフサイクルの呼び出しを比較します。同じ語の入力通知を明示的に送ると、購読通知を増やさず、親と入力欄の更新を予約します。
- 通常時は購読 5、出力 2 です。片方を外すと 4 と 1、再接続すると 5 と 2 です。古い部品からの操作と重複した接続・解除を試し、残った子の部品が同一であることも確認します。
- 画面を閉じた後に保持した Store へ最初の Action を直接再送します。購読、出力、予約、再送による通知が 0 であることを確認します。再送は UI の操作回数に含めません。
