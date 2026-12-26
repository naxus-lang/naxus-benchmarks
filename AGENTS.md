# naxus-benchmarks

実行はこのリポジトリの [README](README.md) と mise に従います。

依頼に合う共有スキルだけを `../naxus-docs/.agents/skills/<名前>/SKILL.md` から開きます。隣接配置でない場合は次のリンクを使います。

[naxus-benchmark](https://github.com/naxus-lang/naxus-docs/blob/main/.agents/skills/naxus-benchmark/SKILL.md) · [naxus-verify-change](https://github.com/naxus-lang/naxus-docs/blob/main/.agents/skills/naxus-verify-change/SKILL.md) · [naxus-update-docs](https://github.com/naxus-lang/naxus-docs/blob/main/.agents/skills/naxus-update-docs/SKILL.md)

開始・再開時は [技術課題一覧](https://github.com/naxus-lang/naxus-docs/blob/main/issues/README.md)（隣接時は `../naxus-docs/issues/README.md`）から関連課題だけを確認し、通常検索から archive を除外します。解決時は [並行作業の手順](https://github.com/naxus-lang/naxus-docs/blob/main/development/parallel.md)に従い、同じ作業で終了日と検証根拠を記録します。naxus-docs 直下で `python3 scripts/issues.py sync` を実行して archive へ移し、参照を更新して `python3 scripts/check-links.py` で確認します。

機能や境界を変更する時は [領域別のレビュー基準](https://github.com/naxus-lang/naxus-docs/blob/main/architecture/README.md)（隣接時は `../naxus-docs/architecture/README.md`）から担当領域だけを確認します。構成比較は [naxus-architecture-review](https://github.com/naxus-lang/naxus-docs/blob/main/.agents/skills/naxus-architecture-review/SKILL.md)、防御設計・依存照合は [naxus-security-review](https://github.com/naxus-lang/naxus-docs/blob/main/.agents/skills/naxus-security-review/SKILL.md) を使います。進行中の実装は次の区切りで参照します。
