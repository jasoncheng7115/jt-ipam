# セキュリティポリシー

セキュリティは jt-ipam にとって初日からの要件です。すべてのモジュールとすべての
プルリクエストを **OWASP Top 10:2025** のチェックリストに照らして確認し、
公開前には必ず OWASP ZAP のベースラインスキャンを新規の指摘ゼロで通すことを
リリースの条件としています。

English: [SECURITY.md](SECURITY.md) · 繁體中文: [SECURITY_zh-TW.md](SECURITY_zh-TW.md)

## サポート対象のバージョン

セキュリティ修正を受けるのは最新リリースだけです。報告の前にアップグレードしてください。
リリースの頻度が高く、修正は古い版へのバックポートではなく新しいリリースとして提供されます。
`v0.6.8` 以降のリリースにはタグ（`vX.Y.Z`）が付いています。

## 脆弱性の報告

**公開の issue に書かないでください。**

- GitHub：[Security タブ](https://github.com/jasoncheng7115/jt-ipam/security)の「Report a vulnerability」（非公開の報告）
- メール：service@jason.tools

影響を受けるバージョン、再現手順、影響範囲を添えてください。3 営業日以内の受領連絡を目標とし、
確認できた問題は 7 日以内に修正版をリリースし、GitHub セキュリティアドバイザリを公開することを目標とします。

## セキュリティアドバイザリ

公開済みのアドバイザリ：https://github.com/jasoncheng7115/jt-ipam/security/advisories

新しいリリースで修正した、実際に悪用できる問題ごとに、修正版のリリース後にアドバイザリを公開します。
純粋な強化や jt-ipam に影響しない依存パッケージの更新はリリースノートにだけ記載します。

## 主要な対策

- TLS は必須です（nginx のリバースプロキシ、または uvicorn の自己署名）。
- 機密情報（DNS の資格情報、SNMP、API トークン）はアプリケーション層で暗号化し、
  1 件ずつ AES-GCM の関連データで用途に結び付けます。パスワードは argon2id です。
- 二要素認証（TOTP）は管理者または全員に必須にでき、1 回限りのリカバリーコードがあります。
  同じ認証コードは二度使えません。
- サーバー側のセッション：更新用トークンは HttpOnly・SameSite=Strict の cookie にだけ置き、
  発行のたびに入れ替えて再使用を検知します。ログアウト・無効化・管理者による取り消しは即時に反映し、
  開いているコンソールは 30 秒以内に終了します。
- 外向きの接続：HTTP は接続の時点で、それ以外のプロトコルは接続前に確認します（クラウドのメタデータ、
  リンクローカル、予約済みアドレスは遮断。コンソールはループバックにも接続しません）。
- 監査イベントは SHA-256 で連鎖させ、データベースでは追記のみ、外部にアンカーし、
  エクスポートや機密の表示も記録します。
- 毎日のバックアップはパスフレーズで暗号化できます。
- ISO/IEC 27001:2022 と ISO/IEC 42001:2023 のどの管理策に対応し、各項目をどう確認するかは
  [docs/COMPLIANCE_ja.md](docs/COMPLIANCE_ja.md) にあります。

## 受容しているリスク（代替の統制つきで明記）

以下は、不釣り合いなコスト（たとえば UI フレームワークの全面的な入れ替え）無しには
取り除けない既知のスキャナ指摘です。監査上の透明性のためにここに残します。いずれも
周囲の統制によって実質的に無害化されています。

### CSP の `style-src 'unsafe-inline'`（ZAP ルール 10055 が *Medium* と判定）

- **取り除けない理由：** フロントエンドは Vue 3 + Naive UI です。Vue の `v-show`、
  動的な `:style` バインディング、Naive UI のフローティング要素の位置決めは、いずれも
  インラインの `style="…"` **属性**を出力します。CSP にはインラインの style *属性* を
  nonce やハッシュで許可する手段がありません（nonce とハッシュが効くのは `<style>`
  ブロックだけです）。しかも nonce を付けるとブラウザは `'unsafe-inline'` を*無視*するため、
  アプリ内のすべての `v-show` / `:style` が壊れます。これは CSP 自体の制約であり、
  主要な Vue / React のコンポーネントライブラリ（MUI、Angular Material など）に共通します。
- **実際のリスクが低い理由（代替の統制）：**
  - `script-src 'self'`（スクリプトには `unsafe-inline` を与えていません）→ 注入された
    CSS から JavaScript を実行することはできません。
  - `img-src 'self' data: blob:` と `connect-src 'self'` → 注入された CSS からデータを
    持ち出すことはできません（属性セレクタと外部画像を組み合わせる古典的な手口は
    遮断され、外部のオリジンには到達できません）。
  - 出力は Vue が自動的にエスケープするため、そもそも注入の入口がありません。
  - Naive UI の config provider で `inline-theme-disabled` を有効にし、テーマの
    スタイルをインライン属性から `<style>` ブロックへ移して、インラインの面積を
    最小化しています。
- **正味の影響：** 最悪でも見た目の CSS を書き換えられる程度で、コードの実行や
  データの窃取には至りません。`deploy/zap-baseline.conf` で管理しています。

## リリースの関門

リリースのたびに ZAP スキャンを実行し（HTTP と、公開のリバースプロキシ越しの両方）、
上記の記録済みベースライン（`deploy/zap-baseline.conf`）を超える指摘が**無いこと**、
つまり High / Medium / Low のいずれも新規ゼロであることを条件としています。

CI でもプッシュのたびに、実際の nginx 設定と本番ビルドのフロントエンドに対して ZAP の
ベースラインスキャンを実行し、ベースライン以外の警告が 1 つでもあれば失敗にします。

セキュリティ上の問題かどうか判断がつかない場合も、非公開でご報告ください。こちらで
切り分けます。

## ソフトウェア部品表（SBOM）

各サイトは、実際に動いている内容の CycloneDX 1.5 SBOM をダウンロードできます：「管理 > バージョン情報」の
「SBOM をダウンロード」、または `sudo /opt/jt-ipam/scripts/jt-ipam.sh sbom`。このホストにインストールされている
Python パッケージ（バックエンドの依存関係は最低バージョンの指定のため、pip が実際に入れたものはリリース時より
新しい場合があります）と、画面に組み込まれた npm パッケージを含みます。バージョンタグごとに CI がリリース
ビルドの SBOM を生成し、CycloneDX 1.5 スキーマで検証したうえで GitHub Release に添付します。

## リリースごとのセキュリティ検査レポート

1.0.44 以降、すべての GitHub Release に `jt-ipam-security-<バージョン>.md`（英語。繁体字中国語は `_zh-TW`）を添付します。自動検査と
テストの結果、受け入れた依存パッケージの項目とその期限、ZAP と CodeQL の結果、OpenAI Codex による AI ソースコードレビュー、
公開済みアドバイザリごとの回帰テスト、検査していない範囲を記載します。リリースしたコミットの CI 結果から `security/report.py` が
作成します。これはプロジェクト自身による検査であり、認証ではありません。

<a id="scan-scope"></a>
## ソースコードスキャンの範囲

第三者によるソースコード解析（SAST）の設定用です。以下のパスは製品のソースコードではなく、スキャンしても誤検知が増えるだけです：

- **テストコード**：意図的に偽の認証情報、トークン、攻撃文字列を含みます：`backend/tests/`, `frontend/e2e/`, `frontend/src/**/__tests__/`, `scripts/tests/`
- **テスト用ターゲットとインストールの関門**：模擬機器と新規インストール / アップグレードの検証。開発機でのみ実行します：`scripts/*-test-target/`, `scripts/router-test-targets/`, `scripts/kerberos-test-kdc/`, `scripts/test-fresh-install.sh`, `scripts/test-upgrade.sh`, `scripts/test-install-scenarios.sh`, `scripts/smoke-test.sh`, `scripts/upgrade-fixture.sql`
- **サードパーティのコード**（guacamole-common-js）：コンポーネントの脆弱性は SBOM と Dependabot で扱います：`frontend/src/vendor/`
- **ドキュメントサイト**（GitHub Pages）とスクリーンショット：`docs/`
- **開発・リリース用ツール**：サービスもインストールスクリプトも実行しません：`scripts/publish/`, `frontend/scripts/`, `scripts/ci.sh`, `scripts/dev.sh`, `scripts/docs-shots.mjs`, `scripts/gen-compliance-docs.py`, `scripts/check-md-bold.py`, `scripts/demo_dataset.py`, `scripts/gen_floorplan.py`
- **依存関係のロックファイル**：`frontend/pnpm-lock.yaml`

**常にスキャン対象**：`backend/app/`、`backend/alembic/`（マイグレーションは顧客のデータベースで実行されます）、`frontend/src/`（上記のパスを除く）、`agent/`、`deploy/`（Dockerfile を含む）、`scripts/` 配下のインストール / アップグレード / バックアップ / 同期スクリプト（`jt-ipam.sh`、`bootstrap.sh`、`jt-ipam-upgrade.sh`、`jt-ipam-sync.py`、`jt-ipam-backup.sh`、`run-backend.sh`、`sql/`、`guacd/` など）、そして `.github/workflows/`。

同じリストは `sonar-project.properties`（SonarQube。テストコードは tests として扱います）、`.semgrepignore`（Semgrep）、`.snyk`（Snyk Code）、`backend/pyproject.toml` の `[tool.bandit]`（Bandit。`-c pyproject.toml` を付けて実行。`backend/` をスキャンするため、その中のテストだけを除外）、`.gitattributes`（GitHub linguist）にもあります。Checkmarx のようにツール側のサーバーで設定するものはリポジトリに置ける設定ファイルがないため、上の表のとおり設定してください。本プロジェクトの GitHub CodeQL はテストコードを含めすべてスキャンします。`backend/tests/test_scan_exclusions.py` は、各ファイルが一致しないとき、除外したパスが存在しなくなったとき、製品のソースコードが除外されたときに失敗します。
