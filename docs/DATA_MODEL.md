# jt-ipam Core Data Model

> 繁體中文版：[DATA_MODEL_zh-TW.md](DATA_MODEL_zh-TW.md) · 日本語：[DATA_MODEL_ja.md](DATA_MODEL_ja.md)

> Backend: SQLAlchemy 2.0 (async) + PostgreSQL 16 + Alembic, using native `inet` / `cidr` / `macaddr` / `citext` / `jsonb` types. UUID primary keys throughout (except a few high-volume / chained log tables that use `bigint`).
>
> This document tracks the **current** model. It is generated from the ORM under `backend/app/models/`. Migrations live in `backend/alembic/versions/` (latest ~0080). The model is described entity-by-entity with the relationships/foreign keys that matter; not every column is listed.

---

## 1. ER diagram (core)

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

## 2. IPAM core

### 2.1 `customers`: management unit / tenant
The customer (management unit) is jt-ipam's ownership anchor. Unlike phpIPAM (section/subnet only), a `customer_id` FK hangs off **sections, subnets, IP addresses, devices, locations, virt clusters, VLANs**. Customer scoping also drives the IP relationship chain (e.g. linking an IP only to VMs of the same customer).

- `name` (unique slug), `title` (display name), `description`, `contact`, `email`, `phone`, `address`.

### 2.2 `sections`
Top-level grouping. Self-referential `parent_id` (SET NULL) for nesting; `strict_mode`, `display_order`, optional `customer_id`.

### 2.3 `subnets`
- `section_id` (CASCADE, required), `master_subnet_id` (self-ref nesting), `cidr` (native `cidr`).
- `vlan_id`, `vrf_id`, `location_id`, `customer_id`, `gateway` (`inet`), `dns_servers` (comma-separated).
- `is_pool`, `is_full`, `threshold_pct` (utilization alert), `auto_dns` (reserved, currently unused: jt-ipam does not write to DNS servers).
- `archived_at`: non-NULL means archived; data is kept but hidden, not scanned, and ignored by overlap checks (archived child IPs are hidden too).
- **Scanning**: `scan_enabled`, `scan_method` (`text[]`, default `{icmp}`), `scan_agent_id` (FK → scan_agents; if set, the subnet is scanned via that agent rather than the local host), `scan_scope` (`auto` / `all` / `known` / `ranges`, default `auto`; CHECK constraint `ck_subnets_scan_scope`). With `auto`, subnets larger than 4,096 addresses get a scan plan: known addresses every cycle, the rest explored in the background (see `services/scan_plan.py`).
- `custom_fields` (jsonb). GiST index on `cidr`.

