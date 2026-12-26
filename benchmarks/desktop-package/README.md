# M31.9　macOS のローカル導入試験

[編集ペインを分離できるメモ](../desktop-dock/README.md) を Apple Silicon Mac 用の Naxus Memo.app にまとめます。試験専用の第 1 版と第 2 版を作ります。ローカルのアドホック署名を使い、ネットワークへの送信や公証は行いません。試験版の番号は Naxus 自体の版と独立しています。

## ビルド

Apple Silicon Mac の GUI セッションで、開発 SDK、Command Line Tools、Metal、Python 3 を使います。リポジトリ直下から、新しい出力先を指定します。

~~~sh
export NAXUS_SDK=/absolute/path/to/development-sdk
export NAXUS_COMPILER="$PWD/../naxus/compiler"
dest="$PWD/out/desktop-package"
python3 -B benchmarks/desktop-package/build.py "$dest"
(cd "$dest/dist" && shasum -a 256 -c SHA256SUMS)
python3 -B benchmarks/desktop-package/check.py "$dest"
python3 -B benchmarks/desktop-package/isolation.py "$dest"
~~~

[ビルド手順](build.py) は専用の作業コピーだけを使います。出力先の environment.txt に SDK、コンパイラと環境の情報を、inventory.json に各版の入力・同梱ファイル・ZIP のハッシュ、動的リンク先、最低 OS を記録します。

- **アプリに含めるもの**　本体の実行ファイル、Info.plist、[メモのアイコン](icon.c)、自動生成した 48 件の見本、署名情報です。本文の読み書きなどに必要な Naxus の処理を実行ファイルにリンクします。
- **ビルドと検査で使うもの**　開発 SDK、Python、Clang、iconutil、codesign、ditto、検査スクリプトと試験データです。Web の依存パッケージ、コンパイラ、編集済みの試験文書、検査ログは同梱しません。
- **実行環境**　Mach-O のアーキテクチャと最低 OS を読み、Info.plist の最低 OS に反映します。システム以外への動的リンクや LC_RPATH があればビルドを止めます。OS と実行ファイルの対応は版ごとの記録で確認します。
- **署名と ZIP**　同梱物を配置してから codesign --force --sign - --timestamp=none で .app に署名し、codesign --verify --strict で検証します。[Apple のパッケージ手順](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution)に沿って ditto で .app ごと ZIP にします。ZIP の SHA-256 照合と、展開したアプリの署名検証は別に行います。

## 専用フォルダへの導入

~~~sh
mkdir "$dest/実機確認" &&
ditto -x -k "$dest/dist/Naxus-Memo-local-2-arm64.zip" "$dest/実機確認" &&
codesign --verify --strict "$dest/実機確認/Naxus Memo.app" &&
open -n "$dest/実機確認/Naxus Memo.app"
~~~

1. 左上に「試験文書 · 第 2 版」、一覧に 48 件が出ることを確認します。
2. 「01 京都の旅.txt」を開いて追記し、⌘S で保存します。分離した編集窓を閉じると再結合します。一覧側の窓を閉じるか ⌘Q で終了します。
3. Finder から同じ .app を開き直し、京都の文書をもう一度開いて追記を確認します。

[起動処理](package.m) は初回だけアプリの隣に Naxus Memo Documents を作ります。既存フォルダには見本を追加しません。削除した見本も復活しません。アプリ本体を入れ替えるときは同じ場所に展開します。別のフォルダへ .app だけを移動すると、移動先に別の試験文書が用意されます。アプリを削除しても編集した文書は残ります。

## 検査範囲

[導入試験](check.py) は毎回新しいフォルダで第 1 版 → 第 2 版 → 第 1 版 → 第 2 版の順に切り替えます。展開時と起動後に同梱内容と署名を検証します。アプリの --check は窓を表示せずに標準エディタと一覧を初期化し、最初の一覧取得が完了してから終了します。本文を開かず、版と起動結果だけを出力します。

更新後に要求した版と一致しない場合の復帰、同梱した見本の変更に対する署名検証、文書フォルダがシンボリックリンクだった場合の拒否も確認します。試験用の導入先から .app を削除し、編集・追加・削除済みの文書の状態を照合します。更新と復帰を行うのは検査スクリプトです。アプリ本体に自動更新機能はありません。

[追加の隔離試験](isolation.py) は sandbox-exec がある Mac で、指定した SDK とコンパイラの読み取りを子プロセスだけに禁止します。対照の読み取りが失敗することを確認し、別の作業ディレクトリから 2 版の初回起動を試します。SDK 未導入の別の Mac、ダウンロード後の Gatekeeper、Developer ID 署名、公証、Windows と Linux は別途検証します。
