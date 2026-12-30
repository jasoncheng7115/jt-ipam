# jt-ipam 核心資料模型

> English: [DATA_MODEL.md](DATA_MODEL.md) · 日本語：[DATA_MODEL_ja.md](DATA_MODEL_ja.md)

> 後端：SQLAlchemy 2.0（async）+ PostgreSQL 16 + Alembic，使用原生 `inet` / `cidr` / `macaddr` / `citext` / `jsonb` 型別。主鍵一律用 UUID（少數高頻 / 鏈式 log 表用 `bigint`）。
>
> 本文件追蹤**目前**的模型，依 `backend/app/models/` 下的 ORM 整理。Migration 在 `backend/alembic/versions/`（最新約 0080）。以「實體＋重要關聯/外鍵」的角度描述，不逐一列出所有欄位。

---

## 一、ER 圖（核心）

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

## 二、IPAM 核心

### 2.1 `customers`：單位 / 管理單位 / 租戶
單位（管理單位）是 jt-ipam 的歸屬錨點。不同於 phpIPAM（只支援 section/subnet），`customer_id` 外鍵掛在 **section、subnet、IP 位址、裝置、機房、虛擬化叢集、VLAN** 上。單位範圍同時驅動 IP 關係鏈（例如 IP 只連到同單位的 VM）。

- `name`（唯一 slug）、`title`（顯示全名）、`description`、`contact`、`email`、`phone`、`address`。

### 2.2 `sections`（區段）
最上層分組。自參照 `parent_id`（SET NULL）做巢狀；`strict_mode`、`display_order`、選填 `customer_id`。

### 2.3 `subnets`（子網路）
- `section_id`（CASCADE，必填）、`master_subnet_id`（自參照巢狀）、`cidr`（原生 `cidr`）。
- `vlan_id`、`vrf_id`、`location_id`、`customer_id`、`gateway`（`inet`）、`dns_servers`（逗號分隔）。
- `is_pool`、`is_full`、`threshold_pct`（使用率通知）、`auto_dns`（保留欄位，目前沒有作用：jt-ipam 不會寫入 DNS 伺服器）。
- `archived_at`：非 NULL 表示已歸檔，資料保留但不顯示、不掃描，重疊檢查也忽略（歸檔子網路底下的 IP 一併隱藏）。
- **掃描**：`scan_enabled`、`scan_method`（`text[]`，預設 `{icmp}`）、`scan_agent_id`（外鍵 → scan_agents；有設定則該子網路改走該掃描代理，而非本機）、`scan_scope`（`auto`、`all`、`known`、`ranges`，預設 `auto`；CHECK 約束 `ck_subnets_scan_scope`）。`auto` 時超過 4,096 個位址的子網路會拿到掃描計畫：已知位址每輪掃、其餘背景探索（見 `services/scan_plan.py`）。
- `custom_fields`（jsonb）。`cidr` 建 GiST 索引。

### 2.4 `ip_addresses`（IP 位址）
- `subnet_id`（CASCADE）、`ip`（`inet`），`(subnet_id, ip)` 唯一，`ip` 建 GiST 索引。
- `hostname`（解析後的有效值）、`description`、`owner`、`note`、`state`（`active`/`reserved`/`offline`/`dhcp`/`used`）、`customer_id`、`device_id`。
- **MAC / 交換器位置**：`mac`（`macaddr`）、`mac_source`（目前 MAC 的來源，給 ARP 優先序用）、`switch_port`、`switch_port_confident`（由 FDB 推得；該 port 為 uplink/trunk 帶多個 MAC 時為 false）。
- **探測 / 掃描**：`exclude_from_ping`；`excluded_probes`（`text[]`），此 IP 略過的探測項目（icmp 與 `exclude_from_ping` 雙向同步）；`probe_last_run`（jsonb，`{probe: 時間}`，供「下次到期」顯示）。
- **OS 偵測**：`os_guess`（原始字串）、`os_family`（正規化家族 key，給前端配 icon；見 `core/os_fingerprint.py`）。
- **hostname 優先序**：`hostname_source_pin`，把有效 hostname 固定以某來源為準（NULL = 跟全域優先序）。各來源的原始 hostname 存在 `ip_hostname_observations`。
- **多源活躍度**：`discovery_source`（`manual`/`scanner`/`librenms`/`dns`/`proxmox`/`opnsense`/`phpipam`）、`last_seen_scanner`、`last_seen_librenms`、`last_seen_dns`、`effective_status`（小寫，如 `online`/`online (scanner)`/`online (librenms)`/`offline`）。
- `in_dhcp_lease`（由防火牆的 DHCP 租約自動標記）、`ptr_ignore`、`custom_fields`（jsonb）。

### 2.5 `ip_hostname_observations`
每個 `(ip, source)` 一筆，存該來源回報的 hostname。`IPAddress.hostname` 是依全域優先序加上單一 IP pin 從這些觀測值解析而來（解析邏輯在 `services/hostname.py`）。來源：manual / scanner / librenms / dns / proxmox / opnsense / wazuh / adguard。

### 2.6 `ip_change_log`
每筆 IP 異動的高頻歷史（created/deleted/hostname_changed/mac_changed/state_changed/online/offline/arp_changed/edited）。刻意**不**進稽核 SHA-256 鏈（sync 來的上下線 / ARP 事件太頻繁，塞進鏈會讓序列化變瓶頸）。保留 `ip_text` / `subnet_id` 快照，IP 刪除後歷史仍在（外鍵 SET NULL）。以 `(ip_id, created_at)` 建索引。

### 2.7 `nat_translations`
phpIPAM 的招牌 NAT，擴充對齊 OPNsense port-forward 規則。
- `type`（`one_to_one`/`many_to_one`/`port_forward`）、`src_ip_id`/`dst_ip_id`（外鍵 ip_addresses）、`src_port`/`dst_port`（加 `_to` 表埠範圍）、`protocol`、`src_interface`、`device_id`。
- OPNsense 對齊：`disabled`、`no_rdr`、`ip_version`、`src_not`/`dst_not`、`log`、`category`、`nat_reflection`、`pool_options`、`filter_rule`，以及 alias 參考（`src_alias`/`dst_alias`/`src_port_alias`/`dst_port_alias`/`redirect_alias`）。
- `disabled` 由各防火牆整合照規則在防火牆上的狀態同步（OPNsense 的 `disabled` 或 `enabled`、pfSense、FortiGate VIP 的 `status`、Palo Alto 的 `disabled: yes`、Check Point、MikroTik）；停用的規則照樣列出，但不算對外開放。
- 來源追蹤：`source_origin`（`manual` / `phpipam` / `opnsense:<fw_uuid>` / `pfsense:<fw_uuid>` / `fortigate:<uuid>` / `paloalto:<uuid>` / `sophos:<uuid>` / `vyos:<uuid>` / `openwrt:<uuid>` / `checkpoint:<uuid>` / `mikrotik:<uuid>`）+ `external_id`（兩者合起來唯一 = upsert 鍵）。

