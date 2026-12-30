# jt-ipam のコアデータモデル

> English: [DATA_MODEL.md](DATA_MODEL.md) · 繁體中文版：[DATA_MODEL_zh-TW.md](DATA_MODEL_zh-TW.md)

> バックエンド：SQLAlchemy 2.0（async）+ PostgreSQL 16 + Alembic。`inet` / `cidr` / `macaddr` / `citext` / `jsonb` といったネイティブ型を使います。主キーは原則 UUID です（件数が多いもの、連鎖するログのテーブルのみ `bigint`）。
>
> この文書は**現在の**モデルを追っています。`backend/app/models/` の ORM から起こしたもので、マイグレーションは `backend/alembic/versions/` にあります。エンティティごとに、意味のある関連と外部キーを中心に記述しており、すべての列を列挙してはいません。

---

## 1. ER 図（コア）

```mermaid
erDiagram
    CUSTOMER ||--o{ SECTION : owns
    CUSTOMER ||--o{ SUBNET : owns
    CUSTOMER ||--o{ DEVICE : owns
    CUSTOMER ||--o{ IP_ADDRESS : owns
    CUSTOMER ||--o{ LOCATION : owns

    SECTION ||--o{ SECTION : "parent_id (self-ref)"
    SECTION ||--o{ SUBNET : contains

    SUBNET ||--o{ SUBNET : "master_subnet_id (nesting)"
    SUBNET ||--o{ IP_ADDRESS : contains
    SUBNET }o--o| VLAN : vlan_id
    SUBNET }o--o| VRF : vrf_id
    SUBNET }o--o| LOCATION : location_id
    SUBNET }o--o| SCAN_AGENT : scan_agent_id

    IP_ADDRESS }o--o| DEVICE : device_id
    IP_ADDRESS ||--o{ IP_HOSTNAME_OBSERVATION : "per-source hostnames"
    IP_ADDRESS ||--o{ IP_CHANGE_LOG : history
    IP_ADDRESS ||--o{ NAT_TRANSLATION : "src/dst"

    DEVICE }o--o| RACK : rack_id
    DEVICE }o--o| LOCATION : location_id
    DEVICE ||--o{ DEVICE_PORT : has
    DEVICE ||--o{ DEVICE_POWER_PORT : has
    RACK }o--o| LOCATION : location_id

    DEVICE_PORT ||--o{ CABLE_TERMINATION : terminates
    CABLE ||--o{ CABLE_TERMINATION : "side A/B"
    DEVICE_POWER_PORT }o--o| POWER_OUTLET : outlet_id
    POWER_OUTLET }o--o| POWER_FEED : feed_id
    POWER_FEED }o--|| POWER_PANEL : panel_id

    USER ||--o{ USER_GROUP_MEMBER : member
    GROUP ||--o{ USER_GROUP_MEMBER : member
    PERMISSION }o--o| USER : principal
    PERMISSION }o--o| GROUP : principal

    AUDIT_LOG ||--o{ AUDIT_LOG : "prev_hash chain"
    ENCRYPTED_SECRET ||--|| OBJECT_REF : binds
```

---

## 2. IPAM のコア

### 2.1 `customers`：管理組織/テナント
顧客（管理組織）は jt-ipam における所有の起点です。phpIPAM がセクションとサブネットだけを扱うのに対し、jt-ipam では**セクション・サブネット・IP アドレス・機器・拠点・仮想化クラスタ・VLAN** に `customer_id` の外部キーが付きます。顧客による絞り込みは IP の関連付けの連鎖にも効きます（たとえば同じ顧客の VM にしか IP を紐づけない、など）。

- `name`（一意のスラッグ）、`title`（表示名）、`description`、`contact`、`email`、`phone`、`address`。

### 2.2 `sections`
最上位のグループです。入れ子にするための自己参照 `parent_id`（SET NULL）、`strict_mode`、`display_order`、任意の `customer_id` を持ちます。

### 2.3 `subnets`
- `section_id`（CASCADE、必須）、`master_subnet_id`（自己参照の入れ子）、`cidr`（ネイティブの `cidr`）。
- `vlan_id`、`vrf_id`、`location_id`、`customer_id`、`gateway`（`inet`）、`dns_servers`（カンマ区切り）。
- `is_pool`、`is_full`、`threshold_pct`（使用率の警告）、`auto_dns`（予約済みで現在は未使用：jt-ipam は DNS サーバーに書き込みません）。
- `archived_at`：非 NULL はアーカイブ済みを意味します。データは保持したまま非表示になり、スキャンもされず、重複チェックの対象からも外れます（配下の IP も併せて非表示になります）。
- **スキャン**：`scan_enabled`、`scan_method`（`text[]`、既定は `{icmp}`）、`scan_agent_id`（FK → scan_agents。設定されていれば、ローカルホストではなくそのエージェント経由でスキャンします）、`scan_scope`（`auto`・`all`・`known`・`ranges`、既定 `auto`。CHECK 制約 `ck_subnets_scan_scope`）。`auto` では 4,096 アドレスを超えるサブネットにスキャン計画が渡されます：既知のアドレスは毎周、残りはバックグラウンドで探索（`services/scan_plan.py` 参照）。
- `custom_fields`（jsonb）。`cidr` には GiST の索引があります。

### 2.4 `ip_addresses`
- `subnet_id`（CASCADE）、`ip`（`inet`）、`(subnet_id, ip)` に一意制約、`ip` に GiST の索引。
- `hostname`（解決済みの実効値）、`description`、`owner`、`note`、`state`（`active`/`reserved`/`offline`/`dhcp`/`used`）、`customer_id`、`device_id`。
- **MAC とスイッチ上の位置**：`mac`（`macaddr`）、`mac_source`（どのソース由来か。ARP の優先順位に使います）、`switch_port`、`switch_port_confident`（FDB から導出。複数の MAC を抱えるアップリンクやトランクのポートでは false）。
- **探査とスキャン**：`exclude_from_ping`、`excluded_probes`（`text[]`。IP 単位で除外する探査。icmp は `exclude_from_ping` と同期します）、`probe_last_run`（jsonb の `{probe: timestamp}`。「次はいつ」の表示に使います）。
- **OS の推定**：`os_guess`（生の文字列）、`os_family`（アイコン対応づけ用に正規化した鍵。`core/os_fingerprint.py` を参照）。
- **ホスト名の優先順位**：`hostname_source_pin` は実効ホスト名を特定のソースに固定します（NULL なら全体の優先順位に従います）。ソースごとの生のホスト名は `ip_hostname_observations` にあります。
- **複数ソースの死活**：`discovery_source`（`manual`/`scanner`/`librenms`/`dns`/`proxmox`/`opnsense`/`phpipam`）、`last_seen_scanner`、`last_seen_librenms`、`last_seen_dns`、`effective_status`（小文字。`online`/`online (scanner)`/`online (librenms)`/`offline` など）。
- `in_dhcp_lease`（ファイアウォールの DHCP リースから自動的に付きます）、`ptr_ignore`、`custom_fields`（jsonb）。

### 2.5 `ip_hostname_observations`
`(ip, source)` ごとに 1 行で、そのソースが報告したホスト名を保持します。`IPAddress.hostname` は、全体の優先順位と IP 単位の固定からこれらを解決した値です（解決処理は `services/hostname.py`）。ソースは manual / scanner / librenms / dns / proxmox / opnsense / wazuh / adguard です。

