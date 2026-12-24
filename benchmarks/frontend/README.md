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

React、Vue、Svelte、SolidJS は未導入です。表示・入力・選択範囲は同じ正解表を使用でき、購読通知を独立に記録できない機構では S05 を比較から外します。AI のトークン計測では同じ操作目的を再利用できます。試験用の確認操作を含むログをそのまま AI の使用量として扱いません。