### 2.8 `ip_requests` / `ip_request_events`
IP 申請工作流，狀態機清楚（`pending → approved → fulfilled` / `rejected` / `cancelled`）。`ip_request_events` 是 timeline（每次狀態變化一筆）。核准時原子配發一個 IP（`allocated_ip_id`）。

---

## 三、掃描代理與探測模型

### 3.1 `scan_agents`（掃描代理）
多點掃描。代理部署在目標網段內（從中央主機跨網段掃描會被防火牆擋）。目前模型是 **push**：代理主動連向 server。
- `name`、`description`、`enabled`、`agent_url`（舊 pull 模型用，選填）。
- 驗證：`enroll_key_hash`（enrollment key 的 sha256，明文只在建立時回傳一次）給 push；`api_token_enc`/`api_token_nonce`（AES-GCM）給舊 pull。
- 遙測：`last_seen_at`、`last_error`、`agent_version`、`last_source_ip`。
- **探測設定**：`enabled_probes`（`text[]`，能力天花板，預設 `{icmp}`）、`probe_intervals`（jsonb `{probe: 秒}` 覆寫）、`available_probes`（`text[]`，代理回報它實際裝得起哪些 probe，給 UI 反灰用）、`force_scan_at`（admin「立刻執行一次」，代理下次 poll 取走後清空，本輪所有探測強制到期立即跑）。

### 3.2 三層探測解析
某個 IP 實際會跑的探測項目是：

```
agent.enabled_probes  ∩  subnet.scan_method  −  ip.excluded_probes
```

也就是「代理能力天花板」交集「子網路選的方法」，再扣掉「單一 IP 的排除項」。探測目錄與預設值在 `app/core/scan_probes.py`。

---

## 四、裝置與實體層

### 4.1 `devices`（裝置）
- `name`、`fqdn`、`primary_ip_id`（外鍵 ip_addresses，use_alter）、`type`（`server`/`switch`/`router`/`firewall`/`ap`/`storage`/`ipmi`/`other`）、`vendor`、`model`、`serial`、`customer_id`、`custom_fields`。
- 資產生命週期（migration 0273）：`lifecycle`（`planned`/`active`/`stock`/`retired`，預設 `active`，由人維護）、`asset_tag`、`purchased_on`、`warranty_until`、`support_until`。後兩個到期前會通知管理員，已除役的不通知。`expires_on` 與 `replace_months`（migration 0284）給要定期更換的東西用（例如 UPS 電池），到期前 30 天、7 天與當天通知。
- 機架耳（migration 0274）：`rack_ears`（預設 `true`）記錄設備有沒有裝機架耳，只影響機櫃圖的畫法。
- 直立安裝（migration 0282）：`side_mount`（可空，`left`/`right`，從 `rack_face` 那一面看）把長條 PDU 裝在機櫃側邊的走線空間，不佔 U 位。`side_col`（0 到 2）是第幾排，0 靠立柱；`side_u` 是下緣在第幾 U，`side_len` 是佔幾 U 高，`side_flip` 是電源線那一端朝下。`side_mount` 與 `u_position` 二選一，設定其中一個就清掉另一個。`top`（migration 0283）是直接放在機櫃頂端，左右位置與寬度沿用 `rack_slot`、`rack_slot_span`。
- 立起來擺（migration 0282）：`on_edge`（預設 `false`）記錄桌上型設備是立著擺的，例如層架上的 Mac mini，只影響機櫃圖的畫法。
- 前蓋板（migration 0275）：`front_bezel`（可空）記錄可拆的前蓋板有沒有裝；空值照型號預設（隨機附的當作有裝，選購的當作沒裝），只影響機櫃圖的畫法。
- 硬碟配置（migration 0278）：`front_layout`、`rear_layout`（可空，例如 `12x3.5`）記錄同一型號有好幾種機箱時這一台是哪一種；空值照型號預設，只影響設備圖。
- 遠端管理位址（migration 0279）：`mgmt_address`（可空，最多 255 字）是人填的 iDRAC、iLO、IPMI、Intel vPro 等介面的 IP、主機名稱或 http / https 網址，不要求已登錄成 IP 記錄。從 IP 記錄對到的管理介面是讀取時推算的，不另外存。
- 機櫃擺放：`location_id`、`rack_id`、`u_position`、`u_size`、`rack_face`（`front`/`rear`）、`rack_side`（`full`/`left`/`right`；半 U 裝置共用一個 U）。

### 4.2 `locations`（＝機房）與 `racks`（機櫃）
- **Location（機房）**：`name`（唯一）、`address`、`latitude`/`longitude`、`customer_id`、`floor_plan_path`（上傳的平面圖底圖；Location 同時當「機房」用）。平面圖欄位（遷移 0280）：`room_width_mm`/`room_depth_mm`（房間寬與深，兩個都有才照真實比例畫）、`floor_objects`（房間物件的 JSON 清單，最多 200 個：`id`、`type`＝`door`/`wall`/`column`/`cooling`/`panel`/`ups`/`cold_aisle`/`hot_aisle`/`text`，中心 `x`/`y` 與大小 `w`/`h` 都是 0..1 比例，`rot`、`label`）、`floor_plan_opacity`（底圖不透明度 0..100，空值＝100）。
- **Rack（機櫃）**：`location_id`、`name`、`u_height`（預設 42）、實體 `width_mm`/`depth_mm`（平面圖依真實腳印按比例呈現）、`seq`（由左到右排序）、`numbering`（`top-down`/`bottom-up`）、`face`（`front`/`rear`）、平面圖位置 `pos_x`/`pos_y`（0..1 比例）、`pos_rot`（順時針角度，0＝正面朝圖的下方）、`pos_w`/`pos_h`（畫出來的大小，只有房間沒設尺寸時才用）。
- **RackReservation（機櫃預留，`rack_reservations`，migration 0269）**：`rack_id`、`u_position`、`u_size`、`rack_face`（空值＝前後都佔）、`name`、`device_model_id`、`customer_id`、`planning_w`（預計用電，找空位時一起扣掉）、`expires_at`（過了就不再佔位）、`description`、`created_by`。預留中的 U 位不能放別的裝置。