### 2.6 `ip_change_log`
IP のあらゆる変更の高頻度な履歴です（created / deleted / hostname_changed / mac_changed / state_changed / online / offline / arp_changed / edited）。**あえて**監査の SHA-256 チェーンには含めていません（同期由来のオンライン/オフラインや ARP のイベントは頻度が高すぎて、チェーンに直列化できません）。`ip_text` と `subnet_id` のスナップショットを持つので、IP が削除されても履歴は残ります（外部キーは SET NULL）。索引は `(ip_id, created_at)`。

### 2.7 `nat_translations`
phpIPAM の特徴である NAT を、OPNsense のポート転送ルールを写せるよう拡張したものです。
- `type`（`one_to_one`/`many_to_one`/`port_forward`）、`src_ip_id` / `dst_ip_id`（FK ip_addresses）、`src_port` / `dst_port`（範囲用に `_to` も）、`protocol`、`src_interface`、`device_id`。
- OPNsense との対応：`disabled`、`no_rdr`、`ip_version`、`src_not` / `dst_not`、`log`、`category`、`nat_reflection`、`pool_options`、`filter_rule`、そしてエイリアスの参照（`src_alias` / `dst_alias` / `src_port_alias` / `dst_port_alias` / `redirect_alias`）。
- `disabled` はすべてのファイアウォール連携でファイアウォール上のルールの状態に従います（OPNsense の `disabled` または `enabled`、pfSense、FortiGate VIP の `status`、Palo Alto の `disabled: yes`、Check Point、MikroTik）。無効のルールも一覧に残りますが、外部公開には数えません。
- 同期の出どころ：`source_origin`（`manual` / `phpipam` / `opnsense:<fw_uuid>` / `pfsense:<fw_uuid>` / `fortigate:<uuid>` / `paloalto:<uuid>` / `sophos:<uuid>` / `vyos:<uuid>` / `openwrt:<uuid>` / `checkpoint:<uuid>` / `mikrotik:<uuid>`）と `external_id`（この組み合わせが upsert の鍵です）。

### 2.8 `ip_requests` / `ip_request_events`
IP 申請のワークフローで、状態機械は明確です（`pending → approved → fulfilled` / `rejected` / `cancelled`）。`ip_request_events` は時系列（状態変化ごとに 1 行）です。承認時に IP をアトミックに確保します（`allocated_ip_id`）。

---

## 3. スキャンエージェントと探査のモデル

### 3.1 `scan_agents`
複数拠点からのスキャンです。エージェントは対象セグメント内に配置します（中央のホストから他セグメントをスキャンしようとしてもファイアウォールに阻まれます）。現在のモデルは**プッシュ**型で、エージェント側からサーバーへ接続します。
- `name`、`description`、`enabled`、`agent_url`（旧来のプル型。任意）。
- 認証：プッシュ型は `enroll_key_hash`（作成時に一度だけ表示する登録キーの sha256）、旧来のプル型は `api_token_enc` / `api_token_nonce`（AES-GCM）。
- 稼働情報：`last_seen_at`、`last_error`、`agent_version`、`last_source_ip`。
- **探査の設定**：`enabled_probes`（`text[]`。実行できる上限。既定は `{icmp}`）、`probe_intervals`（jsonb の `{probe: 秒}` による上書き）、`available_probes`（`text[]`。エージェントが実際に実行可能と報告してきたもの。UI のグレーアウトに使います）、`force_scan_at`（管理者の「今すぐ実行」。エージェントは次回のポーリングで拾い、その後クリアされ、その周期のすべての探査が対象になります）。

### 3.2 三層による探査の解決
ある IP に対して実際に実行される探査は次のとおりです。

```
agent.enabled_probes  ∩  subnet.scan_method  −  ip.excluded_probes
```

つまり、エージェントの能力の上限と、サブネットで選んだ方法の共通部分から、IP 単位の除外を引いたものです。探査の一覧と既定値は `app/core/scan_probes.py` にあります。

---

## 4. 機器と物理層

### 4.1 `devices`
- `name`、`fqdn`、`primary_ip_id`（FK ip_addresses、use_alter）、`type`（`server`/`switch`/`router`/`firewall`/`ap`/`storage`/`ipmi`/`other`）、`vendor`、`model`、`serial`、`customer_id`、`custom_fields`。
- 資産ライフサイクル（migration 0273）：`lifecycle`（`planned`/`active`/`stock`/`retired`、既定 `active`、手動で管理）、`asset_tag`、`purchased_on`、`warranty_until`、`support_until`。最後の 2 つは期限前に管理者へ通知し、廃止済みの機器は対象外です。`expires_on` と `replace_months`（migration 0284）は UPS バッテリーなど定期的に交換するもの用で、30 日前、7 日前と当日に通知します。
- ラックイヤー（migration 0274）：`rack_ears`（既定 `true`）は機器にラックイヤーが付いているかを記録し、ラック図の描き方だけに影響します。
- 縦向き取り付け（migration 0282）：`side_mount`（空可、`left`/`right`、`rack_face` の面から見た向き）は長い PDU をラック側面の配線スペースに取り付け、U を占有しません。`side_col`（0 から 2）は列で 0 が支柱側、`side_u` は下端の U、`side_len` は長さ（U 数）、`side_flip` は電源コード側が下向きかどうかです。`side_mount` と `u_position` はどちらか一方で、片方を設定するともう片方は消えます。`top`（migration 0283）はラックの天板の上に直接置く場合で、左右の位置と幅は `rack_slot`・`rack_slot_span` を使います。
- 立てて設置（migration 0282）：`on_edge`（既定 `false`）はデスクトップ機器を立てて置いているかを記録します（棚の Mac mini など）。ラック図の描き方だけに影響します。
- フロントベゼル（migration 0275）：`front_bezel`（空可）は着脱式のフロントベゼルが付いているかを記録します。空の場合はモデルの既定に従います（標準付属なら付き、オプションなら無し）。ラック図の描き方だけに影響します。
- ドライブ構成（migration 0278）：`front_layout` と `rear_layout`（空可、例 `12x3.5`）は、同じ型番に複数の筐体がある場合にどれかを記録します。空の場合はモデルの既定に従い、機器図の描き方だけに影響します。
- リモート管理アドレス（migration 0279）：`mgmt_address`（空可、255 文字まで）は iDRAC、iLO、IPMI、Intel vPro などの IP アドレス、ホスト名、または http / https の URL を人が入力します。IP 記録として登録されている必要はありません。IP 記録から検出したものは読み取り時に求め、保存しません。
- ラックへの設置：`location_id`、`rack_id`、`u_position`、`u_size`、`rack_face`（`front`/`rear`）、`rack_side`（`full`/`left`/`right`。ハーフ U の機器は 1 つの U を分け合います）。

### 4.2 `locations`（＝データセンター/部屋）と `racks`
- **Location**：`name`（一意）、`address`、`latitude` / `longitude`、`customer_id`、`floor_plan_path`（アップロードしたフロアプランの下図。拠点はそのまま「部屋」としても扱えます）。フロアプランの項目（migration 0280）：`room_width_mm` / `room_depth_mm`（部屋の幅と奥行。両方あるときだけ縮尺どおりに描画）、`floor_objects`（部屋に置く物の JSON リスト、最大 200 個：`id`、`type`＝`door` / `wall` / `column` / `cooling` / `panel` / `ups` / `cold_aisle` / `hot_aisle` / `text`、中心 `x` / `y` と大きさ `w` / `h` は 0〜1 の比率、`rot`、`label`）、`floor_plan_opacity`（下図の不透明度 0〜100、null は 100）。
- **Rack**：`location_id`、`name`、`u_height`（既定 42）、物理寸法の `width_mm` / `depth_mm`（フロアプラン上で実寸に合わせるため）、`seq`（左右の並び順）、`numbering`（`top-down`/`bottom-up`）、`face`（`front`/`rear`）、フロアプラン上の配置 `pos_x` / `pos_y`（0〜1 の比率）、`pos_rot`（時計回りの角度。0 は正面が図の下向き）、`pos_w` / `pos_h`（描画の大きさ。部屋のサイズがないときだけ使用）。
- **RackReservation（ラック予約、`rack_reservations`、migration 0269）**：`rack_id`、`u_position`、`u_size`、`rack_face`（null は前後とも占有）、`name`、`device_model_id`、`customer_id`、`planning_w`（予定負荷。空きを探すときに差し引く）、`expires_at`（過ぎると場所を占有しない）、`description`、`created_by`。予約中の U に別の機器は配置できません。

