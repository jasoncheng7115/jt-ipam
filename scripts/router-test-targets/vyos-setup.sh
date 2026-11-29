#!/bin/vbash
# VyOS 測試設定（run.sh 用 vyos 身分執行；__KEY__ 由 run.sh 換成隨機金鑰）
source /opt/vyatta/etc/functions/script-template
configure
set interfaces dummy dum0 address 192.0.2.1/24
set service https api keys id jtipam key '__KEY__'
set service https api rest
set firewall group address-group servers address 192.0.2.10
set firewall group address-group servers address 192.0.2.11
set firewall group network-group mgmt network 198.51.100.0/24
set firewall ipv4 forward filter default-action drop
set firewall ipv4 forward filter rule 10 action accept
set firewall ipv4 forward filter rule 10 description 'Allow web'
set firewall ipv4 forward filter rule 10 destination group address-group servers
set firewall ipv4 forward filter rule 10 destination port 443
set firewall ipv4 forward filter rule 10 protocol tcp
set firewall ipv4 forward filter rule 20 action accept
set firewall ipv4 forward filter rule 20 description 'SSH from mgmt'
set firewall ipv4 forward filter rule 20 source group network-group mgmt
set firewall ipv4 forward filter rule 20 destination port 22
set firewall ipv4 forward filter rule 20 protocol tcp
set firewall ipv4 forward filter rule 30 action drop
set firewall ipv4 forward filter rule 30 description 'Old rule'
set firewall ipv4 forward filter rule 30 disable
set firewall ipv4 name LAN-IN rule 5 action accept
set firewall ipv4 name LAN-IN rule 5 source address 192.0.2.0/24
set nat destination rule 100 description 'Publish web'
set nat destination rule 100 inbound-interface name eth0
set nat destination rule 100 destination address 198.51.100.20
set nat destination rule 100 destination port 8443
set nat destination rule 100 protocol tcp
set nat destination rule 100 translation address 192.0.2.10
set nat destination rule 100 translation port 443
set service dhcp-server shared-network-name LAN subnet 192.0.2.0/24 subnet-id 1
set service dhcp-server shared-network-name LAN subnet 192.0.2.0/24 option default-router 192.0.2.1
set service dhcp-server shared-network-name LAN subnet 192.0.2.0/24 range 0 start 192.0.2.100
set service dhcp-server shared-network-name LAN subnet 192.0.2.0/24 range 0 stop 192.0.2.150
set service dhcp-server shared-network-name LAN subnet 192.0.2.0/24 static-mapping printer ip-address 192.0.2.50
set service dhcp-server shared-network-name LAN subnet 192.0.2.0/24 static-mapping printer mac 00:1b:44:11:3a:c1
set vpn ipsec esp-group ESP proposal 1 encryption aes256
set vpn ipsec esp-group ESP proposal 1 hash sha256
set vpn ipsec ike-group IKE proposal 1 encryption aes256
set vpn ipsec ike-group IKE proposal 1 hash sha256
set vpn ipsec interface dum0
set vpn ipsec authentication psk branch id 192.0.2.1
set vpn ipsec authentication psk branch id 203.0.113.9
set vpn ipsec authentication psk branch secret 'test-psk-not-real'
set vpn ipsec site-to-site peer branch authentication mode pre-shared-secret
set vpn ipsec site-to-site peer branch remote-address 203.0.113.9
set vpn ipsec site-to-site peer branch local-address 192.0.2.1
set vpn ipsec site-to-site peer branch default-esp-group ESP
set vpn ipsec site-to-site peer branch ike-group IKE
set vpn ipsec site-to-site peer branch tunnel 1 local prefix 192.0.2.0/24
set vpn ipsec site-to-site peer branch tunnel 1 remote prefix 203.0.113.0/24
commit
save
exit