### 4.2b `device_library` 與 `device_models`（裝置型號，migration 0269）
- **device_library**：型號庫的完整內容，主鍵 `slug`。`path` 與 `blob_sha`（上游檔案的 git 雜湊，每週更新只下載不同的）、`manufacturer`、`model`、`part_number`、`u_height`、`data`（連接埠、電源、插座、深度、重量、畫圖用的外形、插槽 `bays`）、`front_image` / `rear_image`（不再使用）、`search`。`path` 開頭是 `jt-ipam/` 的是 jt-ipam 自己補的型號。可以隨時重新下載，所以不在系統匯出裡。
- **插槽 `bays`**（在 `device_library.data` 與 `device_models.components` 裡）：每槽一筆 `key`（同一型號內不重複，例如 `pcie3`、`psu1`）、`name`、`kind`（`pcie`、`ocp`、`boss`、`uplink`、`psu`、`other`），規格有寫才有 `position`、`side`（`front` 或 `rear`）、`height`（`fh` 全高、`lp` 半高）。規格沒列電源時，套用型號依 `psu` 插槽建立電源埠。
- **module_library**（migration 0276）：同一個型號庫的擴充卡與電源模組，主鍵 `slug`。`path`、`blob_sha`、`manufacturer`、`model`、`part_number`、`kind`（裝得進哪一種插槽）、`data`（連接埠，名稱保留 `{module}` 範本；電源、說明、重量）、`search`。更新方式與 `device_library` 相同，也不在系統匯出的核心資料裡。
- **card_models**（migration 0277）：這個站台用過的擴充卡種類。`library_key`（唯一：`library:` 型號庫、`builtin:` 內建、`custom:` 自訂，同一種卡只有一筆）、`manufacturer`、`model`、`part_number`、`kind`、`height`（`fh`、`lp` 或空值）、`ports`、`customized`、`description`。規格在安裝當下複製一份，型號庫之後更新不影響已經裝好的。
- **device_cards**（migration 0277）：裝在裝置上的卡。`device_id`（刪除裝置時一起刪）、`bay_key`（型號 `bays` 裡的代號，`(device_id, bay_key)` 唯一）、`card_model_id`（用著的種類不能刪）、`serial`、`notes`。
- **device_models**：站台選用或自訂的型號。`library_slug`（來源，自訂的是空值）、`customized`（改過規格就不再跟著更新）、`device_type`、`u_height`、`full_depth`、`airflow`、`weight_kg`、`planning_w`、`components`、`front_image` / `rear_image`（上傳目錄裡的檔案）、`notes`。`devices.device_model_id` 指向這裡，刪除型號時清空，不影響裝置。

### 4.2c `relay_nodes`、`relay_node_scopes`、`relay_sessions`（轉送節點，migration 0271）

- **RelayNode（`relay_nodes`）**：`name`（唯一）、`public_url`（瀏覽器連線用的 `https://主機[:埠]`）、`enabled`（檢查全部通過才能打開）、`kinds`（`rdp`、`vnc`、`sunshine`）、`max_sessions`、`priority`（小的優先）、`all_subnets`、`tls_source`（`managed` 用 `certificate_id` 那張憑證，`file` 用節點上的檔案，`self_signed`）、`key_hash` 與 `enroll_hash`（節點金鑰與一次性登記碼的 SHA-256，不存原文）、`version`、`protocol`、`tls_mode`、`last_seen_at`、`status`（節點回報的元件、憑證與主機負載）、`verified_at`/`verified_url`（從管理員的瀏覽器測試通過的時間與當時的網址，網址改了就要重測）。
- **RelayNodeScope（`relay_node_scopes`）**：`all_subnets` 關閉時負責的範圍，`object_type`（`section` 含下層、`subnet`）與 `object_id`。
- **RelaySession（`relay_sessions`）**：經由節點的一次連線：節點、使用者、IP、`kind`、`status`（`connecting`、`active`、`closed`、`failed`）、`last_beat_at`、`stop_reason`（要節點結束它的原因）、`reason`、`detail`（埠、帳號名稱、流量；不含密碼）。Sunshine 的另外有 `sunshine_session_id`，PC 的使用權與收尾仍看 `sunshine_sessions`。結束的紀錄保留 90 天。

### 4.3 佈線：`device_ports`、`cables`、`cable_terminations`
NetBox 風但精簡（一張多型 termination 表，不拆多表）。
- **DevicePort**：裝置上的連接埠/介面；`type`（`network`/`front`/`rear`/`console`/`power`）、`peer_port_id`（front↔rear 對應，做跳接面板穿透）、`position`、`mac_address`（此埠自身實體 MAC，如 LibreNMS `ifPhysAddress`，非學到的對端 MAC）。`(device_id, name)` 唯一。
  - 屬於擴充卡的埠（migration 0277）：`card_id` 與 `card_port`（第幾孔，同一張卡不重複）。裝卡時新建的埠 `source_origin` 是 `card`；整合同步與清除都不會刪掉有 `card_id` 的埠。`type` 另有 `sas`（SAS 卡的插孔，不算網路埠）。
  - 埠的 VLAN 設定（migration 0256，唯讀，不能手動改）：`vlan_mode`（`access` / `trunk`；只知道 PVID 時是 null）、`pvid`、`untagged_vlans` 與 `tagged_vlans`（整數陣列，有 GIN 索引）、`vlan_source`（`snmp:<目標>`、`mikrotik:<路由器>` 或 `librenms:<實例>`）、`vlan_seen_at`。SNMP 收集（Q-BRIDGE-MIB，或傳統 Cisco IOS 的 VLAN 成員與 VTP trunk 表）與 MikroTik（bridge 埠的 PVID 與 bridge VLAN 表）回報完整成員；LibreNMS 只有 PVID（`ifVlan`），不會蓋過完整成員。有 tagged VLAN 就是 `trunk`，否則是 `access`。讀取失敗或格式認不出來不清任何資料；完整讀到時才清掉不再回報 VLAN 的埠。
- **Cable**：`label`、`type`（`cat6`/`fiber-mm`/`fiber-sm`/`power`）、`color`、`length_m`、`status`（`planned`/`connected`/`decommissioned`）。
- **CableTermination**：纜線兩端；`side`（`A`/`B`）、多型 `(object_type, object_id)`（device / 跳接面板埠 / 插座…）、`port_label`。Cable Trace 沿這些端點加上埠的 `peer_port_id` 連結做多跳穿透。

### 4.4 電力：NetBox 風
- **PowerPanel** → **PowerFeed**（`voltage_v`、`amperage_a`、`phase` single/three、`supply_type` ac/dc、選填 `rack_id`）→ **PowerOutlet**（`feed_id`、`rack_id`、`label`）。
- **DevicePowerPort**：裝置側電源埠（PSU / 電源輸入，如 PSU1/PSU2）、`outlet_id`（外鍵 power_outlets；NULL = 尚未接線）、`max_watts`。一台裝置可有多個，故能建模雙電源跨 A/B 迴路備援。

---

## 五、全域基礎設施（進階資源）

這些屬全域基礎設施（無法逐物件授權）；UI 是否顯示由 `require_global_read` 控管。皆支援 CRUD/PATCH。