### 2.4 `ip_addresses`
- `subnet_id` (CASCADE), `ip` (`inet`), unique on `(subnet_id, ip)`, GiST index on `ip`.
- `hostname` (resolved effective value), `description`, `owner`, `note`, `state` (`active`/`reserved`/`offline`/`dhcp`/`used`), `customer_id`, `device_id`.
- **MAC / switch location**: `mac` (`macaddr`), `mac_source` (which feed it came from, for ARP precedence), `switch_port`, `switch_port_confident` (FDB-derived; false on uplink/trunk ports carrying multiple MACs).
- **Probe / scan**: `exclude_from_ping`; `excluded_probes` (`text[]`), the per-IP set of probes to skip (icmp stays in sync with `exclude_from_ping`); `probe_last_run` (jsonb, `{probe: timestamp}` for "next due" display).
- **OS fingerprint**: `os_guess` (raw string), `os_family` (normalized key for icon mapping; see `core/os_fingerprint.py`).
- **Hostname precedence**: `hostname_source_pin` pins the effective hostname to one source (NULL = follow the global precedence order). The per-source raw hostnames live in `ip_hostname_observations`.
- **Multi-source liveness**: `discovery_source` (`manual`/`scanner`/`librenms`/`dns`/`proxmox`/`opnsense`/`phpipam`), `last_seen_scanner`, `last_seen_librenms`, `last_seen_dns`, `effective_status` (lowercase, e.g. `online`/`online (scanner)`/`online (librenms)`/`offline`).
- `in_dhcp_lease` (auto-flagged from the firewall's DHCP leases), `ptr_ignore`, `custom_fields` (jsonb).

### 2.5 `ip_hostname_observations`
One row per `(ip, source)` storing the hostname that source reported. `IPAddress.hostname` is the value resolved from these by the global precedence order plus the per-IP pin (resolution in `services/hostname.py`). Sources: manual / scanner / librenms / dns / proxmox / opnsense / wazuh / adguard.

### 2.6 `ip_change_log`
High-frequency history of every IP change (created/deleted/hostname_changed/mac_changed/state_changed/online/offline/arp_changed/edited). Deliberately **not** part of the audit SHA-256 chain (sync-driven online/offline/ARP events are too frequent to serialize through the chain). Keeps `ip_text` / `subnet_id` snapshots so history survives IP deletion (FKs SET NULL). Indexed by `(ip_id, created_at)`.

### 2.7 `nat_translations`
phpIPAM's signature NAT, extended to mirror OPNsense port-forward rules.
- `type` (`one_to_one`/`many_to_one`/`port_forward`), `src_ip_id`/`dst_ip_id` (FK ip_addresses), `src_port`/`dst_port` (+ `_to` for ranges), `protocol`, `src_interface`, `device_id`.
- OPNsense parity: `disabled`, `no_rdr`, `ip_version`, `src_not`/`dst_not`, `log`, `category`, `nat_reflection`, `pool_options`, `filter_rule`, and alias references (`src_alias`/`dst_alias`/`src_port_alias`/`dst_port_alias`/`redirect_alias`).
- `disabled` follows the rule on the firewall for every firewall integration (OPNsense `disabled` or `enabled`, pfSense, FortiGate VIP `status`, Palo Alto `disabled: yes`, Check Point, MikroTik); disabled rules stay listed but do not count as exposure.
- Sync provenance: `source_origin` (`manual` / `phpipam` / `opnsense:<fw_uuid>` / `pfsense:<fw_uuid>` / `fortigate:<uuid>` / `paloalto:<uuid>` / `sophos:<uuid>` / `vyos:<uuid>` / `openwrt:<uuid>` / `checkpoint:<uuid>` / `mikrotik:<uuid>`) + `external_id` (unique together = upsert key).

### 2.8 `ip_requests` / `ip_request_events`
IP request workflow with a clear state machine (`pending → approved → fulfilled` / `rejected` / `cancelled`). `ip_request_events` is the timeline (one row per state change). Approval allocates an IP atomically (`allocated_ip_id`).

---

## 3. Scan agents & the probe model

### 3.1 `scan_agents`
Multi-point scanning. Agents are deployed inside target segments (cross-segment scanning from the central host is blocked by firewalls). The current model is **push**: the agent connects out to the server.
- `name`, `description`, `enabled`, `agent_url` (legacy pull model, optional).
- Auth: `enroll_key_hash` (sha256 of an enrollment key shown once at creation) for push; `api_token_enc`/`api_token_nonce` (AES-GCM) for legacy pull.
- Telemetry: `last_seen_at`, `last_error`, `agent_version`, `last_source_ip`.
- **Probe config**: `enabled_probes` (`text[]`, capability ceiling, default `{icmp}`), `probe_intervals` (jsonb `{probe: seconds}` overrides), `available_probes` (`text[]`, what the agent actually reports it can run, used to grey out the UI), `force_scan_at` (admin "run now"; the agent picks it up on next poll, then it is cleared, forcing all probes due this cycle).

### 3.2 Three-layer probe resolution
The set of probes actually run on an IP is:

```
agent.enabled_probes  ∩  subnet.scan_method  −  ip.excluded_probes
```

i.e. the agent's capability ceiling, intersected with the subnet's chosen methods, minus the per-IP exclusions. Probe catalog and defaults live in `app/core/scan_probes.py`.

---

## 4. Devices & physical layer

### 4.1 `devices`
- `name`, `fqdn`, `primary_ip_id` (FK ip_addresses, use_alter), `type` (`server`/`switch`/`router`/`firewall`/`ap`/`storage`/`ipmi`/`other`), `vendor`, `model`, `serial`, `customer_id`, `custom_fields`.
- Asset lifecycle (migration 0273): `lifecycle` (`planned`/`active`/`stock`/`retired`, default `active`, maintained by people), `asset_tag`, `purchased_on`, `warranty_until`, `support_until`. Administrators are notified before the last two; retired devices are left out. `expires_on` and `replace_months` (migration 0284) are for things that are replaced regularly, such as UPS batteries: notified 30 and 7 days before and on the day.
- Rack ears (migration 0274): `rack_ears` (default `true`) records whether the device has its mounting ears; it only affects how the rack diagram is drawn.
- Upright mounting (migration 0282): `side_mount` (nullable, `left`/`right`, seen from `rack_face`) puts a long PDU in the side channel of a rack, without taking rack units. `side_col` (0 to 2) is the column, 0 next to the post; `side_u` is the lowest unit, `side_len` the length in units, and `side_flip` says the cord end points down. A device has either `side_mount` or `u_position`: setting one clears the other. `top` (migration 0283) puts the device on top of the rack; its horizontal place and width are `rack_slot` and `rack_slot_span`.
- Standing on its side (migration 0282): `on_edge` (default `false`) records a desktop device that stands upright, for example a Mac mini on a shelf. It only affects how the rack diagram is drawn.
- Front bezel (migration 0275): `front_bezel` (nullable) records whether the removable front bezel is fitted. Empty means the model default (fitted when the bezel ships with the model, not fitted when it is optional). It only affects how the rack diagram is drawn.
- Drive bay layout (migration 0278): `front_layout` and `rear_layout` (nullable, for example `12x3.5`) record which chassis a device has when its model is sold with several. Empty means the model default. They only affect the drawings.
- Remote management address (migration 0279): `mgmt_address` (nullable, up to 255 characters) holds the IP address, host name or http / https URL of an iDRAC, iLO, IPMI, Intel vPro or similar interface, entered by people; it needs no IP record. Interfaces matched from IP records are worked out when reading and not stored.
- Rack placement: `location_id`, `rack_id`, `u_position`, `u_size`, `rack_face` (`front`/`rear`), `rack_side` (`full`/`left`/`right`; half-U devices share one U).

### 4.2 `locations` (= data centre / room) and `racks`
- **Location**: `name` (unique), `address`, `latitude`/`longitude`, `customer_id`, `floor_plan_path` (uploaded floor-plan background; a location doubles as a "room"). Floor-plan fields (migration 0280): `room_width_mm`/`room_depth_mm` (room size; the plan is drawn to scale when both are set), `floor_objects` (JSON list of up to 200 room objects: `id`, `type` = `door`/`wall`/`column`/`cooling`/`panel`/`ups`/`cold_aisle`/`hot_aisle`/`text`, centre `x`/`y` and size `w`/`h` as 0..1 ratios, `rot`, `label`) and `floor_plan_opacity` (0..100, null = 100).
- **Rack**: `location_id`, `name`, `u_height` (default 42), physical `width_mm`/`depth_mm` (for to-scale floor-plan footprints), `seq` (left-to-right ordering), `numbering` (`top-down`/`bottom-up`), `face` (`front`/`rear`), floor-plan placement `pos_x`/`pos_y` (0..1 ratio), `pos_rot` (clockwise degrees; 0 = front facing down the plan), `pos_w`/`pos_h` (drawn size, only used while the room has no size).
- **RackReservation** (`rack_reservations`, migration 0269): `rack_id`, `u_position`, `u_size`, `rack_face` (null means both faces), `name`, `device_model_id`, `customer_id`, `planning_w` (expected load, subtracted when looking for space), `expires_at` (after which it no longer holds the space), `description`, `created_by`. No other device can be placed on reserved units.

### 4.2b `device_library` and `device_models` (device models, migration 0269)
- **device_library**: the full content of the model library, keyed by `slug`. `path` and `blob_sha` (the upstream file's git hash, so the weekly update downloads only what differs), `manufacturer`, `model`, `part_number`, `u_height`, `data` (ports, power supplies, outlets, depth, weight, shape for the drawings, slots in `bays`), `front_image` / `rear_image` (no longer used) and `search`. Rows whose `path` starts with `jt-ipam/` are models added by jt-ipam. It can be downloaded again at any time, so it is not part of a system export.
- **Slots, `bays`** (in `device_library.data` and `device_models.components`): one entry per slot with `key` (unique within the model, for example `pcie3` or `psu1`), `name` and `kind` (`pcie`, `ocp`, `boss`, `uplink`, `psu`, `other`), plus `position`, `side` (`front` or `rear`) and `height` (`fh` full height, `lp` low profile) when the specification states them. When a specification lists no power supplies, applying the model creates the power ports from the `psu` slots.
- **module_library** (migration 0276): the expansion cards and power modules of the same library, keyed by `slug`. `path`, `blob_sha`, `manufacturer`, `model`, `part_number`, `kind` (which kind of slot it fits), `data` (ports, whose names keep the `{module}` template, power, description, weight) and `search`. It is updated the same way as `device_library` and is not part of the core data of a system export either.
- **card_models** (migration 0277): the kinds of expansion cards used at this site. `library_key` (unique: `library:`, `builtin:` or `custom:`, so one kind of card has one row), `manufacturer`, `model`, `part_number`, `kind`, `height` (`fh`, `lp` or null), `ports`, `customized`, `description`. The specification is copied when a card is installed, so later library updates do not change installed cards.
- **device_cards** (migration 0277): the cards installed in devices. `device_id` (deleted with the device), `bay_key` (the key in the `bays` of the model; `(device_id, bay_key)` is unique), `card_model_id` (a kind in use cannot be deleted), `serial`, `notes`.
- **device_models**: the models a site chose or defined. `library_slug` (where it came from; null for a custom model), `customized` (an edited specification no longer follows updates), `device_type`, `u_height`, `full_depth`, `airflow`, `weight_kg`, `planning_w`, `components`, `front_image` / `rear_image` (files in the upload directory) and `notes`. `devices.device_model_id` points here and is cleared when the model is deleted; the device is not affected.

### 4.2c `relay_nodes`, `relay_node_scopes`, `relay_sessions` (relay nodes, migration 0271)

- **RelayNode** (`relay_nodes`): `name` (unique), `public_url` (`https://host[:port]` for browsers), `enabled` (only when every check passes), `kinds` (`rdp`, `vnc`, `sunshine`), `max_sessions`, `priority` (lower first), `all_subnets`, `tls_source` (`managed` uses the certificate in `certificate_id`, `file` uses files on the node, `self_signed`), `key_hash` and `enroll_hash` (SHA-256 of the node key and the one-time registration code; the originals are not stored), `version`, `protocol`, `tls_mode`, `last_seen_at`, `status` (components, certificate and host load reported by the node), `verified_at`/`verified_url` (when the test from an admin's browser passed, and for which address; a new address needs a new test).
- **RelayNodeScope** (`relay_node_scopes`): what the node handles when `all_subnets` is off: `object_type` (`section`, including the ones below, or `subnet`) and `object_id`.
- **RelaySession** (`relay_sessions`): one connection through a node: node, user, IP, `kind`, `status` (`connecting`, `active`, `closed`, `failed`), `last_beat_at`, `stop_reason` (why the node has to end it), `reason`, `detail` (port, user name, traffic; never passwords). Sunshine rows also have `sunshine_session_id`; the reservation of the PC and the clean-up stay in `sunshine_sessions`. Ended rows are kept for 90 days.

### 4.3 Cabling: `device_ports`, `cables`, `cable_terminations`
NetBox-style but condensed (one polymorphic termination table instead of per-type tables).
- **DevicePort**: a port/interface on a device; `type` (`network`/`front`/`rear`/`console`/`power`), `peer_port_id` (front↔rear pass-through for patch-panel traversal), `position`, `mac_address` (the port's own physical MAC, e.g. LibreNMS `ifPhysAddress`, not a learned peer MAC). Unique `(device_id, name)`.
  - Ports of an expansion card (migration 0277): `card_id` and `card_port` (the socket number, unique within a card). Ports created with a card have `source_origin` `card`; integrations never delete a port that has a `card_id`. `type` can also be `sas` (the sockets of a SAS card, not network ports).
  - Port VLAN settings (migration 0256, read only, not editable by hand): `vlan_mode` (`access` / `trunk`; null when only a PVID is known), `pvid`, `untagged_vlans` and `tagged_vlans` (integer arrays with GIN indexes), `vlan_source` (`snmp:<target>`, `mikrotik:<router>` or `librenms:<instance>`) and `vlan_seen_at`. SNMP collection (Q-BRIDGE-MIB, or classic Cisco IOS VLAN-membership / VTP trunk tables) and MikroTik (bridge port PVID and bridge VLAN table) report full membership; LibreNMS reports only the PVID (`ifVlan`) and never overrides full membership. Mode is `trunk` when any VLAN is tagged, otherwise `access`. A failed or unrecognised read clears nothing; a complete read clears the ports that no longer report a VLAN.
- **Cable**: `label`, `type` (`cat6`/`fiber-mm`/`fiber-sm`/`power`), `color`, `length_m`, `status` (`planned`/`connected`/`decommissioned`).
- **CableTermination**: the two ends of a cable; `side` (`A`/`B`), polymorphic `(object_type, object_id)` (device / patch-panel port / outlet …), `port_label`. Cable Trace walks these plus port `peer_port_id` links for multi-hop pass-through.

### 4.4 Power: NetBox-style
- **PowerPanel** → **PowerFeed** (`voltage_v`, `amperage_a`, `phase` single/three, `supply_type` ac/dc, optional `rack_id`) → **PowerOutlet** (`feed_id`, `rack_id`, `label`).
- **DevicePowerPort**: a device-side PSU/power input (e.g. PSU1/PSU2), `outlet_id` (FK power_outlets; NULL = unconnected), `max_watts`. A device can have several so dual-PSU redundancy across A/B circuits is modelled.

---

## 5. Global infrastructure (advanced resources)

These are global infra (no per-object authorization); UI exposure is gated by `require_global_read`. All support CRUD/PATCH.

- **`vlan_domains` / `vlans`**: VLAN `number` (1–4094, unique within domain), `name`, optional `customer_id` / `section_id`. **`device_vlans`** links `librenms_devices ↔ vlans` (pull-only, written by LibreNMS sync; deliberately keyed off the LibreNMS device, not a jt-ipam Device).
- **`vrfs`**: `name` (unique), `rd` (Route Distinguisher), `allow_overlap`.
- **`asns`**: `asn` (bigint, unique), `rir`, optional `tenant_id`.
- **Tenancy**: `tenant_groups` (self-ref) → `tenants` (`slug`, `group_id`).
- **Circuits**: `providers` → `circuits` (`cid` unique per provider, `type_id` → `circuit_types`, `status`, dates, `monthly_fee_cents`, `commit_rate_kbps`, asymmetric `up_kbps`/`down_kbps`, optional fixed-IP fields `ip_address`/`gateway`/`netmask`/`dns_servers`, `device_id` for the WAN-facing device, `tenant_id`).
- **Contacts**: `contact_groups` (self-ref), `contact_roles`, `contacts`, and `contact_assignments` (assign a contact+role to any object via polymorphic `(object_type, object_id)`).
- **Wireless**: `wireless_ssids` (`ssid`, `auth_type`, `vlan_id`, `tenant_id`), `wireless_links` (point-to-point A/B devices).
- **VPN**: `vpn_tunnels`, with `type` (ipsec_ikev1/ikev2/wireguard/openvpn/l2tp/vxlan/vpls/evpn/other), A/B device + endpoint, WireGuard `local_public_key`/`peer_public_key` for reliable pairing, `pairing_method` (`wireguard_pubkey` reliable / `ipsec_endpoint` best-effort) for UI confidence.

---

## 6. Integrations

Each integration has an **instance** table (connection metadata; API keys/passwords are AES-GCM encrypted, generally in dual `*_enc` / `*_nonce` columns or via `encrypted_secrets`) plus **synced** tables (pull-only caches).

### 6.1 LibreNMS: `librenms.py`
- **LibreNMSInstance**: `api_url`, encrypted token, per-feature toggles (`sync_devices`/`sync_arp`/`sync_fdb`/`sync_vlans`/`use_for_status`/`auto_add_devices`/`auto_create_ips`), `scope_subnet_ids` (jsonb; restrict IP resolution to specific subnets, to disambiguate overlapping segments), interval + last_sync/error. `auto_create_ips` (default on) creates an `ip_addresses` row for a monitored device's primary IP when it falls inside an existing, in-scope subnet.
- **LibreNMSDevice**: pulled device (`legacy_device_id` = LibreNMS id), `hostname`/`sysname`/`primary_ip`/`hardware`/`os`/`status`, `jt_ipam_device_id` link.
- **ARPEntry**: IP↔MAC from `/resources/ip/arp/`, with `interface`/`vrf`, used to backfill IP MACs.
- **FDBEntry**: MAC location from `/devices/{id}/fdb` (`port_name`, `vlan_id_num`), used to derive switch port.

### 6.2 Wazuh: `wazuh.py`
- **WazuhInstance**: `api_url`, `api_user` + encrypted password, `verify_tls`.
- **WazuhAgent**: per-sync agent (`agent_id`, `ip`, `status`, OS/version, `group`, keep-alive), linked to an IP via `jt_ipam_address_id`. `cve_summary_at` remains; the two CVE count columns were dropped in `0138` because nothing ever wrote them: since Wazuh 4.8 the manager API has no vulnerability endpoint, so a column that is always null reads as "checked, nothing found" rather than "never checked".

### 6.3 OPNsense firewall: `firewall.py`, `firewall_rule.py`, `nat.py`, `dhcp.py`
- **OPNsenseFirewall**: encrypted `api_key` + `api_secret`, `verify_tls`, sync toggles (`sync_dhcp`/`sync_arp`/`sync_openvpn`/`sync_rules`/`sync_nat`/`sync_aliases`), and `expose_dsv` (opt-in: expose this firewall's rule-label→alias and alias→members lookups as Graylog DSV).
- **OPNsenseAliasMapping**: jt-ipam scope → OPNsense alias push rule; `selector` (jsonb: section/subnet/tag/custom_field), `direction` (push/pull/both), last sync state.
- **OPNsenseSyncedAlias**: aliases pulled back from OPNsense for read-only viewing (`content`, `member_count`); also the source for the alias→members Graylog DSV.
- **OPNsenseRuleLabel**: parsed from `pf_statistics`, it maps a filterlog `rid` (pf rule label) to the alias(es) the rule references (`label`, `action`, `interface`, `alias_names` jsonb). Feeds the rule→alias Graylog DSV so log events can be enriched by `rid`.
- **OPNsenseRule**: firewall rules pulled as a read-only cache (`legacy_uuid`, action/interface/direction/protocol, src/dst net & port, `raw` jsonb).
- **DHCPPoolRange**: DHCP pool ranges synced from the firewall (Kea/ISC): `subnet_cidr`, `start_ip`/`end_ip`; IPs falling in a range are flagged DHCP. Exclusions are already taken out (a range with holes is stored as several rows).
- **DHCPExclusion**: exclusions configured on the DHCP server (`dhcp_exclusions`: Windows DHCP, FortiGate exclude-range, Technitium, Check Point exclude pools), per source like the pool ranges; only used to flag an address "DHCP excluded".
- **TechnitiumDhcpServer** / **TechnitiumDhcpScope**: the Technitium DHCP integration (`technitium_dhcp_servers`, token encrypted in `token_enc`/`token_nonce`) and a mirror of its scopes (`technitium_dhcp_scopes`: range, exclusions, `server_address`, and the `router` / `dns_servers` / `ntp_servers` / `wins_servers` handed to clients, read by IP change assessment). Pools, reservations and leases go to the shared DHCP tables with `source_type = technitium`; Technitium DNS is a `dns_servers.type`.

> **Graylog DSV** (token-protected lookup endpoints under `/api/v1/lookup/...`): a global IP→hostname/FQDN table, per-firewall `rid → alias` and `alias → members` tables (gated by `expose_dsv`), and per-cluster Proxmox `vmid → VM name`. Consumed by Graylog's "DSV File from HTTP" data adapter (key column 0, value column 1).

### 6.3b pfSense firewall: `pfsense.py` (its own settings page, not shared with OPNsense)

Talks to pfSense via the third-party **pfSense-pkg-RESTAPI** (pfrest.org; base `/api/v2`, `X-API-Key`).

- **PfSenseFirewall**: encrypted `api_key`, `verify_tls`, sync toggles (`sync_dhcp`/`sync_arp`/`sync_aliases`/`sync_rules`), `expose_dsv`, and the compact `rules` (jsonb) cache. Scoped by `scope_subnet_ids`.
- **PfSenseSyncedAlias**: aliases pulled back for read-only viewing (`members`, `alias_type`); also feeds the alias→members Graylog DSV.
- pfSense NAT port-forwards are synced into the same `nat_translations` table with `source_origin = pfsense:<fw_uuid>`, so they list alongside OPNsense NAT (filterable by source).

### 6.3c Check Point: `checkpoint.py` (Beta, migration 0194)

Talks to the **management server** (Security Management Server / Multi-Domain, R81.20) through the Management API (`POST <url>/web_api/<command>`, `X-chkp-sid`), read-only: the login asks for a read-only session and always logs out. One management server manages many gateways and policy packages, so the integration unit is the management server, not a gateway.

- **CheckPointServer** (`checkpoint_servers`): `api_url`, `verify_tls`, `auth_mode` (`api_key` / `password`, with `username`), the API key or password encrypted in `secret_enc`/`secret_nonce` (AAD `checkpoint_server:{id}:secret`), `domains` (empty = single management server; Multi-Domain logs in once per domain), `packages` (empty = all), sync toggles (`sync_objects`/`sync_policies`/`sync_nat`), `scope_subnet_ids`, and the last run (`api_version`, `last_summary`, `last_error`).
- **CheckPointGateway** (`checkpoint_gateways`): gateways and servers registered on the management server (`domain`, `uid`, `name`, `gw_type`, `ipv4_address`, `version`); their addresses join the rogue-DHCP allowlist and IP change assessment.
- **CheckPointObject** (`checkpoint_objects`): network objects (host, network, address-range, group, group-with-exclusion) with a display `value` and group `members`; the IP detail firewall lookup matches against them.
- **CheckPointRule** (`checkpoint_rules`): access rules per `domain` / `package` / `layer` (inline layers as "parent › inline layer") with `section`, `rule_number`, `action`, `enabled`, source/destination/service names, `source_negate`/`destination_negate`, `install_on`, `hits` and `last_hit_at`.
- Destination NAT translations go to the shared `nat_translations` table as `port_forward` with `source_origin = checkpoint:<server_uuid>`.
- Phase 2 (`checkpoint_gaia.py`, migration 0195): **CheckPointGaiaTarget** (`checkpoint_gaia_targets`) is one gateway's Gaia API connection under a management server (`server_id`, optional `gateway_uid`/`domain` matching a mirrored gateway, `gaia_url`, `username`, the password in `secret_enc`/`secret_nonce` (AAD `checkpoint_gateway:<id>:gaia_secret`), `verify_tls`, `sync_dhcp` (read only, on by default), `allow_scripts` (on by default since migration 0196; runs fixed read commands through `run-script`, needs an account that may run commands; without permission the sync records them under `last_summary.skipped` instead of failing), `sync_arp`, `sync_leases`, optional `scope_subnet_ids` (empty = the management server's scope), `sync_interval_seconds`, `api_version`, last sync status). **CheckPointDhcpSubnet** (`checkpoint_dhcp_subnets`) mirrors the gateway's DHCP server subnets (`subnet_cidr`, `enabled`, `default_gateway`, `dns_servers`, `domain_name`, lease times, raw `pools`) for IP change assessment. Pools, lease flags and host names go to the shared tables with `source_type`/`source = checkpoint` and `source_id` = the Gaia target; ARP and leases are stamped as `arp:checkpoint` (aging, from the neighbour's confirmation age) and `lease:checkpoint` (not aging) in `ip_addresses.arp_seen`. VPN status is not synced.

### 6.3d Sophos Firewall: `sophos.py` (Beta, migration 0252)

- **SophosFirewall** (`sophos_firewalls`, migration 0252, Beta): `api_url` (WebAdmin with its port, the XML API path is added), `username`, the password encrypted in `password_enc`/`password_nonce` (AAD `sophos_firewall:{id}:password`; the XML API has no keys, so the credentials go with every request), `verify_tls`, `api_version` (from the response, display only), `sync_arp` / `sync_rules` / `sync_hosts` / `sync_nat` / `sync_vpn`, `scope_subnet_ids`.
- **SophosRule** (`sophos_rules`): firewall rules keyed by `name` with `position` (match order), `policy_type`, `action`, `disabled`, source/destination zones, networks and services, `raw`.
- **SophosHostObject** (`sophos_host_objects`): IP Host (`kind=address`, `obj_type` IP / Network / IPRange / IPList), IP Host Group (`group`, `members`) and FQDN Host (`fqdn`); NAT rules name these objects, so a sync resolves them to addresses before linking IP records.

### 6.3e VyOS and OpenWrt: `vyos.py`, `openwrt.py` (Beta, migration 0253)

- **VyOSRouter** (`vyos_routers`): `api_url`, the API key in `api_key_enc`/`api_key_nonce` (AAD `vyos_router:{id}:api_key`), `verify_tls` (default false: self-signed out of the box), `version` (from `/info`), `sync_arp` / `sync_dhcp` / `sync_rules` / `sync_nat` / `sync_vpn`, `scope_subnet_ids`. Only `/retrieve`, `/show` and `/info` are called.
- **VyOSRule** (`vyos_rules`): firewall rules keyed by `ruleset` (`ipv4 forward filter`, `ipv4 name LAN-IN`; 1.3 `name LAN-IN`) and `number`, with `action`, `disabled`, `source`/`destination` (addresses or `group:<name>`), `protocol`, `dst_port`, `raw`. **VyOSGroup** (`vyos_groups`): address / network / port / domain groups with `members`.
- **OpenWrtRouter** (`openwrt_routers`): `api_url` (LuCI; `/ubus` is added), `username`, the password in `password_enc`/`password_nonce` (AAD `openwrt_router:{id}:password`), `verify_tls` (default false), `version` (from `system board`), `sync_arp` / `sync_dhcp` / `sync_rules` / `sync_nat`.
- **OpenWrtRule** (`openwrt_rules`): fw4 `rule` sections keyed by the uci `section` with `position`, `name`, `target`, zones, `source`/`destination` (addresses or `ipset:<name>`), `proto`, `dest_port`. **OpenWrtIPSet** (`openwrt_ipsets`): ipsets with `match` and `members`.
- Both write destination NAT / port forwards to `nat_translations` (`vyos:<id>` / `openwrt:<id>`) and DHCP ranges, static leases and leases to the shared DHCP tables (`source_type` `vyos` / `openwrt`).

### 6.3f DrayTek Vigor and VigorACS: `draytek.py` (Beta, migration 0254; built from vendor documentation, not yet verified on real hardware)

- **DrayTekRouter** (`draytek_routers`): `host` / `port` (SSH on the LAN side), `username`, the password in `password_enc`/`password_nonce` (AAD `draytek_router:{id}:password`), the pinned `host_key` and `host_key_fingerprint` (empty = not verified, no collection), the SSH notice acknowledgement `ssh_ack_by` / `ssh_ack_at` / `ssh_ack_version` (a newer notice version voids older acknowledgements), `model` / `firmware` / `serial` from `sys version`, `dataset_status` (per dataset: ok / partial / not_provided / denied / format_unknown / incomplete / error, with count, time and error; the `login` entry records a wrong password or a changed host key, which stops scheduled retries), `wan_status`, `sync_ports` / `sync_vlans` / `sync_nat` / `sync_arp` / `sync_dhcp` / `sync_vpn`, `scope_subnet_ids`. Only a constant list of query commands is sent.
- **DrayTekPort** (`draytek_ports`): `port status` rows (`port`, `link`, `speed`, `duplex`, `raw`), filled only when the header is recognised. **DrayTekVLAN** (`draytek_vlans`): `vlan_index`, `vid`, `enabled`, `global_enabled`, `priority`, `members` (membership only, no tagged / untagged or PVID), `subnet` (LAN1…).
- **DrayTekACS** (`draytek_acs_servers`): `base_url`, `username`, the password (AAD `draytek_acs:{id}:password`), `verify_tls` (default true), `group_name`, `tree_type` (1 all, 2 enabled only), `read_parameters` (default false), `dataset_status`. **DrayTekACSDevice** (`draytek_acs_devices`): `acs_device_id`, `device_name`, `serial`, `connection_request_url` / `reported_ip`, `acs_state` (offline / not_listed_offline / unknown / not_in_inventory), optional `model` / `firmware` / `wan_ip` / `uptime_seconds`, `device_id` (linked by serial, then by a unique name).
- NAT (Port Redirection / Open Ports / DMZ) goes to `nat_translations` (`draytek:<id>`, external id from the native index), LAN DHCP pools and leases to the shared DHCP tables (`source_type` `draytek`), ARP and leases to IP evidence (`arp:draytek`, `lease:draytek`), and LAN-to-LAN profiles to `vpn_tunnels` (`draytek:<id>`; status means the profile is enabled). Passwords and pre-shared keys from `vpn list <n> out` are dropped before anything is stored.

### 6.3g FortiGate SD-WAN: `fortigate.py` (Beta, migration 0255; built from Fortinet documentation, not yet verified on real hardware)

- **FortiGateFirewall** gains `sync_sdwan` (on by default, `server_default true`, so existing FortiGates start reading SD-WAN after the upgrade; a device without SD-WAN simply has no rows).
- **FortiGateSdwanMember** (`fortigate_sdwan_members`): per VDOM, `seq_num`, `interface`, `zone`, `gateway` / `source` (0.0.0.0 means dynamic and is stored as null), `priority`, `cost`, `weight`, `enabled`, `comment`. Read from `cmdb/system/sdwan` (6.2: `cmdb/system/virtual-wan-link`).
- **FortiGateSdwanHealth** (`fortigate_sdwan_health`): one row per performance SLA (health-check) and member interface; ADVPN shortcuts (`child_intfs`) get their own row with `parent`. Settings `server`, `protocol`, `sla_targets` (latency / jitter / packet-loss thresholds) plus the state from `monitor/virtual-wan/health-check`: `status` (up / down; null means FortiOS reported nothing, not down), `latency_ms`, `jitter_ms`, `packet_loss`, `sla_met`, `session_count`, `tx_bandwidth` / `rx_bandwidth`, `state_changed_at`.
- **FortiGateSdwanRule** (`fortigate_sdwan_rules`): SD-WAN rules (`service`) with `rule_id`, `name`, `mode`, `src`, `dst`, `members` (priority members as interface names, in order), `health_checks`.
- Replaced per VDOM on each sync. If the settings cannot be read, the section fails and nothing is cleared; if only the state cannot be read, the settings still update and that VDOM keeps its last state. All three tables cascade with the firewall and are exported as synced data. IP change assessment reads `gateway`, `source` and `server`.

### 6.4 Proxmox virtualization: `virt.py`
- **ProxmoxInstance**: PVE API connection (`api_url` + `extra_api_urls` for node failover, `auth_username`/`auth_token_id`, secret via `encrypted_secrets`, `verify_tls`).
- **VirtCluster**: a Proxmox cluster (`type`, `is_standalone`, `location_id`, `tenant_id`, `customer_id`).
- **VirtualMachine**: VM/CT (`legacy_vmid`, `node`, `kind` vm/ct, `status`, vcpus/memory/disk), `primary_ip_id`, `device_id` link, `is_template`.
- **VMInterface**: `mac`, `primary_ip`, `bridge`, `vlan_id`.

### 6.5 DNS: `dns.py`
- **DNSServer**: provider abstraction `type` (powerdns/bind9/unbound_opnsense/windows_dns/univention_ucs/technitium/cloudflare); credentials in `encrypted_secrets`, non-secret settings in `extra_config` (for `windows_dns`: `username`, `use_ssl` (HTTP 5985 with forced NTLM message encryption by default, or HTTPS 5986; always written on save, and migration 0197 pinned servers created earlier to HTTPS), optional `winrm_port`, `verify_tls`); `compare_group_id` (optional, `ON DELETE SET NULL`) puts it in a comparison group. `cloudflare` is public DNS (`PUBLIC_DNS_TYPES`): its records have no consistency state, are not a hostname source and cannot join a comparison group.
- **DNSZone**: `type` (forward/reverse), `managed`, `associated_subnet_ids` (`uuid[]`).
- **DNSRecord**: `type` (A/AAAA/PTR/CNAME/MX/TXT/SRV/NS/SOA/CAA), `source` (manual/from_ipam/from_dns_pulled), `consistency_state` (consistent/dns_only/ipam_only/mismatch) for the drift report, optional `ipam_address_id` back-link. `name_norm` / `value_norm` (migration 0203) hold the normalized full name and value (lowercase, no trailing dot, relative names completed with the zone, canonical IPv6), filled on every sync, so records from different products can be compared and merged. Public DNS records also have `proxied` (behind the Cloudflare proxy: `value` is the origin while the internet sees Cloudflare addresses) and `comment` (migration 0262); both stay empty for other sources.
- **DNSCompareGroup** / **DNSCompareGroupDiff** (`dns_compare_group.py`, migration 0203): servers whose content should match (jt-ipam does not sync records between them, it only compares what it pulled; `dns_compare_groups`: unique `name`, `description`, `notify_enabled`, `grace_minutes` 0 to 1440, and the last comparison in `last_checked_at` / `last_status` (ok/pending/mismatch/incomplete/single/incompatible) / `last_message`, `alerted_at` so one batch of differences notifies once, and `excluded_zones` (migration 0204: normalized zone names never compared, for servers that replicate only some zones or hold zones of their own)). Members are compared after each member's pull using the pulled records only; Unbound (OPNsense) servers can only be grouped with each other, and AD service locator data (`_msdcs`, `TrustAnchors`, `DomainDnsZones`, `ForestDnsZones`) is not compared. `dns_compare_group_diffs` holds the current differences: `kind` (zone/record), `zone`, `name`, `type`, `value`, `present_on` / `missing_on` (jsonb lists of server ids), `key_hash` (unique per group), `first_seen_at` (when the server holding it was pulled, i.e. the data time), `confirmed_at` (0204: set once every server missing it has been pulled again at least the grace period after `first_seen_at` and still lacks it; members are pulled one after another, so comparing against the clock would judge stale data), `last_seen_at`. Rows disappear when the servers agree again.
- **CfTunnel** / **CfTunnelIngress** / **CfTunnelRoute** (`cloudflare.py`, migration 0263): Cloudflare tunnels, children of a `cloudflare` DNSServer (deleted with it). `cf_tunnels`: `account_id` / `account_name`, `tunnel_id` (the Cloudflare UUID, unique per server), `name`, `status` (healthy/degraded/down/inactive), `config_source` (cloudflare/local), `config_ok` (whether the services could be read; false does not mean there are none), `connectors` (jsonb: connected cloudflared), `host_ip_id` (the host an administrator set for cloudflared, `ON DELETE SET NULL`, never touched by the sync). `cf_tunnel_ingress`: the services in order (`hostname`, `path`, `service`, `scheme` / `host` / `port`, `no_tls_verify`, `access_required`). `cf_tunnel_routes`: internal networks for WARP users (`network` cidr, `comment`, `virtual_network`). Which host a service reaches is worked out when reading and is not stored. `dns_servers.feature_status` (0263, jsonb) records whether the optional permissions can be read.
- **CfAccessApp** / **CfZoneSecurity** / **DNSPublicChange** (`cloudflare.py`, migration 0264): `cf_access_apps` holds the Cloudflare Access applications: `app_id` (unique per server), `name`, `type`, `hosts` (jsonb: the protected "host[/path]" entries, wildcards allowed), `policies` (jsonb: name, decision and whether it applies to everyone, in order), `protection` (login/everyone/bypass/service, worked out from the policies), `session_duration`. `cf_zone_security` has one row per DNSZone: `ssl_mode`, `min_tls_version`, `always_use_https`, `certs` (jsonb: type, status, covered names, issuer, expiry), `settings_at` and `certs_at` (when each part was read; empty means no permission or not read yet), `tried_at` (orders the next run). `dns_public_changes` is the history of public DNS, kept for 90 days: `zone` / `name` as text (still readable after a zone is gone), `type` (the record type, or `ZONE` when a whole zone appears or disappears), `change` (added/removed/changed), `before` / `after` (jsonb: values and whether proxied), `at`. All three are deleted with their DNSServer or DNSZone.

### 6.6 AdGuard Home: `adguard.py`
- **AdGuardInstance**: HTTP basic-auth (encrypted password), `sync_clients` / `sync_rewrites` toggles. Pull-only enrichment of IPAM data.

### 6.7 phpIPAM migration: `migration_mapping.py`
- **PhpIPAMMigrationMapping**: `(object_type, legacy_id)` → `jt_ipam_id`, with `last_synced_hash` (sha256 of canonical JSON) for idempotent re-runs / change detection and `last_seen_at` for deletion detection.

### 6.8 OUI: `oui.py`
- **OUIVendor**: IEEE MAC vendor lookup. PK = 6-hex `prefix` (first 24 bits), `short_name` / `name`, `source` (Wireshark `manuf`, refreshed monthly).

---

## 7. AI / LLM

- **`ai_chat_conversations`** (per user, `title` from the first question) → **`ai_chat_messages`** (`role` user/assistant, `content`, `model`, `elapsed_ms`; `created_at` uses `clock_timestamp()` so same-turn user→assistant ordering is preserved). Only final Q&A is stored, with no tool traces (those carry internal data). Retention is admin-configured via `system_settings.ai_chat.retention_days`.

---

## 8. Security, RBAC & system

### 8.1 `users` / `groups` / `user_group_members`
- **User**: `username`/`email` (citext unique), `password_hash` (argon2id; NULL for external auth), `auth_provider` (local/ldap/radius/saml/oidc), `external_subject`, `is_active`, `is_admin`, encrypted TOTP (`totp_secret_enc`/`totp_nonce`), lockout (`failed_login_count`/`locked_until`, wrong TOTP codes count too), `last_login_at`/`last_login_ip`, `tokens_valid_after` (access tokens issued earlier are refused: set by Sign out everywhere, deactivation and admin password resets), `totp_last_step` (the last TOTP time step used, so a code cannot be replayed). CHECK: local users must have a password.
- **Group**: `name` (citext unique), `is_builtin`. Membership via `user_group_members` (composite PK).

### 8.2 `permissions`: object-level RBAC (deny by default, A01)
Object-level authorization: `(object_type, object_id, principal_type, principal_id, level)`.
- `object_type` ∈ `customer / section / subnet / ip / device / rack / location` (may be read, written or administered) and `infra / dns_server / dns_zone` (read only, migration 0267) and `firewall / virt_cluster` (read only, migration 0268).
- `infra` = global data (firewalls, NAT, VPN, virtualization, VLAN, VRF, all DNS); it only exists as a wildcard. Before 0267 any wildcard on another type implied it; the migration adds the `infra` row for those principals. `dns_server` covers its zones. `firewall` holds the ID of one firewall or router integration of any vendor (the kinds in `services/nat_sources.SOURCES`) and covers the NAT rules and VPN tunnels whose `source_origin` names it; `virt_cluster` = `virt_clusters.id`.
- `object_id` NULL = wildcard (all objects of that type).
- `principal_type` ∈ `user / group`; `level` ∈ `read / write / admin`.
- Unique on `(object_type, object_id, principal_type, principal_id)`. Anything not granted = no access. `visible_ids()` returns None (all visible: admin or wildcard) / a set (limited) / empty set (none); every list / detail / search / dashboard aggregate / count must scope to it.

### 8.3 `audit_logs`: SHA-256 chain (A08)
`bigint` PK; `actor_user_id`/`actor_ip`/`actor_user_agent`, `object_type`/`object_id` (UUID), `action`, `diff` (jsonb, sensitive fields redacted), `request_id`. `prev_hash` + `this_hash` form a tamper-evident chain; writes are serialized via advisory lock. `object_id` must be a real UUID (don't stuff non-UUIDs).

### 8.4 `encrypted_secrets` (A02 / A04)
AES-256-GCM vault for any sensitive field. `(object_type, object_id, field, key_id)` unique; `ciphertext` + `nonce`. Backs DNS/Proxmox credentials, SNMP communities, TOTP, etc.

### 8.5 `api_tokens`
`token_hash` (sha256; plaintext never stored) + `token_prefix` for identification, `scopes` (`text[]`), `expires_at` (required), usage/revocation timestamps. The never-enforced `object_filters` column was dropped in migration 0199.

### 8.5b `user_sessions` / `user_recovery_codes`
`user_sessions`: one row per sign-in (migration 0200). `refresh_hash` (sha256 of the refresh token kept in the HttpOnly cookie) and `prev_refresh_hash` + `rotated_at` (the previous one stays valid for 60 seconds so several tabs can refresh at once; using it later revokes the session), `expires_at` (idle expiry, pushed forward on each refresh), `revoked_at`/`revoked_reason`, `method` (local/ldap/radius/oidc/saml), `mfa`, `ip`, `user_agent`. Access tokens carry the row's id as `sid`. `user_recovery_codes`: argon2id hashes of the 10 TOTP recovery codes, `used_at` once spent.

### 8.6 `custom_field_definitions`
Admin-defined fields for `object_type` ∈ `subnet / ip / device`. `field_type` ∈ text/int/float/bool/date/select/multi_select/regex, with `options`/`validation_regex`/`required`/`display_order`. Values are validated and stored in each entity's `custom_fields` jsonb. Unique `(object_type, name)`.

### 8.7 `user_preferences`
Per-user (PK = user_id): `locale` (zh-TW/en-US/ja-JP; the CHECK constraint has to be widened by a migration when a language is added, or saving the new one fails with nothing on screen but "save failed"), `theme`, `timezone`, `calendar` (gregorian/minguo), `page_size`, `table_columns` (jsonb, per-table visible columns), `pinned_subnet_ids` (jsonb, dashboard "favourite subnets"), `pinned` (jsonb `{namespace: [id…]}`, generic pins for rooms/locations/racks, stored server-side rather than in localStorage). Note: the online-grace threshold moved to a global setting (`system_settings.online_grace_minutes`), it is no longer a preference.

### 8.8 `system_settings`
Admin key/value store (`key` PK, `value` jsonb, `updated_by`) overriding env. Holds, among others: **source precedence ordering** for hostname / ARP-MAC / device-name / device-model / OS resolution, `online_grace_minutes`, LLM config, AI chat retention.

### 8.9 `notifications` / `webhook_subscriptions`
- **Notification**: in-app per-user (`severity`, `title`, `body`, `link`, optional `object_type`/`object_id`, `read_at`).
- **WebhookSubscription**: outbound (`target_url`, `events` `text[]`, encrypted HMAC `secret`, `headers`, failure tracking). Delivery goes through `safe_http` SSRF checks.

### 8.10 `background_tasks`
Unified record for long-running jobs (`librenms.sync` / `opnsense.sync` / `dns.sync` / `phpipam.migration` / `scanner.run` …): `kind`, `status` (pending/running/succeeded/failed/cancelled), `target_*`, `progress` (0–100), `summary` (jsonb), timestamps. Surfaced at `/api/v1/tasks`.

### 8.11 Certificate storage & distribution: `certificate.py`
- **Certificate**: a managed certificate (`name`, `domains`/SAN, `source_type` (`none`/`url`/`sftp`) + `source_config` jsonb for periodic auto-fetch, `fetch_interval_seconds`, `last_fetch_at`/`last_fetch_error`).
- **CertVersion**: each uploaded/fetched version, with `fingerprint_sha256`, `subject`/`issuer`/`serial`, `not_before`/`not_after`, `cert_pem`/`chain_pem`, AES-GCM-encrypted private key (`key_enc`/`key_nonce`), `is_current`. Missing intermediate/root certs can be completed from the system trust store.
- **CertAgent**: a per-host distribution agent, with `enroll_key_hash`, `scope_cert_ids` (jsonb, deny-by-default), `device_id` (link to a jt-ipam device; name + source IP become clickable in the UI), `last_source_ip` / `recent_sources` (same-key-multi-host detection), `agent_version`, `reported` (jsonb deployment state). The pure-bash agent pulls certs over an `X-Agent-Key` and deploys them to nginx / apache / haproxy / Proxmox VE·PMG·PBS / Zimbra / … with config-test → rollback-on-failure → reload. Private keys are released only to a scoped agent over TLS, each access audited; expiry / drift raises alerts.

---

## 9. Naming & indexing conventions

- Primary keys: UUID (time-ordered) on entities; `bigint` on `audit_logs` / `phpipam_migration_mapping`.
- Enumerations: `text` + CHECK constraint (avoids PG enum value-change pain).
- Time columns: always `timestamptz` (stored as UTC).
- Network types: native `inet` / `cidr` / `macaddr`, with GiST indexes on `subnets.cidr` and `ip_addresses.ip` for containment/overlap queries.
- Polymorphic links use `(object_type, object_id)` (cable terminations, contact assignments, encrypted secrets, notifications).
- Soft delete is avoided; archival uses `archived_at` (subnets) and revocation timestamps (tokens) where needed.

---

## 10. Migration strategy

- Alembic auto-generate is always reviewed manually; never applied blindly.
- Migrations are effectively forward-only; a `downgrade()` is kept for dev.
- Run on a staging/clean container before prod. The current head is around `0080`.
