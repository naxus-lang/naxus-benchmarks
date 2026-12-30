# フロントエンド共通試験（M26.4.1）

Naxus、Angular ＋ NGXS、手書き JavaScript を同じ操作列と正解表で検査します。この工程では時間や順位を集計しません。Naxus の SDK とコンパイラには依存を追加しません。

## 準備

macOS arm64、Python 3.9 以上、Node.js 26.15.1、pnpm 12.5.1、Chrome を使用します。ブラウザ試験には外部コマンド `playwright-cli`（`@playwright/cli@0.1.27`）を PATH に用意します。Angular 22.1.7、Angular CLI 22.1.8、NGXS 22.0.0、TypeScript 6.0.3 と補助試験用 jsdom はこのディレクトリの独立したロックファイルで固定しています。

測定リポジトリのルートから実行します。NAXUS_SDK は展開済みの Naxus 製開発 SDK を指します。NAXUS_COMPILER は省略時に隣の naxus/compiler を使います。SDK の SHA256SUMS、runtime、packages、デバッガー用 JS を照合します。

```sh
export NAXUS_SDK=/path/to/corrected
(cd benchmarks/frontend && pnpm install --frozen-lockfile --ignore-scripts)
mise run test-frontend-dom
mise run test-frontend
mise run test-frontend-debug
```

対象を絞る例は `mise run test-frontend -- --target naxus --target angular` です。Angular と手書き JS だけを選んだ場合は SDK 不要です。Playwright CLI と SDK のデバッガーはそれぞれ専用セッションで起動します。Chrome の起動とローカル通信を許可した環境が必要です。

| タスク | 判定範囲 |
|---|---|
| test-frontend-dom | 誤判定の単体試験と jsdom による補助試験。入力・Tab・変換は合成し、スクロールは省略します。成功は DOM_ONLY です |
| test-frontend | Playwright CLI の run-code で配信用ファイルだけを Chrome に渡します。各ケースで新しいコンテキストを使い、Naxus の配信本文の SHA-256 も照合します |
| test-frontend-debug | Naxus の製品 CLI と専用 Chrome を起動します。既存の JSON Lines クライアントと配信一致検査を再利用します。結果は別集計です |

## 試験契約

[固定データ](data.json)と[期待値](scenarios.json)を分けています。Naxus は store、forms、site を実行ごとにコピーし、[試験用の差分](build.py)を適用します。元のサンプルを編集しません。Angular は AOT・最適化・Zoneless・OnPush と NGXS、Reactive Forms、Form Plugin を使います。手書き JS は直接 DOM を更新します。

| ID | 検査内容 |
|---|---|
| S01 | 都市名の一括置換、同件数の変更、0件表示とクリア |
| S02 | 確定文字の逐次入力、Backspace、入力ノード・フォーカス・選択位置 |
| S03 | 記事6件の絞り込み、同じ行の並べ替え、行メモの値と逆向き選択の保持。行内にフォーカスがある間の並べ替えは検索欄への合成 input で起こします |
| S04 | 入力検証、Tab、単一選択、保存とリセット、Unicode・50/51文字の境界、変換。maxlength を超える値は合成 input で検査します |
| S05 | 共有状態を監視する外枠を残して画面を10回破棄・再生成し、最後に破棄後の更新も検査します。通知ごとに 1000 ＋ 購読者番号 × 10 ＋ 選択値を記録し、全履歴を照合します |
| S06 | 同一ページの2ホストで検索条件を分離し、テーマを共有します。片方のホーム画面の破棄・再生成と、独立した第2セッションの継続も確認します |

[共通操作](scenarios.mjs)から製品 CLI 用の命令列を取り出します。製品 CLI から任意の JavaScript は実行しません。独立した判定処理、選択範囲の設定、合成入力には一時 HTML にだけ置いた確認ボタンを使います。Chrome では状態一致を複数の描画機会で確認し、タイムアウトした操作を再送しません。select は合成イベント、変換は CDP の確認です。OS の選択メニュー、日本語 IME の実機動作、GC 回収は保証しません。