- **`vlan_domains` / `vlans`**：VLAN `number`（1–4094，同 domain 內唯一）、`name`、選填 `customer_id` / `section_id`。**`device_vlans`** 對應 `librenms_devices ↔ vlans`（pull-only，由 LibreNMS sync 寫入；刻意掛在 LibreNMS 裝置而非 jt-ipam Device）。
- **`vrfs`**：`name`（唯一）、`rd`（Route Distinguisher）、`allow_overlap`。
- **`asns`**：`asn`（bigint，唯一）、`rir`、選填 `tenant_id`。
- **租戶**：`tenant_groups`（自參照）→ `tenants`（`slug`、`group_id`）。
- **電路**：`providers` → `circuits`（`cid` 同 provider 內唯一、`type_id` → `circuit_types`、`status`、日期、`monthly_fee_cents`、`commit_rate_kbps`、非對稱 `up_kbps`/`down_kbps`、選填固定 IP 欄位 `ip_address`/`gateway`/`netmask`/`dns_servers`、`device_id` 指 WAN 端裝置、`tenant_id`）。
- **聯絡人**：`contact_groups`（自參照）、`contact_roles`、`contacts`，以及 `contact_assignments`（用多型 `(object_type, object_id)` 把聯絡人＋角色指派到任意物件）。
- **無線**：`wireless_ssids`（`ssid`、`auth_type`、`vlan_id`、`tenant_id`）、`wireless_links`（點對點 A/B 裝置）。
- **VPN**：`vpn_tunnels`，含 `type`（ipsec_ikev1/ikev2/wireguard/openvpn/l2tp/vxlan/vpls/evpn/other）、A/B 裝置＋端點、WireGuard `local_public_key`/`peer_public_key` 供可靠對接、`pairing_method`（`wireguard_pubkey` 可靠 / `ipsec_endpoint` best-effort）供 UI 標示可信度。

---

## 六、整合

每個整合都有一張 **instance** 表（連線 metadata；API key/密碼以 AES-GCM 加密，多以雙欄 `*_enc` / `*_nonce` 或透過 `encrypted_secrets` 儲存），加上若干 **synced** 表（pull-only 快取）。

### 6.1 LibreNMS：`librenms.py`
- **LibreNMSInstance**：`api_url`、加密 token、各項開關（`sync_devices`/`sync_arp`/`sync_fdb`/`sync_vlans`/`use_for_status`/`auto_add_devices`/`auto_create_ips`）、`scope_subnet_ids`（jsonb，限定 IP 解析範圍，化解重疊網段）、間隔＋last_sync/error。`auto_create_ips`（預設開啟）會在受監控裝置的主 IP 落在「既有且符合 scope」的子網路時，自動建立一筆 `ip_addresses`。
- **LibreNMSDevice**：拉回的裝置（`legacy_device_id` = LibreNMS id）、`hostname`/`sysname`/`primary_ip`/`hardware`/`os`/`status`、`jt_ipam_device_id` 連結。
- **ARPEntry**：來自 `/resources/ip/arp/` 的 IP↔MAC，含 `interface`/`vrf`，用來補 IP 的 MAC。
- **FDBEntry**：來自 `/devices/{id}/fdb` 的 MAC 位置（`port_name`、`vlan_id_num`），用來推導交換器埠。

### 6.2 Wazuh：`wazuh.py`
- **WazuhInstance**：`api_url`、`api_user` + 加密密碼、`verify_tls`。
- **WazuhAgent**：每次 sync 的代理（`agent_id`、`ip`、`status`、OS/版本、`group`、keep-alive），透過 `jt_ipam_address_id` 對應到 IP。`cve_summary_at` 仍在；兩個 CVE 計數欄位已於 `0138` 移除：它們從來沒有任何程式在寫。Wazuh 4.8 起 manager API 沒有漏洞端點，而一個永遠是 null 的欄位讀起來像「查過了，沒有漏洞」，不是「從來沒查過」。

### 6.3 OPNsense 防火牆：`firewall.py`、`firewall_rule.py`、`nat.py`、`dhcp.py`
- **OPNsenseFirewall**：加密 `api_key` + `api_secret`、`verify_tls`、同步開關（`sync_dhcp`/`sync_arp`/`sync_openvpn`/`sync_rules`/`sync_nat`/`sync_aliases`），以及 `expose_dsv`（opt-in：把該防火牆的 規則 label→alias 與 alias→members 對外提供成 Graylog DSV）。
- **OPNsenseAliasMapping**：jt-ipam 範圍 → OPNsense alias 的推送規則；`selector`（jsonb：section/subnet/tag/custom_field）、`direction`（push/pull/both）、上次同步狀態。
- **OPNsenseSyncedAlias**：從 OPNsense 拉回的 alias（唯讀檢視用，`content`、`member_count`）；也是 alias→members DSV 的來源。
- **OPNsenseRuleLabel**：從 `pf_statistics` 解析，把 filterlog 的 `rid`（pf 規則 label）對應到規則引用的 alias：`label`/`action`/`interface`/`alias_names` jsonb，給規則→alias 的 Graylog DSV 用。
- **OPNsenseRule**：拉回的防火牆規則唯讀快取（`legacy_uuid`、action/interface/direction/protocol、src/dst net & port、`raw` jsonb）。
- **DHCPPoolRange**：從防火牆（Kea/ISC）同步回的 DHCP 發放範圍，含 `subnet_cidr`、`start_ip`/`end_ip`；落在範圍內的 IP 標示為 DHCP。排除區間已經扣掉（中間有洞的範圍存成好幾列）。
- **DHCPExclusion**：DHCP 伺服器設定的排除區間（`dhcp_exclusions`：Windows DHCP、FortiGate exclude-range、Technitium、Check Point 的 exclude pool），跟發放範圍一樣逐來源寫入；只用來把位址標成「DHCP 排除」。
- **TechnitiumDhcpServer** / **TechnitiumDhcpScope**：Technitium DHCP 整合（`technitium_dhcp_servers`，token 加密存在 `token_enc`/`token_nonce`）與它的範圍鏡像（`technitium_dhcp_scopes`：發放範圍、排除區間、`server_address`，以及發給用戶端的 `router`/`dns_servers`/`ntp_servers`/`wins_servers`，IP 變更評估會讀）。發放範圍、保留、租約寫進共用的 DHCP 表，`source_type = technitium`；Technitium DNS 是 `dns_servers.type` 的一種。

> **Graylog DSV**（token 保護的 `/api/v1/lookup/...` 端點）：全域 IP→hostname/FQDN、每台防火牆的 `rid → alias` 與 `alias → members`（受 `expose_dsv` 控制）、每個 PVE 叢集的 `vmid → VM 名稱`；供 Graylog「DSV File from HTTP」配接器抓取（key 欄=0、value 欄=1）。

### 6.3b pfSense 防火牆：`pfsense.py`（獨立設定頁，不與 OPNsense 共用）

透過第三方 **pfSense-pkg-RESTAPI**（pfrest.org；base `/api/v2`、`X-API-Key`）與 pfSense 溝通。

- **PfSenseFirewall**：加密 `api_key`、`verify_tls`、同步開關（`sync_dhcp`/`sync_arp`/`sync_aliases`/`sync_rules`）、`expose_dsv`，以及精簡的 `rules`（jsonb）快取。以 `scope_subnet_ids` 限定範圍。
- **PfSenseSyncedAlias**：抓回的別名（`members`、`alias_type`）供唯讀檢視；也餵 alias→members 的 Graylog DSV。
- pfSense 的 NAT port-forward 會同步進同一張 `nat_translations` 表、`source_origin = pfsense:<fw_uuid>`，與 OPNsense NAT 並列（可依來源篩選）。