### 4.2b `device_library` と `device_models`（機器モデル、migration 0269）
- **device_library**：モデルライブラリの全内容。主キーは `slug`。`path` と `blob_sha`（上流ファイルの git ハッシュ。毎週の更新では異なるものだけをダウンロード）、`manufacturer`、`model`、`part_number`、`u_height`、`data`（ポート、電源、コンセント、奥行き、重量、作図用の外形、スロット `bays`）、`front_image` / `rear_image`（現在は使用しない）、`search`。`path` が `jt-ipam/` で始まる行は jt-ipam が追加した型番です。いつでも再ダウンロードできるため、システムエクスポートには含めません。
- **スロット `bays`**（`device_library.data` と `device_models.components` の中）：スロットごとに `key`（機種内で一意。例：`pcie3`、`psu1`）、`name`、`kind`（`pcie`、`ocp`、`boss`、`uplink`、`psu`、`other`）を持ち、仕様に記載がある場合のみ `position`、`side`（`front` または `rear`）、`height`（`fh` はフルハイト、`lp` はロープロファイル）が付きます。仕様に電源の記載がない場合、モデルの適用時に `psu` スロットから電源ポートを作成します。
- **module_library**（migration 0276）：同じライブラリの拡張カードと電源モジュール。主キーは `slug`。`path`、`blob_sha`、`manufacturer`、`model`、`part_number`、`kind`（どの種類のスロットに入るか）、`data`（ポート。名前は `{module}` のテンプレートのまま保存。電源、説明、重量）、`search`。更新方法は `device_library` と同じで、システムエクスポートのコアデータには含めません。
- **card_models**（migration 0277）：このサイトで使った拡張カードの種類。`library_key`（一意。`library:`、`builtin:`、`custom:` のいずれかで、同じ種類は 1 行）、`manufacturer`、`model`、`part_number`、`kind`、`height`（`fh`、`lp`、または空）、`ports`、`customized`、`description`。仕様は取り付け時に複製するため、ライブラリの更新は取り付け済みのカードに影響しません。
- **device_cards**（migration 0277）：機器に取り付けたカード。`device_id`（機器と一緒に削除）、`bay_key`（型番の `bays` のキー。`(device_id, bay_key)` は一意）、`card_model_id`（使用中の種類は削除できない）、`serial`、`notes`。
- **device_models**：サイトで選んだ、または自作したモデル。`library_slug`（取得元。自作は null）、`customized`（仕様を編集すると更新に追従しない）、`device_type`、`u_height`、`full_depth`、`airflow`、`weight_kg`、`planning_w`、`components`、`front_image` / `rear_image`（アップロードディレクトリのファイル）、`notes`。`devices.device_model_id` がここを指し、モデルを削除すると空になりますが、機器には影響しません。

### 4.2c `relay_nodes`・`relay_node_scopes`・`relay_sessions`（中継ノード、migration 0271）

- **RelayNode（`relay_nodes`）**：`name`（一意）、`public_url`（ブラウザーが接続する `https://ホスト[:ポート]`）、`enabled`（すべての確認に合格したときだけ有効化可能）、`kinds`（`rdp`・`vnc`・`sunshine`）、`max_sessions`、`priority`（小さいほど優先）、`all_subnets`、`tls_source`（`managed` は `certificate_id` の証明書、`file` はノード上のファイル、`self_signed`）、`key_hash` と `enroll_hash`（ノードキーと 1 回限りの登録コードの SHA-256。原文は保存しない）、`version`、`protocol`、`tls_mode`、`last_seen_at`、`status`（ノードが報告したコンポーネント・証明書・ホスト負荷）、`verified_at`/`verified_url`（管理者のブラウザーからのテストに合格した日時とアドレス。アドレスを変えると再テストが必要）。
- **RelayNodeScope（`relay_node_scopes`）**：`all_subnets` がオフのときの担当範囲。`object_type`（`section` は下位を含む、`subnet`）と `object_id`。
- **RelaySession（`relay_sessions`）**：ノード経由の 1 接続：ノード、ユーザー、IP、`kind`、`status`（`connecting`・`active`・`closed`・`failed`）、`last_beat_at`、`stop_reason`（ノードに終了させる理由）、`reason`、`detail`（ポート・ユーザー名・通信量。パスワードは含まない）。Sunshine の行には `sunshine_session_id` もあり、PC の予約と後始末は引き続き `sunshine_sessions` で管理します。終了した記録は 90 日間保持します。

### 4.3 配線：`device_ports`、`cables`、`cable_terminations`
NetBox に近い構成ですが、より簡潔です（種別ごとにテーブルを分けず、多態的な終端テーブル 1 つにまとめています）。
- **DevicePort**：機器上のポートやインタフェース。`type`（`network`/`front`/`rear`/`console`/`power`）、`peer_port_id`（前面↔背面の貫通。パッチパネルを辿るために使います）、`position`、`mac_address`（そのポート自身の物理 MAC。たとえば LibreNMS の `ifPhysAddress` であり、学習した対向の MAC ではありません）。`(device_id, name)` に一意制約。
  - 拡張カードのポート（migration 0277）：`card_id` と `card_port`（何番目のポートか。同じカード内で重複しない）。取り付け時に作成したポートの `source_origin` は `card`。`card_id` のあるポートは、連携の同期や整理で削除されません。`type` には `sas`（SAS カードのポート。ネットワークポートではない）もあります。
  - ポートの VLAN 設定（migration 0256。読み取り専用で手動では変更できません）：`vlan_mode`（`access` / `trunk`。PVID しか分からない場合は null）、`pvid`、`untagged_vlans` と `tagged_vlans`（整数配列、GIN インデックス付き）、`vlan_source`（`snmp:<ターゲット>`、`mikrotik:<ルーター>`、`librenms:<インスタンス>`）、`vlan_seen_at`。SNMP 収集（Q-BRIDGE-MIB、または従来の Cisco IOS の VLAN メンバーシップと VTP trunk テーブル）と MikroTik（ブリッジポートの PVID とブリッジ VLAN テーブル）は完全なメンバーシップを報告し、LibreNMS は PVID（`ifVlan`）だけで、完全なメンバーシップを上書きしません。tagged の VLAN があれば `trunk`、なければ `access` です。読み取りの失敗や形式を認識できない場合は何も消さず、完全に読めたときだけ VLAN を報告しなくなったポートを消します。
- **Cable**：`label`、`type`（`cat6`/`fiber-mm`/`fiber-sm`/`power`）、`color`、`length_m`、`status`（`planned`/`connected`/`decommissioned`）。
- **CableTermination**：ケーブルの両端。`side`（`A`/`B`）、多態的な `(object_type, object_id)`（機器/パッチパネルのポート/コンセントなど）、`port_label`。ケーブル追跡はこれらと、ポートの `peer_port_id` による貫通を辿ってマルチホップで経路を描きます。

