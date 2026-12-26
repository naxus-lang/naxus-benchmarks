# M31.2　macOS の独立 2D 描画比較

Apple Silicon、macOS 14 以降の GUI セッション、Metal、Command Line Tools、Python 3.9 以上、Naxus 開発 SDK を使います。リポジトリ直下で実行します。検証用ウィンドウが手前に出ます。マウス操作は下のウィンドウに届きます。ほかの高負荷試験と時間を分け、画面、倍率、電源条件を維持します。

~~~sh
export NAXUS_SDK=/absolute/path/to/development-sdk
probe=benchmarks/desktop-graphics
dest=out/m312/run-01
mise exec -- python3 -B "$probe/test_summary.py"
mise exec -- python3 -B "$probe/run.py" "$dest" --measure
mise exec -- python3 -B "$probe/summary.py" "$dest" > "$dest/summary.json"
~~~

出力先には未使用のパスを指定します。--measure を省くと画面外照合とウィンドウ寿命試験で止まります。集計だけを再実行する場合は最後の行を使います。SDK のチェックサム、Release のリンク先、対象ソースのハッシュ、画面情報、電源、終了コードは出力先に残ります。

## M31.2 の選択

macOS の独自 2D 描画には **E 方式**を基本として採用します。E は GPU 上に描画結果を保持し、変更された領域だけを描き直します。表示先の IOSurface には毎回可視範囲全体を合成します。D は同じ表示経路で再利用の効果を比較するための対照です。冒頭のコマンドは従来の A〜D の比較を再現します。E を含める場合は [C・D・E の実行手順](#e-領域を再利用する追加試験)を使います。

## 方式

main.nx が文字列、矩形、色、スクロール量、サイズ、文字更新を決めます。host.nx はこの試験だけの C ABI です。macOS 側は文字列を呼び出し中に複製し、Core Text で幅に収まる先頭のクラスタ列を配置します。全方式が同じ CTLine を使う条件で、行高 28 pt、システムフォント 16 pt、背景は白です。表示範囲の外に最大上下 4 行の既存データを保持し、先読みはしません。A〜D は幅や倍率が変われば全行、文字が変われば該当行を破棄します。

|方式|文字|矩形・合成|
|---|---|---|
|A|毎回 CTLineDraw|Core Graphics|
|B|透明な行画像を作って CGImage として再利用|Core Graphics|
|C|B と同じ手順で作った画素を共有メモリのテクスチャに書き込んで再利用|Metal|
|D|C と同じ行画像と転送|Metal → IOSurface → CALayer|
|E|D と同じ生成手順で更新行だけを転送|Metal の領域再利用 → IOSurface → CALayer|

D では C のシェーダー、行画像、矩形を使用し、描画先を IOSurface に対応する Metal テクスチャに変更します。Flutter の macOS 用 [FlutterSurface](https://github.com/flutter/flutter/blob/master/engine/src/flutter/shell/platform/darwin/macos/framework/Source/FlutterSurface.mm) と [FlutterSurfaceManager](https://github.com/flutter/flutter/blob/master/engine/src/flutter/shell/platform/darwin/macos/framework/Source/FlutterSurfaceManager.mm) の構成を参考にした独立実装です。Flutter 本体を含みません。

同一メインスレッドでサイズを検査し、GPU へのスケジュール後に CALayer の寸法と内容を同じトランザクションで反映します。別スレッドで描画結果を待つ Flutter の ResizeSynchronizer や提示予定時刻に合わせる遅延処理は含みません。画面に設定中の面は再利用せず、予備面を最大 3 枚保持します。GPU 完了と IOSurfaceIsInUse の両方を確認して再利用し、サイズ変更で不一致の予備面を捨てます。送信中のテクスチャはコマンドバッファが保持します。

A と B は CALayer を無効化して同期的に描き直します。C は CAMetalLayer を使い、コマンドバッファが送信済みのテクスチャを保持します。いずれも表示領域全体を毎回合成します。B と C の差には描画面の取得、転送、同期と提出方法の違いも含まれます。HTML、CSS、共通 UI IR、UI ランタイムは使いません。

## 検証と操作列

1. verify.m が 1 倍と 2 倍で各 290 枚、1 倍への復帰で 1 枚を照合します。A の矩形、背景、クリップ、各完全表示行の文字画素を検査し、B・C・D は A と全 BGRA 成分を比較し、D の IOSurface の実画素を読み戻して C と完全一致することも確認します。許容差は各成分 1 です。編集、復帰、保持行の再利用、幅・倍率変更時の再生成も検査します。
2. window.m が方式ごとに実ウィンドウを 3 回開閉し、初回に最小化・復帰します。終了時にフレーム予約を解除し、送信済みの処理を待って、弱参照、行、処理中の送信、予約、終了後の描画通知を検査します。提示通知はフレームの記録のみを参照します。
3. 標準の時間測定は ABDC、BCAD、CDBA、DACB を 2 周、メモリは同じ順で 1 周します。旧 ABC の記録も summary.py で再集計できます。1 方式 1 試行ごとに新しいプロセスを使います。

|phase|枚数|操作|
|---|---:|---|
|0|1|720 × 420 pt で初回描画|
|1|24|4 pt 刻みで予熱|
|2|36|位置を先頭に固定して 5 行目の文字を切り替え|
|3|96|既出範囲を 6 pt 刻みで 3 往復|
|4|120|112 pt から 28 pt 刻みで進行。最初の 1 枚は前区間の保持範囲と重なる|
|5|12|先頭付近へジャンプし、720 × 420 から幅を 32 pt、高さを 8 pt ずつ縮小|
|6|1|初期状態へ復帰|

## 記録の読み方

- 各 CSV の META は画面 ID、論理幅・高さ、最大 Hz、Metal 初期化、うちライブラリとパイプラインの準備時間、最大 RSS バイト数、画面数です。続く行はフレーム別の計測です。時間は ms、絶対時刻は Core Animation のホスト時計を使います。
- startup は親のプロセス起動要求直前から初回提出までです。OS やドライバーのキャッシュは消しません。request は CADisplayLink のコールバック開始、submit は CATransaction の flush 復帰、cpu はこの間の経過時間で、待機やリサイズ処理も含みます。target と period は表示リンクの予定時刻と周期です。
- raster は行画像生成、upload はテクスチャ生成と書き込み、bytes は書き込んだ画素のバイト数、wait は C の nextDrawable、D・E の描画面選択と確保の時間です。D・E の scheduling は GPU スケジュールまでの待機時間です。surfaceID は IOSurface の識別子、reused は再利用、busy は使用中のため再利用を見送った候補数、surfaces は保持面数です。gpuStart、gpuEnd、completed、presented は Metal 専用です。notified が 0 なら提示通知未受信、通知済みで presented が 0 なら未提示または破棄です。提示通知は C のみ対応します。A・B・D・E の 0 は未計測です。
- 計時の集計では非可視フレームを除きます。間隔は同じ試行・区間内の隣り合う可視フレームだけを使い、提示時刻 0 をまたぎません。counts に欠測、時刻が進まない場合、非可視数を残します。summary は全試行の標本をまとめた中央値と昇順 ceil(0.95 × n) 番目、最大値です。trials に各試行の標本数と要約があります。
- メモリは専用試行のスクロール中の RSS 中央値とプロセス最大 RSS を集計します。GPU 全体や WindowServer の使用量は含めません。

## WindowServer の追加観測

macOS 14.4 以上で、時間・メモリの本測定が終わった後に独立して実行します。

~~~sh
obs=out/m312/observe-01
mise exec -- python3 -B "$probe/observe.py" "$obs" --run
mise exec -- python3 -B "$probe/observe.py" "$obs"
~~~

--run は未使用ディレクトリへ別ビルドを作り標準では A〜D を各 4 回試します。省略時は保存済みの CSV と err から observation.json を再生成します。検証ビルドだけに ScreenCaptureKit をリンクし、プロセスとウィンドウの ID が一致した試験窓 1 枚だけを対象にします。利用できなければ停止し、デスクトップ全体の取得に切り替えません。音声、カーソル、画像を保存しません。

図形と同じ描画先にフレーム番号 9 ビットとその反転を描き、両端の色と反転の一致で判別します。各 err の OBS はフレーム番号と SCStreamFrameInfoDisplayTime をホスト時計の ms に変換した値です。負の番号は識別できない試料です。重複を除いた番号を集計し、未観測を欠落として残します。ストリームの取りこぼしや合成の影響があるため、未観測を画面のフレーム破棄と断定できません。物理パネルの表示や試験窓全体の画質を証明する試験でもありません。

画面構成が変わると通常の再集計は停止します。変更前の完全なメモリ試行だけを再集計する場合に限り、summary.py に --memory-rounds 3 のように採用する先頭からの巡数を明示し、除外した巡と理由を記録します。時間試行と採用した全メモリ試行の画面一致は引き続き検査します。

観測ビルドではストリームを停止後、通常の検査に加えて最大約 1 秒間、窓の弱参照の消滅を待ちます。残存時は OBS_WINDOW_RETAINED を記録し、子プロセスが終了コード 4 を返します。専用の observe.py はこの場合に限り後続試行を続け、寿命検査の失敗を trials の exit_code に残します。観測結果を通常ビルドの寿命合格の根拠には使いません。

## E 領域を再利用する追加試験

E は D と同じ IOSurface と CALayer を使います。描画面の取得、描画、表示の反映を分け、画面外の Metal テクスチャに文字と矩形を合成した結果を行ごとに保持します。比較は C、D、E の 3 方式です。A は画素照合の基準として引き続き使います。

~~~sh
probe=benchmarks/desktop-graphics
dest=out/m312/regions-01
mise exec -- python3 -B "$probe/test_summary.py"
mise exec -- python3 -B "$probe/run.py" "$dest" --regions --measure
mise exec -- python3 -B "$probe/summary.py" "$dest" > "$dest/summary.json"
obs=out/m312/regions-watch-01
mise exec -- python3 -B "$probe/observe.py" "$obs" --regions --run
~~~

- 同じ SDK と入力で CDE、DEC、ECD、EDC、CED、DCE を計時 2 周、メモリ 1 周、観測は先頭 3 巡のみ実行します。通常の計測も内蔵画面があるときはそこに置きます。旧 ABC・ABCD の集計は維持します。
- E の保持領域は最大可視行数と上下 4 行分です。標準操作では 24 行を確保し、文書の行番号を 24 で割った余りを格納位置にします。先読みはしません。表示範囲が末尾をまたぐときだけ 2 枚の長方形で合成します。行ごとの転送元は描画命令の記録後に手放し、Metal のコマンドバッファが必要な間だけ保持します。提出順、資源の依存関係の追跡、同じキュー上での処理を前提にしています。
- E は変更した帯の古い画素を白で消してから、同じシェーダーで文字と矩形を描きます。表示先には毎回全面を合成します。部分更新の対象は画面外の領域です。変更が生じたフレームでは、保持領域を読み書きする描画パスが 1 回増えます。
- 行の配置は左寄せ、固定の行高と文字サイズ、単一行の先頭部分の表示に限定します。幅の縮小時は Core Text の区切り位置が同一の行だけを再利用します。拡大時はクリップ解除で見える画素に備えて破棄します。倍率変更、保持領域の確保し直しでも再生成します。可変の部品配置、折り返しによる行高変更、共通 UI IR、コンパイラによる最適化は試験対象外です。
- 追加 CSV 項目は patched（書き直した行数）、pieces（最終合成の長方形数）、storeBytes（保持領域の論理バイト数）、reflow（縮小時に区切り位置を再確認した回数）です。bytes は行画像の書き込み量のみです。保持領域への GPU 内部の読み書き、IOSurface の容量や転送は含みません。
- 画面外では標準の 581 枚を D と E で完全一致させ、別の 96 枚で C と E の拡大、縮小、スクロールの飛び、倍率変更を照合します。寿命試験ではストリームを有効にしません。
- 観測用の番号は本文左の矩形と文字の間、x=32〜38 pt、y=56〜176 pt に縦に配置します。SIZE は番号、時刻、ストリームから得た本文の幅と高さです。番号 277〜289 に対して取得した各画像の寸法と操作列を照合し、反復を含む取得数と不一致を記録します。読めない番号や取得できなかった画像は別扱いです。画素の保存や物理パネルの測定は行いません。

## M31.12　開発 SDK の Naxus Graphics

macOS の GUI セッションで実行します。出力先には存在しないディレクトリを指定します。性能は測りません。

~~~sh
export NAXUS_SDK=/absolute/path/to/development-sdk
mkdir -p out
bash benchmarks/desktop-graphics/sdk/run.sh out/m3112
~~~

[実行手順](sdk/run.sh) は SDK のチェックサムを検査し、Debug・Release それぞれのアーカイブからウィンドウと描画のオブジェクトを取り出します。共通ヘッダーは C11 単独でも検査します。既存の main.nx と host.nx を使用し、[試験ホスト](sdk/probe.m) が標準の入力欄を配置する代わりに描画用レイヤーを取り付けます。旧 GPU 試作、UI ランタイム、HTML・CSS はリンクに不要です。

- 画面外では 1 倍と 2 倍で各 290 枚の IOSurface を読み戻し、A の全面描画と全画素を照合します。固定の行ごとに文字列の表示末尾と編集状態をキーにします。実際の再描画コールバック数と再利用時のテクスチャの同一性を検査します。
- 範囲外の要求と 2 行目の描画失敗では直前の内容を保持し、再試行で全行を描き直します。停止後は描画要求を拒否します。
- 実窓ではスクロール位置と編集をプログラムから与え、AppKit の寸法変更通知を通します。GPU 完了、レイヤーの内容、終了後の弱参照を検査します。物理ディスプレイへの提示と手動操作は対象外です。