### 6.3c Check Point：`checkpoint.py`（Beta，migration 0194）

透過 Management API（`POST <url>/web_api/<指令>`、`X-chkp-sid`）連**管理伺服器**（Security Management Server / Multi-Domain，R81.20），唯讀：登入時要求唯讀工作階段，結束一定登出。一台管理伺服器管很多閘道與政策套件，所以整合單位是管理伺服器，不是閘道。

- **CheckPointServer**（`checkpoint_servers`）：`api_url`、`verify_tls`、`auth_mode`（`api_key` / `password`，後者搭配 `username`）、加密的 API key 或密碼 `secret_enc`/`secret_nonce`（AAD `checkpoint_server:{id}:secret`）、`domains`（留空＝單一管理伺服器；Multi-Domain 每個網域各登入一次）、`packages`（留空＝全部）、同步開關（`sync_objects`/`sync_policies`/`sync_nat`）、`scope_subnet_ids`，以及上次結果（`api_version`、`last_summary`、`last_error`）。
- **CheckPointGateway**（`checkpoint_gateways`）：管理伺服器上登記的閘道與伺服器（`domain`、`uid`、`name`、`gw_type`、`ipv4_address`、`version`）；位址會列入未授權 DHCP 的允許清單與 IP 變更評估。
- **CheckPointObject**（`checkpoint_objects`）：網路物件（host、network、address-range、group、group-with-exclusion），含顯示用的 `value` 與群組 `members`；IP 詳細資料的防火牆反查以它比對。
- **CheckPointRule**（`checkpoint_rules`）：依 `domain` / `package` / `layer`（內嵌層標成「上層 › 內嵌層」）存的存取規則，含 `section`、`rule_number`、`action`、`enabled`、來源/目的/服務名稱、`source_negate`/`destination_negate`、`install_on`、`hits` 與 `last_hit_at`。
- 目的地 NAT 以 `port_forward` 寫進共用的 `nat_translations` 表，`source_origin = checkpoint:<server_uuid>`。
- 第二階段（`checkpoint_gaia.py`，migration 0195）：**CheckPointGaiaTarget**（`checkpoint_gaia_targets`）是一台閘道的 Gaia API 連線，掛在管理伺服器底下（`server_id`、對照鏡像閘道用的 `gateway_uid`/`domain`（選用）、`gaia_url`、`username`、加密的密碼 `secret_enc`/`secret_nonce`（AAD `checkpoint_gateway:<id>:gaia_secret`）、`verify_tls`、`sync_dhcp`（唯讀，預設開）、`allow_scripts`（migration 0196 起預設開；用 `run-script` 跑寫死的讀取指令，要能執行指令的帳號；沒有權限時同步記在 `last_summary.skipped`，不算失敗）、`sync_arp`、`sync_leases`、`scope_subnet_ids`（選用，空＝沿用管理伺服器的範圍）、`sync_interval_seconds`、`api_version`、上次同步狀態）。**CheckPointDhcpSubnet**（`checkpoint_dhcp_subnets`）是閘道 DHCP 伺服器的子網路鏡像（`subnet_cidr`、`enabled`、`default_gateway`、`dns_servers`、`domain_name`、租期、原始 `pools`），給 IP 變更評估用。發放範圍、租約旗標、主機名稱寫進共用表，`source_type`/`source = checkpoint`、`source_id` 是那筆 Gaia 連線；ARP 與租約在 `ip_addresses.arp_seen` 記成 `arp:checkpoint`（會過期，用鄰居的確認時間推回）與 `lease:checkpoint`（不會過期）。VPN 狀態沒有同步。

### 6.3d Sophos Firewall：`sophos.py`（Beta，migration 0252）

- **SophosFirewall**（`sophos_firewalls`，migration 0252，Beta）：`api_url`（WebAdmin 網址含埠號，XML API 路徑自動加上）、`username`、加密的密碼 `password_enc`/`password_nonce`（AAD `sophos_firewall:{id}:password`；XML API 沒有金鑰，每次請求都帶帳密）、`verify_tls`、`api_version`（從回應讀，僅顯示用）、`sync_arp` / `sync_rules` / `sync_hosts` / `sync_nat` / `sync_vpn`、`scope_subnet_ids`。
- **SophosRule**（`sophos_rules`）：以 `name` 為識別的防火牆規則，含 `position`（比對順序）、`policy_type`、`action`、`disabled`、來源/目的區域、網路與服務、`raw`。
- **SophosHostObject**（`sophos_host_objects`）：IP Host（`kind=address`，`obj_type` 為 IP / Network / IPRange / IPList）、IP Host Group（`group`、`members`）與 FQDN Host（`fqdn`）；NAT 規則寫的是這些物件名稱，同步時先換成位址再連到 IP 記錄。

### 6.3e VyOS 與 OpenWrt：`vyos.py`、`openwrt.py`（Beta，migration 0253）

- **VyOSRouter**（`vyos_routers`）：`api_url`、加密的 API 金鑰 `api_key_enc`/`api_key_nonce`（AAD `vyos_router:{id}:api_key`）、`verify_tls`（預設 false：出廠是自簽憑證）、`version`（從 `/info` 讀）、`sync_arp` / `sync_dhcp` / `sync_rules` / `sync_nat` / `sync_vpn`、`scope_subnet_ids`。只呼叫 `/retrieve`、`/show`、`/info`。
- **VyOSRule**（`vyos_rules`）：以 `ruleset`（`ipv4 forward filter`、`ipv4 name LAN-IN`；1.3 是 `name LAN-IN`）＋`number` 為識別的防火牆規則，含 `action`、`disabled`、`source`/`destination`（位址或 `group:<名稱>`）、`protocol`、`dst_port`、`raw`。**VyOSGroup**（`vyos_groups`）：address / network / port / domain 群組與 `members`。
- **OpenWrtRouter**（`openwrt_routers`）：`api_url`（LuCI；`/ubus` 自動加上）、`username`、加密的密碼 `password_enc`/`password_nonce`（AAD `openwrt_router:{id}:password`）、`verify_tls`（預設 false）、`version`（從 `system board` 讀）、`sync_arp` / `sync_dhcp` / `sync_rules` / `sync_nat`。
- **OpenWrtRule**（`openwrt_rules`）：fw4 的 `rule` 區段，以 uci 的 `section` 為識別，含 `position`、`name`、`target`、區域、`source`/`destination`（位址或 `ipset:<名稱>`）、`proto`、`dest_port`。**OpenWrtIPSet**（`openwrt_ipsets`）：ipset 的 `match` 與 `members`。
- 兩家的目的地 NAT / 埠轉發寫進 `nat_translations`（`vyos:<id>` / `openwrt:<id>`），DHCP 範圍、固定配置與租約寫進共用的 DHCP 表（`source_type` 為 `vyos` / `openwrt`）。