### 4.4 電源：NetBox 方式
- **PowerPanel** → **PowerFeed**（`voltage_v`、`amperage_a`、`phase` は単相/三相、`supply_type` は ac/dc、任意の `rack_id`）→ **PowerOutlet**（`feed_id`、`rack_id`、`label`）。
- **DevicePowerPort**：機器側の電源入力（PSU1 / PSU2 など）。`outlet_id`（FK power_outlets。NULL は未接続）、`max_watts`。1 台に複数持たせられるので、A 系統 / B 系統にまたがる二重化を表現できます。

---

## 5. 全体に関わる基盤（拡張リソース）

これらは全体で共有される基盤データです（オブジェクト単位の権限はありません）。UI での露出は `require_global_read` で制御します。いずれも CRUD / PATCH に対応します。

- **`vlan_domains` / `vlans`**：VLAN の `number`（1〜4094、ドメイン内で一意）、`name`、任意の `customer_id` / `section_id`。**`device_vlans`** は `librenms_devices ↔ vlans` を結びます（取得のみ。LibreNMS の同期が書き込みます。あえて jt-ipam の Device ではなく LibreNMS の機器を鍵にしています）。
- **`vrfs`**：`name`（一意）、`rd`（Route Distinguisher）、`allow_overlap`。
- **`asns`**：`asn`（bigint、一意）、`rir`、任意の `tenant_id`。
- **組織**：`tenant_groups`（自己参照）→ `tenants`（`slug`、`group_id`）。
- **回線**：`providers` → `circuits`（事業者ごとに一意の `cid`、`type_id` → `circuit_types`、`status`、日付、`monthly_fee_cents`、`commit_rate_kbps`、非対称の `up_kbps` / `down_kbps`、任意の固定 IP の項目 `ip_address` / `gateway` / `netmask` / `dns_servers`、WAN 側の機器を指す `device_id`、`tenant_id`）。
- **連絡先**：`contact_groups`（自己参照）、`contact_roles`、`contacts`、そして `contact_assignments`（多態的な `(object_type, object_id)` により、任意のオブジェクトへ連絡先と役割を割り当てます）。
- **無線**：`wireless_ssids`（`ssid`、`auth_type`、`vlan_id`、`tenant_id`）、`wireless_links`（A/B の機器による 1 対 1 のリンク）。
- **VPN**：`vpn_tunnels` は `type`（ipsec_ikev1 / ikev2 / wireguard / openvpn / l2tp / vxlan / vpls / evpn / other）、A/B の機器とエンドポイント、確実な対応付けのための WireGuard の `local_public_key` / `peer_public_key`、そして UI に確からしさを示す `pairing_method`（`wireguard_pubkey` は確実、`ipsec_endpoint` は推定）を持ちます。

---

## 6. 連携

どの連携にも、**インスタンス**のテーブル（接続情報。API キーやパスワードは AES-GCM で暗号化し、多くは `*_enc` / `*_nonce` の 2 列、または `encrypted_secrets` に保管します）と、**同期先**のテーブル（取得のみのキャッシュ）があります。

### 6.1 LibreNMS：`librenms.py`
- **LibreNMSInstance**：`api_url`、暗号化されたトークン、機能ごとの切り替え（`sync_devices` / `sync_arp` / `sync_fdb` / `sync_vlans` / `use_for_status` / `auto_add_devices` / `auto_create_ips`）、`scope_subnet_ids`（jsonb。IP の解決を特定のサブネットに限定し、重複したセグメントを区別します）、間隔と last_sync / error。`auto_create_ips`（既定は有効）は、監視対象の機器の主 IP が範囲内の既存サブネットに入るとき、`ip_addresses` の行を作成します。
- **LibreNMSDevice**：取得した機器（`legacy_device_id` が LibreNMS の id）、`hostname` / `sysname` / `primary_ip` / `hardware` / `os` / `status`、`jt_ipam_device_id` による紐づけ。
- **ARPEntry**：`/resources/ip/arp/` から得た IP↔MAC。`interface` / `vrf` を伴い、IP の MAC を補完するのに使います。
- **FDBEntry**：`/devices/{id}/fdb` から得た MAC の位置（`port_name`、`vlan_id_num`）。スイッチポートの導出に使います。

### 6.2 Wazuh：`wazuh.py`
- **WazuhInstance**：`api_url`、`api_user` と暗号化されたパスワード、`verify_tls`。
- **WazuhAgent**：同期ごとのエージェント（`agent_id`、`ip`、`status`、OS とバージョン、`group`、keep-alive）。`jt_ipam_address_id` で IP と紐づきます。`cve_summary_at` は残っていますが、CVE の件数を持つ 2 列は `0138` で削除しました。書き込む処理が一度も存在しなかったからです。Wazuh 4.8 以降 manager API に脆弱性のエンドポイントは無く、常に null の列は「調べたが何も無かった」と読めてしまい、「一度も調べていない」という事実を覆い隠します。

### 6.3 OPNsense ファイアウォール：`firewall.py`、`firewall_rule.py`、`nat.py`、`dhcp.py`
- **OPNsenseFirewall**：暗号化された `api_key` と `api_secret`、`verify_tls`、同期の切り替え（`sync_dhcp` / `sync_arp` / `sync_openvpn` / `sync_rules` / `sync_nat` / `sync_aliases`）、そして `expose_dsv`（任意。このファイアウォールのルールラベル→エイリアスと、エイリアス→メンバーの対照表を Graylog の DSV として公開します）。
- **OPNsenseAliasMapping**：jt-ipam の範囲を OPNsense のエイリアスへ反映する規則。`selector`（jsonb。section / subnet / tag / custom_field）、`direction`（push / pull / both）、直近の同期状態。
- **OPNsenseSyncedAlias**：閲覧用に OPNsense から取得したエイリアス（`content`、`member_count`）。エイリアス→メンバーの Graylog DSV の元にもなります。
- **OPNsenseRuleLabel**：`pf_statistics` から解析したもので、filterlog の `rid`（pf のルールラベル）を、そのルールが参照するエイリアスへ対応づけます（`label`、`action`、`interface`、`alias_names` jsonb）。ルール→エイリアスの Graylog DSV に供給され、ログイベントを `rid` から補完できます。
- **OPNsenseRule**：ファイアウォールのルールを読み取り専用のキャッシュとして取得します（`legacy_uuid`、action / interface / direction / protocol、送信元と宛先のネットワークとポート、`raw` jsonb）。
- **DHCPPoolRange**：ファイアウォール（Kea / ISC）から同期した DHCP のプール範囲（`subnet_cidr`、`start_ip` / `end_ip`）。範囲に入る IP には DHCP の印が付きます。除外範囲は差し引き済みです（穴のある範囲は複数行で保存）。
- **DHCPExclusion**：DHCP サーバーで設定した除外範囲（`dhcp_exclusions`：Windows DHCP、FortiGate の exclude-range、Technitium、Check Point の exclude プール）。プール範囲と同じくソースごとに書き込み、アドレスに「DHCP 除外」と表示するためだけに使います。
- **TechnitiumDhcpServer** / **TechnitiumDhcpScope**：Technitium DHCP 連携（`technitium_dhcp_servers`、トークンは `token_enc` / `token_nonce` に暗号化）とスコープのミラー（`technitium_dhcp_scopes`：配布範囲、除外範囲、`server_address`、クライアントへ配布する `router` / `dns_servers` / `ntp_servers` / `wins_servers`。IP 変更評価が読み取ります）。配布範囲・予約・リースは共通の DHCP テーブルに `source_type = technitium` で書き込みます。Technitium DNS は `dns_servers.type` の一つです。