## 結果

`out/perf/frontend/<実行ディレクトリ>/` に plan.json、result.json、試験画面を保存します。result.json は環境、ソースの HEAD と変更有無、入力・生成物の SHA-256、実行対象、通過ステップ、失敗を含みます。タイムアウトや不一致、起動不能は非ゼロ終了です。DOM_ONLY、診断、未実行、失敗を性能比較に使用しません。

eligible は Naxus と Angular を含む選択対象が同じ Chrome で全ステップを通過したケースです。これは共通動作の確認結果です。後続の計時には計測用の操作経路を別途用意し、確認ボタン、購読ログ、再照合、CLI 起動や診断の負荷を通常描画時間に含めません。S05 は画面の破棄と通知の検査に限定しています。Naxus はルーター、他の2実装は条件表示を使うため、経路解決の速度は比較できません。

M26.4.1 の S01〜S06 は上記3方式が対象です。表示・入力・選択範囲は同じ正解表を使用でき、購読通知を独立に記録できない機構では S05 を比較から外します。AI のトークン計測では同じ操作目的を再利用できます。試験用の確認操作を含むログをそのまま AI の使用量として扱いません。

## ビルドと起動（M26.4.2）

主対象は Naxus と Angular ＋ NGXS、手書き JS は参考値です。次の4方式も全7構成のビルド・配信・起動・操作確認に含めます。独立した [依存と固定版](frameworks/package.json) と [ロックファイル](frameworks/pnpm-lock.yaml) を使います。

| 追加対象 | 状態管理 | ビルド |
|---|---|---|
| React 19.3.1 | Redux Toolkit 2.17.0 ＋ React Redux 9.3.2 | Vite 8.1.5 |
| Vue 3.5.48 | Pinia 4.1.1 | Vite 8.1.5 |
| Svelte 5.63.0 | $state と $derived | Vite 8.1.5 |
| SolidJS 1.9.21 | createStore と createMemo | Vite 8.1.5 |

上の準備に加え、測定リポジトリで次を実行します。

```sh
(cd benchmarks/frontend/frameworks && pnpm install --frozen-lockfile --ignore-scripts)
mise run test-frontend-frameworks
```

追加4方式だけの検査は、最小ボタン、S01〜S04 の該当操作、統合画面のテーマ保持、文言・動作編集後の反映と実 HTTP 配信を検証します。S05、S06、製品デバッガーの対象は従来と同じです。各方式は実際のコンポーネントと状態管理を使用し、検索順位とフォームの検証条件を共有します。最小構成は各方式のローカル状態だけを使います。Vite は JavaScript、JSX、単一ファイルコンポーネントを本番ビルドし、独立した TypeScript 型検査を含みません。Angular は引き続き AOT です。ビルド時間はそれぞれのツールチェーン全体の比較です。

全体を測定する場合は `mise run perf-frontend-startup` を単独実行します。CPU 情報の取得、専用 Chrome、Playwright CLI のキャッシュとループバック通信が必要です。ほかのビルドや性能試験を並行実行しないでください。Python の検査を無効にしません。

[実行順](startup_suite.py)は共通試験と独立した製品デバッガー試験、[比較入力の準備](startup_fixtures.py)、[生成物の検査](startup.py)、[ビルド](startup_build.py)、[編集後の照合と診断](startup_diagnostics.py)、[HTTP 配信と計時](startup_http.py)、別走行のデバッグ起動、[集計](startup_report.py)です。結果は out/perf/frontend/startup-*/ の report.md、summary.csv、各 JSON と JSON Lines に残ります。未完了の実行結果は採用しません。