### 6.3f DrayTek Vigor 與 VigorACS：`draytek.py`（Beta，migration 0254；依原廠文件實作、尚未實機驗證）

- **DrayTekRouter**（`draytek_routers`）：`host` / `port`（LAN 端的 SSH）、`username`、加密的密碼 `password_enc`/`password_nonce`（AAD `draytek_router:{id}:password`）、釘選的 `host_key` 與 `host_key_fingerprint`（空的＝還沒核對、不採集）、SSH 警語確認 `ssh_ack_by` / `ssh_ack_at` / `ssh_ack_version`（警語改版後舊的確認作廢）、`sys version` 讀到的 `model` / `firmware` / `serial`、`dataset_status`（每個資料集：ok / partial / not_provided / denied / format_unknown / incomplete / error，含筆數、時間與錯誤；`login` 記錄帳密錯誤或主機金鑰改變，排程因此停止重試）、`wan_status`、`sync_ports` / `sync_vlans` / `sync_nat` / `sync_arp` / `sync_dhcp` / `sync_vpn`、`scope_subnet_ids`。只送常數清單裡的查詢指令。
- **DrayTekPort**（`draytek_ports`）：`port status` 的每一列（`port`、`link`、`speed`、`duplex`、`raw`），認得出表頭才有資料。**DrayTekVLAN**（`draytek_vlans`）：`vlan_index`、`vid`、`enabled`、`global_enabled`、`priority`、`members`（只代表成員，看不出 tagged / untagged 或 PVID）、`subnet`（LAN1…）。
- **DrayTekACS**（`draytek_acs_servers`）：`base_url`、`username`、加密的密碼（AAD `draytek_acs:{id}:password`）、`verify_tls`（預設 true）、`group_name`、`tree_type`（1 全部、2 只有啟用的）、`read_parameters`（預設 false）、`dataset_status`。**DrayTekACSDevice**（`draytek_acs_devices`）：`acs_device_id`、`device_name`、`serial`、`connection_request_url` / `reported_ip`、`acs_state`（offline / not_listed_offline / unknown / not_in_inventory）、選用的 `model` / `firmware` / `wan_ip` / `uptime_seconds`、`device_id`（先以序號、再以唯一名稱對應）。
- NAT（Port Redirection / Open Ports / DMZ）寫進 `nat_translations`（`draytek:<id>`，外部 id 用原生索引），LAN 的 DHCP 發放範圍與租約寫進共用的 DHCP 表（`source_type` 為 `draytek`），ARP 與租約寫進 IP 證據（`arp:draytek`、`lease:draytek`），LAN-to-LAN 設定檔寫進 `vpn_tunnels`（`draytek:<id>`；狀態代表設定檔是否啟用）。`vpn list <n> out` 裡的密碼與預先共用金鑰在儲存前就丟掉。

### 6.3g FortiGate SD-WAN：`fortigate.py`（Beta，migration 0255；依 Fortinet 文件實作、尚未實機驗證）

- **FortiGateFirewall** 新增 `sync_sdwan`（預設開，`server_default true`：升級後既有的 FortiGate 自動開始讀；沒開 SD-WAN 的裝置就是零筆）。
- **FortiGateSdwanMember**（`fortigate_sdwan_members`）：以 VDOM 區分，`seq_num`、`interface`、`zone`、`gateway` / `source`（0.0.0.0 表示動態，存成 null）、`priority`、`cost`、`weight`、`enabled`、`comment`。讀自 `cmdb/system/sdwan`（6.2 是 `cmdb/system/virtual-wan-link`）。
- **FortiGateSdwanHealth**（`fortigate_sdwan_health`）：每個效能 SLA（health-check）在每個成員介面上一列；ADVPN 捷徑（`child_intfs`）各自一列，`parent` 記母介面。設定欄位 `server`、`protocol`、`sla_targets`（延遲 / 抖動 / 遺失率門檻），加上 `monitor/virtual-wan/health-check` 的狀態：`status`（up / down；null 表示 FortiOS 沒回報，不代表斷線）、`latency_ms`、`jitter_ms`、`packet_loss`、`sla_met`、`session_count`、`tx_bandwidth` / `rx_bandwidth`、`state_changed_at`。
- **FortiGateSdwanRule**（`fortigate_sdwan_rules`）：SD-WAN 規則（`service`），`rule_id`、`name`、`mode`、`src`、`dst`、`members`（依序的成員介面名稱）、`health_checks`。
- 每輪以 VDOM 為單位整份取代。設定讀不到時這一段失敗、不清任何資料；只有狀態讀不到時設定照樣更新，該 VDOM 保留上一次的狀態。三張表都跟著防火牆 CASCADE，系統匯出時列為同步資料。IP 變更評估會讀 `gateway`、`source` 與 `server`。

### 6.4 Proxmox 虛擬化：`virt.py`
- **ProxmoxInstance**：PVE API 連線（`api_url` + `extra_api_urls` 供節點換手、`auth_username`/`auth_token_id`、secret 走 `encrypted_secrets`、`verify_tls`）。
- **VirtCluster**：Proxmox 叢集（`type`、`is_standalone`、`location_id`、`tenant_id`、`customer_id`）。
- **VirtualMachine**：VM/CT（`legacy_vmid`、`node`、`kind` vm/ct、`status`、vcpus/memory/disk）、`primary_ip_id`、`device_id` 連結、`is_template`。
- **VMInterface**：`mac`、`primary_ip`、`bridge`、`vlan_id`。