> **Graylog DSV**（`/api/v1/lookup/...` 配下の、トークンで保護されたルックアップ用エンドポイント）：全体の IP→ホスト名 / FQDN の表、ファイアウォールごとの `rid → エイリアス` と `エイリアス → メンバー`（`expose_dsv` で制御）、クラスタごとの Proxmox `vmid → VM 名`。Graylog の「DSV File from HTTP」データアダプタから利用します（キー列 0、値列 1）。

### 6.3b pfSense ファイアウォール：`pfsense.py`（OPNsense とは別の専用設定ページ）

サードパーティの **pfSense-pkg-RESTAPI**（pfrest.org。ベースは `/api/v2`、`X-API-Key`）経由で pfSense と通信します。

- **PfSenseFirewall**：暗号化された `api_key`、`verify_tls`、同期の切り替え（`sync_dhcp` / `sync_arp` / `sync_aliases` / `sync_rules`）、`expose_dsv`、そして簡潔な `rules`（jsonb）のキャッシュ。`scope_subnet_ids` で範囲を絞れます。
- **PfSenseSyncedAlias**：閲覧用に取得したエイリアス（`members`、`alias_type`）。エイリアス→メンバーの Graylog DSV にも供給します。
- pfSense の NAT ポート転送は、`source_origin = pfsense:<fw_uuid>` として同じ `nat_translations` テーブルへ同期されるため、OPNsense の NAT と並べて一覧でき、ソースで絞り込めます。

### 6.3c Check Point：`checkpoint.py`（Beta、migration 0194）

Management API（`POST <url>/web_api/<コマンド>`、`X-chkp-sid`）で**管理サーバー**（Security Management Server / Multi-Domain、R81.20）に接続します（読み取り専用）。読み取り専用セッションでログインし、終了時は必ずログアウトします。1 台の管理サーバーが多数のゲートウェイとポリシーパッケージを管理するため、連携の単位はゲートウェイではなく管理サーバーです。

- **CheckPointServer**（`checkpoint_servers`）：`api_url`、`verify_tls`、`auth_mode`（`api_key` / `password`、後者は `username` と併用）、暗号化された API キーまたはパスワード `secret_enc` / `secret_nonce`（AAD `checkpoint_server:{id}:secret`）、`domains`（空欄 = 単一の管理サーバー。Multi-Domain はドメインごとにログイン）、`packages`（空欄 = すべて）、同期の切り替え（`sync_objects` / `sync_policies` / `sync_nat`）、`scope_subnet_ids`、前回の結果（`api_version`、`last_summary`、`last_error`）。
- **CheckPointGateway**（`checkpoint_gateways`）：管理サーバーに登録されたゲートウェイとサーバー（`domain`、`uid`、`name`、`gw_type`、`ipv4_address`、`version`）。アドレスは不正 DHCP の許可リストと IP 変更評価に使います。
- **CheckPointObject**（`checkpoint_objects`）：ネットワークオブジェクト（host、network、address-range、group、group-with-exclusion）。表示用の `value` とグループの `members` を持ち、IP 詳細のファイアウォール照会はこれと照合します。
- **CheckPointRule**（`checkpoint_rules`）：`domain` / `package` / `layer`（インラインレイヤーは「親 › インラインレイヤー」）ごとのアクセスルール。`section`、`rule_number`、`action`、`enabled`、送信元/宛先/サービス名、`source_negate` / `destination_negate`、`install_on`、`hits`、`last_hit_at`。
- 宛先 NAT は `port_forward` として共用の `nat_translations` テーブルへ書き込み、`source_origin = checkpoint:<server_uuid>` です。
- 第 2 段階（`checkpoint_gaia.py`、migration 0195）：**CheckPointGaiaTarget**（`checkpoint_gaia_targets`）は管理サーバー配下のゲートウェイ 1 台分の Gaia API 接続です（`server_id`、ミラーのゲートウェイと対応させる `gateway_uid`/`domain`（任意）、`gaia_url`、`username`、暗号化されたパスワード `secret_enc`/`secret_nonce`（AAD `checkpoint_gateway:<id>:gaia_secret`）、`verify_tls`、`sync_dhcp`（読み取り専用、既定でオン）、`allow_scripts`（migration 0196 から既定でオン。`run-script` で固定の読み取りコマンドを実行し、コマンドを実行できるアカウントが必要。権限がない場合、同期は失敗にせず `last_summary.skipped` に記録）、`sync_arp`、`sync_leases`、`scope_subnet_ids`（任意、空なら管理サーバーの範囲）、`sync_interval_seconds`、`api_version`、前回の同期状態）。**CheckPointDhcpSubnet**（`checkpoint_dhcp_subnets`）はゲートウェイの DHCP サーバーのサブネットのミラー（`subnet_cidr`、`enabled`、`default_gateway`、`dns_servers`、`domain_name`、リース時間、元の `pools`）で、IP 変更評価に使います。配布範囲・リースの印・ホスト名は `source_type`/`source = checkpoint`、`source_id` を Gaia 接続として共用テーブルへ書き込み、ARP とリースは `ip_addresses.arp_seen` に `arp:checkpoint`（期限あり。近隣エントリの確認時刻から逆算）と `lease:checkpoint`（期限なし）として記録します。VPN の状態は同期しません。

### 6.3d Sophos Firewall：`sophos.py`（Beta、migration 0252）

- **SophosFirewall**（`sophos_firewalls`、migration 0252、Beta）：`api_url`（ポート番号付きの WebAdmin の URL。XML API のパスは自動で付加）、`username`、暗号化されたパスワード `password_enc`/`password_nonce`（AAD `sophos_firewall:{id}:password`。XML API にはキーが無く、毎回認証情報を送ります）、`verify_tls`、`api_version`（応答から取得、表示用）、`sync_arp` / `sync_rules` / `sync_hosts` / `sync_nat` / `sync_vpn`、`scope_subnet_ids`。
- **SophosRule**（`sophos_rules`）：`name` を識別子とするファイアウォールルール。`position`（照合順）、`policy_type`、`action`、`disabled`、送信元/宛先のゾーン・ネットワーク・サービス、`raw` を持ちます。
- **SophosHostObject**（`sophos_host_objects`）：IP Host（`kind=address`、`obj_type` は IP / Network / IPRange / IPList）、IP Host Group（`group`、`members`）、FQDN Host（`fqdn`）。NAT ルールはこれらのオブジェクト名で書かれているため、同期時にアドレスへ変換してから IP 記録に結び付けます。

### 6.3e VyOS と OpenWrt：`vyos.py`、`openwrt.py`（Beta、migration 0253）

- **VyOSRouter**（`vyos_routers`）：`api_url`、暗号化された API キー `api_key_enc`/`api_key_nonce`（AAD `vyos_router:{id}:api_key`）、`verify_tls`（既定 false：出荷時は自己署名）、`version`（`/info` から取得）、`sync_arp` / `sync_dhcp` / `sync_rules` / `sync_nat` / `sync_vpn`、`scope_subnet_ids`。呼び出すのは `/retrieve`・`/show`・`/info` だけです。
- **VyOSRule**（`vyos_rules`）：`ruleset`（`ipv4 forward filter`、`ipv4 name LAN-IN`。1.3 は `name LAN-IN`）と `number` で識別するファイアウォールルール。`action`、`disabled`、`source`/`destination`（アドレスまたは `group:<名前>`）、`protocol`、`dst_port`、`raw` を持ちます。**VyOSGroup**（`vyos_groups`）：address / network / port / domain グループと `members`。
- **OpenWrtRouter**（`openwrt_routers`）：`api_url`（LuCI。`/ubus` は自動付加）、`username`、暗号化されたパスワード `password_enc`/`password_nonce`（AAD `openwrt_router:{id}:password`）、`verify_tls`（既定 false）、`version`（`system board` から取得）、`sync_arp` / `sync_dhcp` / `sync_rules` / `sync_nat`。
- **OpenWrtRule**（`openwrt_rules`）：fw4 の `rule` セクション。uci の `section` で識別し、`position`、`name`、`target`、ゾーン、`source`/`destination`（アドレスまたは `ipset:<名前>`）、`proto`、`dest_port` を持ちます。**OpenWrtIPSet**（`openwrt_ipsets`）：ipset の `match` と `members`。
- どちらも宛先 NAT / ポート転送を `nat_translations`（`vyos:<id>` / `openwrt:<id>`）に、DHCP の範囲・固定割り当て・リースを共通の DHCP テーブル（`source_type` は `vyos` / `openwrt`）に書きます。