- A01 はボタン1個、A02 は都市検索、A03 はプロフィール、A04 は記事検索・行メモ・フォーム切替・テーマ共有です。A02 に未参照のフォームを置いた U1、未使用 import の U2、両画面を同時表示する U3 を区別します。画面の仕様と CSS は共通で、内部の状態管理や DOM 構造は方式に従います。A01 の Angular は Store を必要としません。
- 検査は S01〜S04 の該当部分とボタン、テーマ保持を使います。S05・S06 は共通試験だけで実行します。Naxus は Debug と Release の単一 main.mjs の一致を確認します。SDK や依存の準備、テスト用のコピー、照合、配信用の整形、圧縮はビルド時間に含めません。
- 3巡予熱後、11巡で順序を反転します。新規ディレクトリ、同じ入力の再ビルド、文言変更、続けて操作結果を変更する順です。OS キャッシュは消去しません。Angular は AOT と最適化、ディスクキャッシュを有効にします。各回とも新規 CLI プロセスで、watch は使用しません。編集内容と出力の一致を確認します。
- 配信は HTTP/1.1 の localhost で、非圧縮、gzip 9、Brotli 11 を事前生成します。ヘッダーを除く本文量をサーバー記録と Resource Timing で照合し、別走行で展開後の本文を検証します。固定データのため外部 API はありません。遅延取得は画面を切り替えて確認します。
- 起動は Brotli、Chrome 1280×800、ja-JP、3巡予熱と21巡です。同じブラウザ内で新規コンテキストへの初回訪問と、同じタブで空ページを経て再訪した場合を区別します。キャッシュヒットを通信ログで確認します。Chrome 自体の起動は含めません。
- [ページ側の観測](startup_browser.js)はナビゲーションを原点にします。DOM の最初の内容と必要な要素の完成は MutationObserver、FCP は Paint Timing を使います。操作確認は別走行で DOM がそろった直後にボタン操作か input を1度送って反映を検査します。人間の操作待ち時間や内部初期化の厳密な終了時刻は測りません。デバッグ起動は開発サーバーと専用 Chrome を含み、通常の起動と区別します。

都市検索と統合アプリの全7方式、未使用 import の Naxus は、別セッションでも各21回再測定します。初回と再訪は別集計です。同じ生成物の繰り返し差と順序別の差を確認し、判別できない小差を優劣の根拠にしません。

## 操作・描画とブラウザー別の回帰判定（M26.4.3・M26.4.4）

ビルドと起動と同じ SDK と測定用依存を用意し、リポジトリ直下で順番に実行します。各走行の出力先は out/perf/frontend 以下です。失敗、中断、非表示、正しさの不一致がある走行は採用しません。Playwright CLI は測定側だけで使用します。

1. `mise run test-frontend-interaction` で7方式の一覧、フォーム、状態保持を検査します。出力された interaction ディレクトリの絶対パスを NX_INTERACTION に設定します。
2. `mise run test-frontend-precision -- "$NX_INTERACTION"` で時計を確認します。単一更新は perf-frontend-single、一覧は test-frontend-lists と perf-frontend-lists、遷移は test-frontend-transition を使用します。入力ディレクトリは各コマンドの引数です。遷移の check に合格した transition-check ディレクトリの絶対パスを NX_TRANSITION に設定します。
3. `mise run perf-frontend-browser -- chrome core` を実行し、出力ディレクトリを `mise run report-frontend-browser -- "$RUN"` に渡します。ブラウザーは chrome、safari、firefox、モードは core、large、lifetime です。2つのディレクトリを渡すと変更前後を比較します。Safari は macOS の実機で前面を保ちます。大規模試験を巡ごとに再読み込みする場合は NX_SPLIT_BLOCKS=1 を両走行で揃えます。Firefox の場合は必要に応じて NX_FIREFOX_CONFIG、NX_FIREFOX_VERSION、PLAYWRIGHT_BROWSERS_PATH を指定します。
4. 上記のページ内 click() とブラウザー経由の入力は別走行です。perf-frontend-trusted は core の出力先と normal または trace を受け取ります。提示時刻は Chrome のトレースで操作と表示フレームを照合できた場合だけ採用します。通常走行と提示走行の中央値を引き算しません。