### 6.5 DNS：`dns.py`
- **DNSServer**：provider 抽象 `type`（powerdns/bind9/unbound_opnsense/windows_dns/univention_ucs/technitium/cloudflare）；密鑰在 `encrypted_secrets`，非機密設定在 `extra_config`（`windows_dns` 用 `username`、`use_ssl`（預設 HTTP 5985 並強制 NTLM 加密，或 HTTPS 5986；存檔時一律寫明，migration 0197 把之前建立的伺服器明確記成 HTTPS）、選用的 `winrm_port`、`verify_tls`）；`compare_group_id`（選用，`ON DELETE SET NULL`）表示屬於哪個比對群組。`cloudflare` 是公開 DNS（`PUBLIC_DNS_TYPES`）：紀錄不算一致性、不當主機名稱來源、不能加入比對群組。
- **DNSZone**：`type`（forward/reverse）、`managed`、`associated_subnet_ids`（`uuid[]`）。
- **DNSRecord**：`type`（A/AAAA/PTR/CNAME/MX/TXT/SRV/NS/SOA/CAA）、`source`（manual/from_ipam/from_dns_pulled）、`consistency_state`（consistent/dns_only/ipam_only/mismatch）供不一致報表、選填 `ipam_address_id` 反向連結。`name_norm`/`value_norm`（migration 0203）是正規化後的完整名稱與值（小寫、去結尾點、相對名稱補上 zone、IPv6 標準寫法），每次同步都會填，讓不同產品的紀錄可以比對與合併。 公開 DNS 的紀錄另有 `proxied`（經過 Cloudflare 代理：`value` 是來源站，外面查到的是 Cloudflare 的位址）與 `comment`（migration 0262），其他來源留空。
- **DNSCompareGroup** / **DNSCompareGroupDiff**（`dns_compare_group.py`，migration 0203）：內容應該一致的伺服器（jt-ipam 不會在它們之間同步紀錄，只比對拉回來的資料；`dns_compare_groups`：唯一的 `name`、`description`、`notify_enabled`、`grace_minutes`（0 到 1440），上次比對的 `last_checked_at`/`last_status`（ok/pending/mismatch/incomplete/single/incompatible）/`last_message`，讓同一批差異只通知一次的 `alerted_at`，以及 `excluded_zones`（migration 0204：不比對的 zone，正規化後的名稱；給只複寫部分 zone、或某台另外放自己 zone 的情況））。每台成員拉取完就比對整組，只用已經拉回來的紀錄；Unbound（OPNsense）只能和 Unbound 同組，AD 的服務定位資料（`_msdcs`、`TrustAnchors`、`DomainDnsZones`、`ForestDnsZones`）不比對。`dns_compare_group_diffs` 是目前的差異：`kind`（zone/record）、`zone`、`name`、`type`、`value`、`present_on`/`missing_on`（伺服器 id 的 jsonb 清單）、`key_hash`（同組唯一）、`first_seen_at`（有這筆的伺服器拉取的時間，也就是資料的時間）、`confirmed_at`（0204：每一台沒有的伺服器都在 `first_seen_at` 加寬限時間之後重新拉取過、仍然沒有才寫入；成員是依序拉取的，用比對當下的時鐘判斷會拿別台的舊資料下結論）、`last_seen_at`。兩邊恢復一致時整列刪除。
- **CfTunnel** / **CfTunnelIngress** / **CfTunnelRoute**（`cloudflare.py`，migration 0263）：Cloudflare Tunnel，掛在 `cloudflare` 的 DNSServer 底下（刪掉伺服器就一起刪）。`cf_tunnels`：`account_id`/`account_name`、`tunnel_id`（Cloudflare 的 UUID，同一台伺服器唯一）、`name`、`status`（healthy/degraded/down/inactive）、`config_source`（cloudflare/local）、`config_ok`（服務清單讀到了沒有；false 不等於沒有服務）、`connectors`（jsonb：連線中的 cloudflared）、`host_ip_id`（管理員指定 cloudflared 跑在哪台，`ON DELETE SET NULL`，同步不會改它）。`cf_tunnel_ingress`：照順序的服務（`hostname`、`path`、`service`、`scheme`/`host`/`port`、`no_tls_verify`、`access_required`）。`cf_tunnel_routes`：給 WARP 使用者的內部網段（`network` cidr、`comment`、`virtual_network`）。服務對到哪台主機在讀取時才算，不存起來。`dns_servers.feature_status`（0263，jsonb）記錄選用權限讀不讀得到。
- **CfAccessApp** / **CfZoneSecurity** / **DNSPublicChange**（`cloudflare.py`，migration 0264）：`cf_access_apps` 是 Cloudflare Access 的應用程式：`app_id`（同一台伺服器唯一）、`name`、`type`、`hosts`（jsonb：保護的「主機名稱[/路徑]」，可以有萬用字元）、`policies`（jsonb：照優先序的名稱、決定、是否對所有人）、`protection`（login/everyone/bypass/service，由政策算出）、`session_duration`。`cf_zone_security` 每個 DNSZone 一筆：`ssl_mode`、`min_tls_version`、`always_use_https`、`certs`（jsonb：種類、狀態、涵蓋的名稱、簽發單位、到期日）、`settings_at` 與 `certs_at`（各自讀到的時間；空的表示沒有權限或還沒讀）、`tried_at`（排下一輪的順序）。`dns_public_changes` 是公開 DNS 的異動，保留 90 天：`zone`/`name` 存文字（網域移走後還看得懂）、`type`（紀錄類型，整個網域出現或消失時是 `ZONE`）、`change`（added/removed/changed）、`before`/`after`（jsonb：值與是否經過代理）、`at`。三張都跟著 DNSServer 或 DNSZone 一起刪除。

### 6.6 AdGuard Home：`adguard.py`
- **AdGuardInstance**：HTTP basic-auth（加密密碼）、`sync_clients` / `sync_rewrites` 開關。pull-only 補充 IPAM 資料。

### 6.7 phpIPAM 遷移：`migration_mapping.py`
- **PhpIPAMMigrationMapping**：`(object_type, legacy_id)` → `jt_ipam_id`，附 `last_synced_hash`（canonical JSON 的 sha256）供 idempotent 重跑 / 偵測變更，及 `last_seen_at` 供偵測刪除。

### 6.8 OUI：`oui.py`
- **OUIVendor**：IEEE MAC 廠商對照。PK = 6 位 hex `prefix`（前 24 bits）、`short_name` / `name`、`source`（Wireshark `manuf`，每月更新）。

---

## 七、AI / LLM

- **`ai_chat_conversations`**（屬某 user，`title` 取自第一句問題）→ **`ai_chat_messages`**（`role` user/assistant、`content`、`model`、`elapsed_ms`；`created_at` 用 `clock_timestamp()` 保證同回合 user→assistant 排序正確）。只存最終問答，不存 tool trace（含內部資料）。保留天數由 admin 透過 `system_settings.ai_chat.retention_days` 設定。

---

## 八、安全、RBAC 與系統

### 8.1 `users` / `groups` / `user_group_members`
- **User**：`username`/`email`（citext 唯一）、`password_hash`（argon2id；外部驗證為 NULL）、`auth_provider`（local/ldap/radius/saml/oidc）、`external_subject`、`is_active`、`is_admin`、加密 TOTP（`totp_secret_enc`/`totp_nonce`）、帳號鎖定（`failed_login_count`/`locked_until`，TOTP 驗證碼錯誤也算）、`last_login_at`/`last_login_ip`、`tokens_valid_after`（早於這個時間簽發的存取權杖一律拒絕：強制登出、停用、管理員重設密碼時設定）、`totp_last_step`（最後用過的 TOTP 時間步，驗證碼不能重放）。CHECK：local 使用者必須有密碼。
- **Group**：`name`（citext 唯一）、`is_builtin`。成員透過 `user_group_members`（複合 PK）。