### 6.3f DrayTek Vigor と VigorACS：`draytek.py`（Beta、migration 0254。メーカーのドキュメントに基づく実装で、実機では未検証）

- **DrayTekRouter**（`draytek_routers`）：`host` / `port`（LAN 側の SSH）、`username`、暗号化されたパスワード `password_enc`/`password_nonce`（AAD `draytek_router:{id}:password`）、固定した `host_key` と `host_key_fingerprint`（空＝未照合で収集しない）、SSH 注意事項の確認 `ssh_ack_by` / `ssh_ack_at` / `ssh_ack_version`（注意事項の版が上がると古い確認は無効）、`sys version` から取得した `model` / `firmware` / `serial`、`dataset_status`（データセットごと：ok / partial / not_provided / denied / format_unknown / incomplete / error、件数・時刻・エラー付き。`login` は認証失敗やホストキーの変更を記録し、スケジュールの再試行を止めます）、`wan_status`、`sync_ports` / `sync_vlans` / `sync_nat` / `sync_arp` / `sync_dhcp` / `sync_vpn`、`scope_subnet_ids`。送るのは定数リストの照会コマンドだけです。
- **DrayTekPort**（`draytek_ports`）：`port status` の各行（`port`、`link`、`speed`、`duplex`、`raw`）。ヘッダーを認識できた場合のみ。**DrayTekVLAN**（`draytek_vlans`）：`vlan_index`、`vid`、`enabled`、`global_enabled`、`priority`、`members`（メンバーであることのみ。tagged / untagged や PVID は区別できません）、`subnet`（LAN1…）。
- **DrayTekACS**（`draytek_acs_servers`）：`base_url`、`username`、暗号化されたパスワード（AAD `draytek_acs:{id}:password`）、`verify_tls`（既定 true）、`group_name`、`tree_type`（1 すべて、2 有効のみ）、`read_parameters`（既定 false）、`dataset_status`。**DrayTekACSDevice**（`draytek_acs_devices`）：`acs_device_id`、`device_name`、`serial`、`connection_request_url` / `reported_ip`、`acs_state`（offline / not_listed_offline / unknown / not_in_inventory）、任意の `model` / `firmware` / `wan_ip` / `uptime_seconds`、`device_id`（シリアル、次に一意の名前で対応付け）。
- NAT（Port Redirection / Open Ports / DMZ）は `nat_translations`（`draytek:<id>`、外部 ID はネイティブのインデックス）へ、LAN の DHCP 配布範囲とリースは共通の DHCP テーブル（`source_type` は `draytek`）へ、ARP とリースは IP の根拠（`arp:draytek`、`lease:draytek`）へ、LAN-to-LAN プロファイルは `vpn_tunnels`（`draytek:<id>`。状態はプロファイルが有効かどうか）へ書きます。`vpn list <n> out` のパスワードと事前共有鍵は保存前に破棄します。

### 6.3g FortiGate SD-WAN：`fortigate.py`（Beta、migration 0255。Fortinet のドキュメントに基づく実装で、実機では未検証）

- **FortiGateFirewall** に `sync_sdwan` を追加（既定で有効、`server_default true`。アップグレード後、既存の FortiGate も自動で読み始めます。SD-WAN を使っていない機器は 0 件）。
- **FortiGateSdwanMember**（`fortigate_sdwan_members`）：VDOM ごとに `seq_num`、`interface`、`zone`、`gateway` / `source`（0.0.0.0 は動的を意味し null で保存）、`priority`、`cost`、`weight`、`enabled`、`comment`。`cmdb/system/sdwan`（6.2 は `cmdb/system/virtual-wan-link`）から読みます。
- **FortiGateSdwanHealth**（`fortigate_sdwan_health`）：パフォーマンス SLA（health-check）とメンバーインタフェースの組ごとに 1 行。ADVPN ショートカット（`child_intfs`）は `parent` 付きで別の行になります。設定の `server`、`protocol`、`sla_targets`（遅延 / ジッター / 損失率のしきい値）に加え、`monitor/virtual-wan/health-check` の状態 `status`（up / down。null は FortiOS が報告しなかったことを意味し、回線断ではありません）、`latency_ms`、`jitter_ms`、`packet_loss`、`sla_met`、`session_count`、`tx_bandwidth` / `rx_bandwidth`、`state_changed_at`。
- **FortiGateSdwanRule**（`fortigate_sdwan_rules`）：SD-WAN ルール（`service`）。`rule_id`、`name`、`mode`、`src`、`dst`、`members`（順序付きのメンバーインタフェース名）、`health_checks`。
- 同期ごとに VDOM 単位で置き換えます。設定が読めなければこの区画は失敗し、データは消しません。状態だけ読めない場合は設定を更新し、その VDOM は前回の状態を保持します。3 つの表はファイアウォールと CASCADE で連動し、システムのエクスポートでは同期データとして扱います。IP 変更評価は `gateway`、`source`、`server` を読みます。

### 6.4 Proxmox の仮想化：`virt.py`
- **ProxmoxInstance**：PVE の API 接続（ノードのフェイルオーバー用の `api_url` と `extra_api_urls`、`auth_username` / `auth_token_id`、秘密は `encrypted_secrets` 経由、`verify_tls`）。
- **VirtCluster**：Proxmox のクラスタ（`type`、`is_standalone`、`location_id`、`tenant_id`、`customer_id`）。
- **VirtualMachine**：VM / CT（`legacy_vmid`、`node`、`kind` は vm / ct、`status`、vcpus / memory / disk）、`primary_ip_id`、`device_id` による紐づけ、`is_template`。
- **VMInterface**：`mac`、`primary_ip`、`bridge`、`vlan_id`。

