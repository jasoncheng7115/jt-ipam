# DrayTek Vigor CLI samples

Every file here is copied from the **example output printed in DrayTek's own manuals**, not from a real router:

- `Vigor2927 Series User's Guide V1.6` (draytek.com, Telnet Command chapter): `sys_version.txt`, `vlan_status.txt`,
  `show_lan.txt`, `ip_arp_status.txt`, `srv_dhcp_status.txt`, `srv_nat_showall.txt`, `wan_status.txt`, `vpn_list_com.txt`
- Addresses: the manual's own private examples, with the vendor's default LAN subnet renumbered to 10.100.10.x (same width, so the column positions are unchanged); other ranges as printed.

The manual has no example for `port status`, `vpn list <n> net` or `vpn list <n> out`; there is no fixture for them,
and the parsers treat an unrecognised layout as "format unknown", never as an empty success.
When real output from a router is available, add it next to these (de-identified) and keep both.
