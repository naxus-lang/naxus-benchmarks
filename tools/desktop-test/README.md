# Desktop UI 自動試験 CLI

Naxus の Desktop プロジェクトを専用プロセスで起動し、入力、ボタン操作、表示待ち、検証を JSON Lines で実行します。画面固有の操作と期待値は呼び出し側に置きます。初版の対象は macOS の開発 SDK で生成した単一ウィンドウのアプリです。

## 使い方

macOS の GUI セッション、Python 3.9 以上、Command Line Tools と開発 SDK を用意します。以下は naxus-benchmarks 直下から実行します。

~~~sh
export NAXUS_SDK=/absolute/path/to/development-sdk
export NAXUS_COMPILER="$PWD/../naxus/compiler"
python3 -B tools/desktop-test/test_desktop.py
python3 -B benchmarks/desktop-edit/automation.py
~~~

最後のコマンドは試験用プロジェクトを生成し、[標準版と独自版の共通シナリオ](../../benchmarks/desktop-edit/search.jsonl)、[2 欄のフォーカス移動](../../benchmarks/desktop-focus/focus.jsonl) を実行します。冒頭の出力先に native と two-fields/native が残ります。既存の main.nx を持つプロジェクトでも以下のように実行できます。

~~~sh
python3 -B tools/desktop-test/desktop_test.py /path/to/native benchmarks/desktop-edit/search.jsonl
~~~

ファイルを省略すると標準入力で操作できます。次の例は入力欄が一つの都市検索で「京」の検索結果を確認します。ready を受け取ってから、1 行ずつ応答を待つ使い方もできます。

~~~sh
python3 -B tools/desktop-test/desktop_test.py /path/to/native <<'JSONL'
{"command":"focus","selector":"input"}
{"command":"fill","selector":"input","text":"京"}
{"command":"wait","selector":"li","condition":"count","expected":2}
{"command":"click","selector":"button","name":"検索条件をクリア"}
{"command":"wait","selector":"input","condition":"textEquals","text":""}
{"command":"quit"}
JSONL
~~~

## 操作

Web の naxus debug と同種の操作名を使います。Desktop には独自の対象指定と起動手順があり、通信の互換性はありません。

- selector は input、button、li、h1、p、label です。入力欄以外は name で表示文字列の完全一致、すべての対象は index で一致した中の 0 始まりの順番を指定できます。操作のたびに現在の部品を検索します。複数一致のまま変更操作を実行すると失敗します。
- id は省略すると行番号です。同じ実行中に番号を再使用できません。各行の timeoutMs は 1〜30000、既定は 5000 です。変更前に対象の表示、有効状態、可視部分の中央のヒットテスト、更新予約の消化を待ちます。操作を送った後の自動再送はありません。
- 先に focus を送り、意図した入力欄に移動します。入力中に対象がフォーカスを失うと停止します。入力値と画面の確認には wait を使います。

| command | 操作 |
|---|---|
| find / inspect | 一致件数を取得します。1 件なら表示・有効・フォーカスなどの状態を返します。inspect は 1 件になるまで待ちます。ただし複数一致はエラーです。 |
| focus / click | 入力欄へフォーカスを移すか、ボタンの performClick を呼びます。物理マウスの押し下げ・移動・解放は再現しません。 |
| fill | text で全文を置換します。 |
| press | key に英小文字 1 字、ArrowLeft、ArrowRight、ArrowUp、ArrowDown、Space、Enter、Escape、Tab、Backspace、Delete を指定します。Shift+ を付けられます。 |
| type | text の英小文字を 1 キーずつ送ります。 |
| compose / commit / cancelComposition | text を未確定にする、指定した text で確定する、未確定部分を空文字に置換する操作を合成します。 |
| resize | width と height は 100〜4096 pt です。 |
| assert / wait | 条件を即座に判定するか、更新予約がなく条件を満たすまで観測を繰り返します。 |
| diff | 累積 Action 数 actions と前回の diff からの増分 actionDelta を取得します。 |
| quit | 試験窓を閉じ、通知の追加、部品、購読、出力接続、更新予約の残りとプロセス終了を検査します。正常な EOF でも同じ処理をします。 |

condition は attached、absent、visible、focused、enabled、composing、committed（未確定範囲なし）、ime（Apple 日本語入力が有効）、anchorVisible（変換の入力矩形の左端が欄内）、textEquals（text と一致）、selection（expected が UTF-16 の [開始, 長さ]）、count（expected 件）、actions（selector を省き累積回数を expected に指定）です。応答の pending は画面更新の予約数です。

## OS の IME を通す試験

~~~sh
python3 -B benchmarks/desktop-edit/automation.py --ime --release
~~~

[IME シナリオ](../../benchmarks/desktop-edit/ime.jsonl) は Apple の日本語ローマ字入力を選択した状態で実行します。キーボードとマウスの操作が途切れるのを待って専用窓を前面に出します。入力ソースの設定は変更しません。候補の順序や変換学習により結果は変わり得ます。フィールド内の候補位置を検査します。OS の候補パネル自体の表示は観測していません。

通常モードはアプリ内の合成イベントと編集メソッドを使います。--ime では fill、compose、commit、cancelComposition を拒否し、仮想キーの押下と解放を専用プロセスのイベントキューに送ります。別アプリへのキー送信やシステム全体へのイベント投稿は行いません。外部のキー押下や左クリックが試験窓に混入した場合は停止します。デスクトップが操作中の場合や日本語入力が無効の場合は未成立です。入力方式が違っても合格になるのを防ぐため、シナリオで未確定範囲と実際の表示を確認します。

## 結果と制約

- 起動ごとに一時ディレクトリを分け、標準エラーにその場所と SDK の識別情報を表示します。標準出力と trace.jsonl に応答を記録します。手順が失敗すると最初のエラーで停止し、終了コードは非ゼロです。アプリの標準出力は捨て、CLI の記録に本文や送ったキーを含めません。シナリオ自体とアプリの標準エラーには文字列が含まれ得るため、テスト用データを使ってください。
- [CLI](desktop_test.py) が SDK の検査後に main.nx をコンパイルし、生成した IR を変更せずに [テスト用ホスト](host.m) とリンクします。通信には子プロセスの入出力用パイプを使います。通常ビルドに操作経路は追加しません。既存の .app への接続や任意の OS アプリの操作には対応していません。
- --release はホストと生成モジュールのリンク時に最適化を有効にします。[都市検索の比較](../../benchmarks/desktop-edit/automation.py) は開発 SDK の `NX_UI_PAINT_STAGE=3` と `4` を使います。外部の試験用アダプターを指定する場合は --input-header と必要な数の --source を指定します。すべてローカルでコンパイル・実行するため、信頼するプロジェクトとソースを使います。