### 6.5 DNS：`dns.py`
- **DNSServer**：提供元の抽象化である `type`（powerdns / bind9 / unbound_opnsense / windows_dns / univention_ucs / technitium / cloudflare）。資格情報は `encrypted_secrets`、秘密でない設定は `extra_config` にあります（`windows_dns` では `username`、`use_ssl`（既定は NTLM 暗号化を強制する HTTP 5985、または HTTPS 5986。保存時に必ず記録し、migration 0197 でそれ以前に作成したサーバーは HTTPS と明記）、任意の `winrm_port`、`verify_tls`）。`compare_group_id`（任意、`ON DELETE SET NULL`）は所属する比較グループです。`cloudflare` は公開 DNS（`PUBLIC_DNS_TYPES`）で、レコードに整合性の状態はなく、ホスト名の情報源にもならず、比較グループにも入れられません。
- **DNSZone**：`type`（forward / reverse）、`managed`、`associated_subnet_ids`（`uuid[]`）。
- **DNSRecord**：`type`（A / AAAA / PTR / CNAME / MX / TXT / SRV / NS / SOA / CAA）、`source`（manual / from_ipam / from_dns_pulled）、ずれの報告に使う `consistency_state`（consistent / dns_only / ipam_only / mismatch）、任意の `ipam_address_id` による逆参照。`name_norm` / `value_norm`（migration 0203）は正規化した完全名と値（小文字、末尾のドットなし、相対名はゾーンで補完、IPv6 は標準表記）で、同期のたびに埋め、製品の違うレコードを比較・統合できるようにします。 公開 DNS のレコードには `proxied`（Cloudflare のプロキシ経由。`value` はオリジンで、外部から引けるのは Cloudflare のアドレス）と `comment` もあります（migration 0262）。ほかのソースでは空です。
- **DNSCompareGroup** / **DNSCompareGroupDiff**（`dns_compare_group.py`、migration 0203）：内容が一致するはずのサーバー（jt-ipam はサーバー間でレコードを同期せず、取得したデータを比較するだけ。`dns_compare_groups`：一意の `name`、`description`、`notify_enabled`、`grace_minutes`（0〜1440）、前回の比較結果 `last_checked_at` / `last_status`（ok / pending / mismatch / incomplete / single / incompatible）/ `last_message`、同じ差分の通知を 1 回にするための `alerted_at`、`excluded_zones`（migration 0204：比較しないゾーンの正規化名。一部のゾーンだけを複製する場合や、独自のゾーンを持つサーバー向け））。メンバーの取得が終わるたびに、取得済みのレコードだけでグループを比較します。Unbound（OPNsense）は Unbound 同士でしかグループにできず、AD のサービスロケーター情報（`_msdcs`、`TrustAnchors`、`DomainDnsZones`、`ForestDnsZones`）は比較しません。`dns_compare_group_diffs` は現在の差分：`kind`（zone / record）、`zone`、`name`、`type`、`value`、`present_on` / `missing_on`（サーバー id の jsonb 配列）、`key_hash`（グループ内で一意）、`first_seen_at`（そのレコードがあるサーバーを取得した時刻＝データの時刻）、`confirmed_at`（0204：ないサーバーがすべて `first_seen_at`＋猶予時間以降に取得し直されてもまだない場合に記録。メンバーは順に取得されるため、比較時点の時計で判断すると他サーバーの古いデータで結論を出してしまう）、`last_seen_at`。サーバー間が一致すると行は削除されます。
- **CfTunnel** / **CfTunnelIngress** / **CfTunnelRoute**（`cloudflare.py`、migration 0263）：Cloudflare Tunnel。`cloudflare` の DNSServer に属し、サーバーを削除すると一緒に消えます。`cf_tunnels`：`account_id` / `account_name`、`tunnel_id`（Cloudflare の UUID、サーバー内で一意）、`name`、`status`（healthy / degraded / down / inactive）、`config_source`（cloudflare / local）、`config_ok`（サービス一覧を読めたか。false はサービスがないという意味ではない）、`connectors`（jsonb：接続中の cloudflared）、`host_ip_id`（管理者が指定した cloudflared のホスト。`ON DELETE SET NULL`、同期では変更しない）。`cf_tunnel_ingress`：順番どおりのサービス（`hostname`、`path`、`service`、`scheme` / `host` / `port`、`no_tls_verify`、`access_required`）。`cf_tunnel_routes`：WARP ユーザー向けの内部ネットワーク（`network` cidr、`comment`、`virtual_network`）。サービスがどのホストに届くかは読み取り時に計算し、保存しません。`dns_servers.feature_status`（0263、jsonb）は任意の権限で読めたかどうかを記録します。
- **CfAccessApp** / **CfZoneSecurity** / **DNSPublicChange**（`cloudflare.py`、migration 0264）：`cf_access_apps` は Cloudflare Access のアプリケーションです。`app_id`（サーバー内で一意）、`name`、`type`、`hosts`（jsonb：保護する「ホスト名[/パス]」、ワイルドカード可）、`policies`（jsonb：優先順の名前、判定、全員が対象か）、`protection`（login / everyone / bypass / service、ポリシーから算出）、`session_duration`。`cf_zone_security` は DNSZone ごとに 1 行：`ssl_mode`、`min_tls_version`、`always_use_https`、`certs`（jsonb：種類、状態、対象の名前、発行者、有効期限）、`settings_at` と `certs_at`（それぞれ読み取った時刻。空は権限がないか未取得）、`tried_at`（次回の順番を決める）。`dns_public_changes` は公開 DNS の変更履歴で 90 日間保持します：`zone` / `name` は文字列（ゾーンがなくなっても読める）、`type`（レコード種別。ゾーン全体の追加と削除は `ZONE`）、`change`（added / removed / changed）、`before` / `after`（jsonb：値とプロキシの有無）、`at`。3 つとも DNSServer または DNSZone と一緒に削除されます。

### 6.6 AdGuard Home：`adguard.py`
- **AdGuardInstance**：HTTP Basic 認証（暗号化されたパスワード）、`sync_clients` / `sync_rewrites` の切り替え。IPAM のデータを補完する取得専用の連携です。

### 6.7 phpIPAM からの移行：`migration_mapping.py`
- **PhpIPAMMigrationMapping**：`(object_type, legacy_id)` → `jt_ipam_id`。再実行を冪等にし変更を検出するための `last_synced_hash`（正規化 JSON の sha256）と、削除の検出に使う `last_seen_at` を持ちます。

### 6.8 OUI：`oui.py`
- **OUIVendor**：IEEE の MAC ベンダー検索。主キーは 16 進 6 桁の `prefix`（先頭 24 ビット）、`short_name` / `name`、`source`（Wireshark の `manuf`。毎月更新）。

---

## 7. AI / LLM

- **`ai_chat_conversations`**（利用者ごと。`title` は最初の質問から）→ **`ai_chat_messages`**（`role` は user / assistant、`content`、`model`、`elapsed_ms`。`created_at` は `clock_timestamp()` を使うので、同一ターンの user→assistant の順序が保たれます）。保存するのは最終的な質問と回答だけで、ツールの実行過程は残しません（内部データを含むためです）。保持期間は `system_settings.ai_chat.retention_days` で管理者が設定します。

---

## 8. セキュリティ、RBAC、システム

### 8.1 `users` / `groups` / `user_group_members`
- **User**：`username` / `email`（citext で一意）、`password_hash`（argon2id。外部認証では NULL）、`auth_provider`（local / ldap / radius / saml / oidc）、`external_subject`、`is_active`、`is_admin`、暗号化された TOTP（`totp_secret_enc` / `totp_nonce`）、ロックアウト（`failed_login_count` / `locked_until`。TOTP コードの誤りも数えます）、`last_login_at` / `last_login_ip`、`tokens_valid_after`（これより前に発行されたアクセストークンは拒否。強制ログアウト・無効化・管理者によるパスワードのリセットで設定）、`totp_last_step`（最後に使った TOTP のタイムステップ。コードの再利用を防ぎます）。CHECK：ローカルの利用者にはパスワードが必須です。
- **Group**：`name`（citext で一意）、`is_builtin`。所属は `user_group_members`（複合主キー）で表します。

### 8.2 `permissions`：オブジェクト単位の RBAC（既定は拒否、A01）
オブジェクト単位の権限：`(object_type, object_id, principal_type, principal_id, level)`。
- `object_type` は `customer / section / subnet / ip / device / rack / location`（閲覧・編集・管理を付与可能）と `infra / dns_server / dns_zone`（閲覧のみ、migration 0267）、`firewall / virt_cluster`（閲覧のみ、migration 0268）。
- `infra` は全体データ（ファイアウォール、NAT、VPN、仮想化、VLAN、VRF、すべての DNS）で、ワイルドカードだけです。0267 より前は他の種別のワイルドカードに含まれており、移行時にその対象へ `infra` を追加します。`dns_server` はそのゾーンを含みます。`firewall` は各社のファイアウォールまたはルーター連携の ID（種類は `services/nat_sources.SOURCES`）で、`source_origin` がそれを指す NAT ルールと VPN トンネルを含みます。`virt_cluster` は `virt_clusters.id` です。
- `object_id` が NULL ならワイルドカード（その種別のすべて）。
- `principal_type` は `user / group`、`level` は `read / write / admin`。
- `(object_type, object_id, principal_type, principal_id)` に一意制約。付与されていないものはすべてアクセス不可です。`visible_ids()` は None（すべて見える。管理者かワイルドカード）/集合（限定）/空集合（何も見えない）を返し、一覧・詳細・検索・ダッシュボードの集計・件数はすべてこれで絞り込む必要があります。