### Naxus の全件逆順

`NX_BASE_SDK` に変更前、`NAXUS_SDK` に変更後の SDK の絶対パスを指定します。上記の7方式の走行結果には依存しません。

```sh
mise run test-frontend-reverse -- safari
mise run test-frontend-reverse -- chrome
mise run test-frontend-reverse -- firefox
```

[比較用ビルド](reverse_compare.py)と[ブラウザー検査](reverse_compare.js)は M26.4.4 の変更前と採用版の比較用です。両 SDK で同じ一覧を生成し、同一生成物なら停止します。Safari では従来順と末尾順、中央フォーカス時の再挿入保留数を照合します。Chrome と Firefox では通常経路と対象 ul の moveBefore だけを隠す経路を区別します。check の移動 API 記録と sample の計時は別です。結果は rows.jsonl と reverse.json に保存します。

CLI の open が完了してから対象画面を作成します。計時対象で snapshot を取得すると、その後の Chrome の移動時間に影響する場合があります。中央値・p95 の増加は RECHECK、3巡すべてで時計の分解能以上遅く巡別中央値の範囲が重ならない場合は REVIEW として調査します。NO_SIGNAL でも同等性の証明にはなりません。

Chrome・Firefox の各巡の反復数は NX_REVERSE_REPEATS（既定3）で増やせます。Safari の長い旧版操作は通常と中央入力中の各3組に分け、組ごとにページを読み直します。ウィンドウがフォーカスを失った場合はその走行を除外します。

## 引数付きリンクの更新（#85）

同じコンパイラ試験から変更前後の開発 SDK でそれぞれ Release を生成します。`before` と `after` は空の作業先を指定します。SDK の照合は上記の手順に従います。Chrome は他の計測やビルドと重ねず、計時と呼び出し回数の検査を分けます。

```sh
test_links="$NAXUS_COMPILER/scripts/bootstrap/test-route-links.py"
python3 -B "$test_links" "$BASE_SDK" --save before
python3 -B "$test_links" "$NAXUS_SDK" --save after
python3 -B benchmarks/frontend/route_links.py before after "$CHROME" dom.json
python3 -B benchmarks/frontend/route_links.py before after "$CHROME" presentation.json --trace
python3 -B "$test_links" "$BASE_SDK" --existing before --chrome "$CHROME" --before
python3 -B "$test_links" "$NAXUS_SDK" --existing after --chrome "$CHROME"
```

各ホストが100行を持つ2ホストのうち、片方だけカウンターを更新します。3ルート、320ルートで同じ画面を再利用する場合、異なる320画面を順に試し、6巡で順序を交互に反転します。時計が1秒以上飛んだ組は両側を棄却し、理由を記録して同順で取り直します。

DOM は `click()` の直前から MutationObserver の通知までを各巡10回予熱後に30回測定します。画面提示は各巡3回予熱後に10回、CDP のマウス入力を送り、Chrome のトレースで [単一画面の計測](single_presentation.py) と同じ照合を使います。提示を対応付けられなかった操作は失敗として数えます。出力には各試行、中央値、p95、失敗数と配信した入口 JS の SHA-256 が含まれます。

再確認では `--cases distinct --rounds 12 --reverse` を指定すると、異なる320画面に絞り、変更後から開始して12巡できます。各巡の初回に取得したモジュール名と合計バイト数、提示が確認できた操作の入力待ち、イベント処理、DOM 通知後の時間も出力します。取得時間は更新の計時区間に含みません。

画面提示の計測では、最後の描画の通知を受け取るために計測後も1回クリックします。出力の `trailingClicks` にこの回数を記録します。計測対象は毎巡4〜13回目で固定し、照合に失敗した入力を後続の入力で補いません。同じ生成物を両方の引数に指定すると、同一条件での計測のばらつきも確認できます。