### 8.2 `permissions`：物件層級 RBAC（預設關閉，A01）
物件層級授權：`(object_type, object_id, principal_type, principal_id, level)`。
- `object_type` ∈ `customer / section / subnet / ip / device / rack / location`（可以給讀取、編輯、管理）與 `infra / dns_server / dns_zone`（只有讀取，migration 0267）、`firewall / virt_cluster`（只有讀取，migration 0268）。
- `infra` 是全域資料（防火牆、NAT、VPN、虛擬化、VLAN、VRF、全部 DNS），只有萬用授權。0267 以前任一類的萬用授權就隱含這個權限，升級時替那些對象補上 `infra`。`dns_server` 涵蓋它的網域。`firewall` 放任何一家防火牆或路由器整合的 ID（種類見 `services/nat_sources.SOURCES`），涵蓋 `source_origin` 指到它的 NAT 規則與 VPN 通道；`virt_cluster` 是 `virt_clusters.id`。
- `object_id` NULL = 萬用（該類型全部）。
- `principal_type` ∈ `user / group`；`level` ∈ `read / write / admin`。
- `(object_type, object_id, principal_type, principal_id)` 唯一。未授權 = 無存取。`visible_ids()` 回 None（全部可見：admin 或萬用）/ set（限定）/ 空 set（無）；列表 / 詳細資料 / 搜尋 / 儀表板彙總 / 計數全部都要依此縮放。

### 8.3 `audit_logs`：SHA-256 鏈（A08）
`bigint` PK；`actor_user_id`/`actor_ip`/`actor_user_agent`、`object_type`/`object_id`（UUID）、`action`、`diff`（jsonb，敏感欄位 redact）、`request_id`。`prev_hash` + `this_hash` 構成可驗竄改的鏈；寫入用 advisory lock 序列化。`object_id` 必須是真正的 UUID（別塞非 UUID）。

### 8.4 `encrypted_secrets`（A02 / A04）
任意敏感欄位的 AES-256-GCM 保險庫。`(object_type, object_id, field, key_id)` 唯一；`ciphertext` + `nonce`。承載 DNS/Proxmox 帳密、SNMP community、TOTP 等。

### 8.5 `api_tokens`
`token_hash`（sha256，明文不存）+ `token_prefix` 供識別、`scopes`（`text[]`）、`expires_at`（必填）、使用 / 撤銷時間。從來沒有作用的 `object_filters` 欄位已在 migration 0199 移除。

### 8.5b `user_sessions` / `user_recovery_codes`
`user_sessions`：每次登入一列（migration 0200）。`refresh_hash`（HttpOnly Cookie 裡更新權杖的 sha256）與 `prev_refresh_hash` + `rotated_at`（上一把 60 秒內還能用，給多個分頁同時換發；之後再用就撤銷整個工作階段）、`expires_at`（閒置到期，每次換發往後延）、`revoked_at`/`revoked_reason`、`method`（local/ldap/radius/oidc/saml）、`mfa`、`ip`、`user_agent`。存取權杖以 `sid` 帶這一列的 id。`user_recovery_codes`：10 組 TOTP 復原碼的 argon2id 雜湊，用過填 `used_at`。

### 8.6 `custom_field_definitions`
admin 為 `object_type` ∈ `subnet / ip / device` 定義欄位。`field_type` ∈ text/int/float/bool/date/select/multi_select/regex，含 `options`/`validation_regex`/`required`/`display_order`。值經驗證後存進各實體的 `custom_fields` jsonb。`(object_type, name)` 唯一。

### 8.7 `user_preferences`
每使用者（PK = user_id）：`locale`（zh-TW/en-US/ja-JP；加語言時 CHECK 約束要靠 migration 一起放寬，否則選了新語言會存檔失敗，畫面上只寫「儲存失敗」）、`theme`、`timezone`、`calendar`（gregorian/minguo）、`page_size`、`table_columns`（jsonb，各表顯示欄位）、`pinned_subnet_ids`（jsonb，儀表板「常用子網路」）、`pinned`（jsonb `{namespace: [id…]}`，機房/地點/機櫃等通用釘選，存後端而非 localStorage）。註：上線判定閾值已改為全域設定（`system_settings.online_grace_minutes`），不再是個人偏好。

### 8.8 `system_settings`
admin key/value 設定（`key` PK、`value` jsonb、`updated_by`），覆寫 env。內含 hostname / ARP-MAC / 裝置名稱 / 裝置型號 / OS 解析的**來源優先序**、`online_grace_minutes`、LLM 設定、AI chat 保留天數等。

### 8.9 `notifications` / `webhook_subscriptions`
- **Notification**：站內、每使用者（`severity`、`title`、`body`、`link`、選填 `object_type`/`object_id`、`read_at`）。
- **WebhookSubscription**：出站（`target_url`、`events` `text[]`、加密 HMAC `secret`、`headers`、失敗追蹤）。發送前過 `safe_http` SSRF 檢查。

### 8.10 `background_tasks`
長時間作業的統一記錄（`librenms.sync` / `opnsense.sync` / `dns.sync` / `phpipam.migration` / `scanner.run` …）：`kind`、`status`（pending/running/succeeded/failed/cancelled）、`target_*`、`progress`（0–100）、`summary`（jsonb）、時間戳。於 `/api/v1/tasks` 呈現。

### 8.11 憑證集中保管與派送：`certificate.py`
- **Certificate**：受管理的憑證（`name`、`domains`/SAN、`source_type`（`none`/`url`/`sftp`）+ `source_config` jsonb 供定期自動抓取、`fetch_interval_seconds`、`last_fetch_at`/`last_fetch_error`）。
- **CertVersion**：每個上傳 / 抓取的版本，含 `fingerprint_sha256`、`subject`/`issuer`/`serial`、`not_before`/`not_after`、`cert_pem`/`chain_pem`、AES-GCM 加密的私鑰（`key_enc`/`key_nonce`）、`is_current`。缺中繼 / 根憑證時可用系統信任庫補齊。
- **CertAgent**：每台主機的派送代理，含 `enroll_key_hash`、`scope_cert_ids`（jsonb，預設關閉）、`device_id`（連到某 jt-ipam 裝置；名稱＋來源 IP 在 UI 變可點）、`last_source_ip` / `recent_sources`（同把 Key 多主機偵測）、`agent_version`、`reported`（jsonb 部署狀態）。純 bash 代理以 `X-Agent-Key` 拉憑證，派送到 nginx / apache / haproxy / Proxmox VE·PMG·PBS / Zimbra / … 並做 設定測試 → 失敗還原 → reload。私鑰僅在 scope 內經 TLS 釋出給代理，且逐次稽核；到期 / 飄移會發出告警。

---

## 九、命名與索引慣例

- 主鍵：實體用 UUID（時間排序）；`audit_logs` / `phpipam_migration_mapping` 用 `bigint`。
- 列舉：`text` + CHECK constraint（避免 PG enum 改值困難）。
- 時間欄位：一律 `timestamptz`（UTC 儲存）。
- 網路型別：原生 `inet` / `cidr` / `macaddr`，並在 `subnets.cidr` 與 `ip_addresses.ip` 建 GiST 索引供包含 / 重疊查詢。
- 多型連結用 `(object_type, object_id)`（cable termination、contact assignment、encrypted secret、notification）。
- 避免軟刪除；歸檔用 `archived_at`（subnet）、撤銷時間（token）視需要處理。

---

## 十、Migration 策略

- Alembic auto-generate 一律人工 review，不直接套用。
- Migration 實質 forward-only；保留 `downgrade()` 給開發環境。
- prod 前先在 staging / 乾淨容器跑過。目前 head 約在 `0080`。