### 8.3 `audit_logs`：SHA-256 のチェーン（A08）
主キーは `bigint`。`actor_user_id` / `actor_ip` / `actor_user_agent`、`object_type` / `object_id`（UUID）、`action`、`diff`（jsonb。機微な項目は伏せます）、`request_id`。`prev_hash` と `this_hash` が改ざんを検知できる連鎖を作り、書き込みはアドバイザリロックで直列化します。`object_id` には実在する UUID を入れてください（UUID 以外を詰め込まないこと）。

### 8.4 `encrypted_secrets`（A02 / A04）
あらゆる機微な項目のための AES-256-GCM の保管庫です。`(object_type, object_id, field, key_id)` が一意で、`ciphertext` と `nonce` を持ちます。DNS や Proxmox の資格情報、SNMP のコミュニティ名、TOTP などがここに乗ります。

### 8.5 `api_tokens`
`token_hash`（sha256。平文は保存しません）と識別用の `token_prefix`、`scopes`（`text[]`）、`expires_at`（必須）、使用と失効の日時。強制されていなかった `object_filters` 列は migration 0199 で削除しました。

### 8.5b `user_sessions` / `user_recovery_codes`
`user_sessions`：ログインごとに 1 行（migration 0200）。`refresh_hash`（HttpOnly Cookie にあるリフレッシュトークンの sha256）と `prev_refresh_hash` + `rotated_at`（直前のものは複数タブの同時更新のため 60 秒間有効。その後に使うとセッション全体を取り消し）、`expires_at`（無操作による期限。更新のたびに延長）、`revoked_at` / `revoked_reason`、`method`（local / ldap / radius / oidc / saml）、`mfa`、`ip`、`user_agent`。アクセストークンはこの行の id を `sid` として持ちます。`user_recovery_codes`：10 個の TOTP リカバリーコードの argon2id ハッシュ。使用済みなら `used_at` が入ります。

### 8.6 `custom_field_definitions`
管理者が定義する項目で、対象の `object_type` は `subnet / ip / device` です。`field_type` は text / int / float / bool / date / select / multi_select / regex で、`options` / `validation_regex` / `required` / `display_order` を伴います。値は検証のうえ、各エンティティの `custom_fields` jsonb に保存されます。`(object_type, name)` に一意制約。

### 8.7 `user_preferences`
利用者ごと（主キーは user_id）：`locale`（zh-TW / en-US / ja-JP。言語を足すときは CHECK 制約もマイグレーションで広げる必要があります。忘れると、新しい言語を選んだ瞬間に保存だけが失敗し、画面には「保存に失敗しました」としか出ません）、`theme`、`timezone`、`calendar`（gregorian / minguo）、`page_size`、`table_columns`（jsonb。表ごとの表示列）、`pinned_subnet_ids`（jsonb。ダッシュボードの「よく使うサブネット」）、`pinned`（jsonb の `{namespace: [id…]}`。部屋・拠点・ラックなどの汎用のピン留めで、localStorage ではなくサーバー側に保存します）。なお、オンライン判定の猶予時間は全体設定（`system_settings.online_grace_minutes`）へ移り、個人の設定ではなくなりました。

### 8.8 `system_settings`
管理者向けのキー/値ストア（`key` が主キー、`value` は jsonb、`updated_by`）で、環境変数を上書きします。とりわけ、ホスト名 / ARP-MAC / 機器名 / 機器の型番 / OS を解決するための**ソース優先順位**、`online_grace_minutes`、LLM の設定、AI 対話の保持期間を保持します。

### 8.9 `notifications` / `webhook_subscriptions`
- **Notification**：アプリ内の利用者ごとの通知（`severity`、`title`、`body`、`link`、任意の `object_type` / `object_id`、`read_at`）。
- **WebhookSubscription**：外向きの通知（`target_url`、`events` の `text[]`、暗号化された HMAC の `secret`、`headers`、失敗の記録）。送信は `safe_http` の SSRF 検査を通ります。

### 8.10 `background_tasks`
長時間かかるジョブ（`librenms.sync` / `opnsense.sync` / `dns.sync` / `phpipam.migration` / `scanner.run` など）の統一的な記録です。`kind`、`status`（pending / running / succeeded / failed / cancelled）、`target_*`、`progress`（0〜100）、`summary`（jsonb）、各種日時。`/api/v1/tasks` で参照できます。

### 8.11 証明書の保管と配布：`certificate.py`
- **Certificate**：管理対象の証明書（`name`、`domains` / SAN、定期的な自動取得のための `source_type`（`none` / `url` / `sftp`）と `source_config` jsonb、`fetch_interval_seconds`、`last_fetch_at` / `last_fetch_error`）。
- **CertVersion**：アップロードまたは取得したバージョンごとに、`fingerprint_sha256`、`subject` / `issuer` / `serial`、`not_before` / `not_after`、`cert_pem` / `chain_pem`、AES-GCM で暗号化した秘密鍵（`key_enc` / `key_nonce`）、`is_current` を持ちます。中間証明書やルート証明書が欠けている場合は、システムの信頼ストアから補えます。
- **CertAgent**：ホストごとの配布エージェントで、`enroll_key_hash`、`scope_cert_ids`（jsonb。既定は拒否）、`device_id`（jt-ipam の機器への紐づけ。UI で名称と送信元 IP がリンクになります）、`last_source_ip` / `recent_sources`（同じキーを複数ホストで使っている場合の検出）、`agent_version`、`reported`（jsonb の配備状態）を持ちます。純粋な bash のエージェントが `X-Agent-Key` で証明書を取得し、nginx / apache / haproxy / Proxmox VE・PMG・PBS / Zimbra などへ配備します。設定テスト → 失敗時は元へ戻す → 再読み込み、という流れです。秘密鍵は対象範囲内のエージェントへ TLS 越しにのみ渡され、取得のたびに監査へ記録されます。期限やずれがあれば警告します。

---

## 9. 命名と索引の方針

- 主キー：エンティティは UUID（時系列順）、`audit_logs` と `phpipam_migration_mapping` は `bigint`。
- 列挙：`text` と CHECK 制約（PG の enum は値の変更が面倒なので避けています）。
- 時刻の列：常に `timestamptz`（UTC で保存）。
- ネットワーク型：ネイティブの `inet` / `cidr` / `macaddr`。包含や重複の判定のため、`subnets.cidr` と `ip_addresses.ip` に GiST の索引を張っています。
- 多態的な紐づけは `(object_type, object_id)` で表します（ケーブルの終端、連絡先の割り当て、暗号化された秘密、通知）。
- 論理削除は避けています。必要な場所ではアーカイブ（サブネットの `archived_at`）や失効日時（トークン）を使います。

---

## 10. マイグレーションの方針

- Alembic の自動生成は必ず人が確認します。そのまま適用することはありません。
- マイグレーションは実質的に前進のみですが、開発用に `downgrade()` は残します。
- 本番の前に、検証用または新規のコンテナで実行します。
