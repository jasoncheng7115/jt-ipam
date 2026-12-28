"""SQLAlchemy 2.0 ORM models."""

from app.models.address import IPAddress
from app.models.adguard import AdGuardInstance
from app.models.advanced import (
    ASN,
    Circuit,
    CircuitType,
    Contact,
    ContactAssignment,
    ContactGroup,
    ContactRole,
    Provider,
    Tenant,
    TenantGroup,
    WirelessLink,
    WirelessSSID,
)
from app.models.ai_chat import AIChatConversation, AIChatMessage
from app.models.ai_finding import AIFinding
from app.models.anomaly_observation import AnomalyObservation
from app.models.audit import AuditLog
from app.models.background_task import BackgroundTask
from app.models.base import Base
from app.models.cert_push_target import CertPushTarget
from app.models.certificate import CertAgent, CertDeployNotice, Certificate, CertVersion
from app.models.change_impact import (
    ChangePlan,
    ChangePlanRevision,
    ChangeTask,
    ImpactAIArtifact,
    ImpactDependencyGroup,
    ImpactDependencyMember,
    ImpactEvidence,
    ImpactFinding,
    ImpactGap,
    ImpactRelation,
    ImpactReview,
    ImpactRun,
    ImpactService,
    ImpactServiceEndpoint,
)
from app.models.checkmk import CheckmkHost, CheckmkInstance
from app.models.checkpoint import (
    CheckPointGateway,
    CheckPointObject,
    CheckPointRule,
    CheckPointServer,
)
from app.models.checkpoint_gaia import CheckPointDhcpSubnet, CheckPointGaiaTarget
from app.models.cloudflare import (
    CfAccessApp,
    CfTunnel,
    CfTunnelIngress,
    CfTunnelRoute,
    CfZoneSecurity,
    DNSPublicChange,
)
from app.models.custom_field import CustomFieldDefinition
from app.models.customer import Customer
from app.models.device import Device
from app.models.device_group import DeviceGroup
from app.models.device_model import (
    CardModel,
    DeviceCard,
    DeviceLibraryEntry,
    DeviceModel,
    ModuleLibraryEntry,
)
from app.models.dhcp import DHCPExclusion, DHCPPoolRange
from app.models.dhcp_sighting import DHCPSighting
from app.models.dhcp_standalone import IscDhcpServer, KeaDhcpServer
from app.models.dns import DNSRecord, DNSServer, DNSZone
from app.models.dns_compare_group import DNSCompareGroup, DNSCompareGroupDiff
from app.models.domain import Domain
from app.models.draytek import DrayTekACS, DrayTekACSDevice, DrayTekPort, DrayTekRouter, DrayTekVLAN
from app.models.encrypted_secret import EncryptedSecret
from app.models.event_rule import EventRule
from app.models.external_dns import ExternalDnsChange, ExternalDnsResult, IntegrationOwnAddress
from app.models.firewall import (
    OPNsenseAliasMapping,
    OPNsenseFirewall,
    OPNsenseRuleLabel,
    OPNsenseSyncedAlias,
)
from app.models.firewall_rule import OPNsenseRule
from app.models.fortigate import (
    FortiGateAddressObject,
    FortiGateFirewall,
    FortiGatePolicy,
    FortiGateSdwanHealth,
    FortiGateSdwanMember,
    FortiGateSdwanRule,
)
from app.models.fw_snapshot import FwRuleSnapshot
from app.models.hyperv import HyperVInstance
from app.models.ip_change_log import IPChangeLog
from app.models.ip_cooldown import IPCooldown
from app.models.ip_hostname import IPHostnameObservation
from app.models.ip_liveness import IPLivenessDay
from app.models.ip_path import IPPathHop
from app.models.ip_range import IPRange
from app.models.ip_request import IPRequest, IPRequestEvent, IPRequestStageApproval
from app.models.isoinsight import IsoInsightLease, IsoInsightSource, IsoInsightSyncRun
from app.models.jump_host import JumpHost
from app.models.k8s import K8sCidr, K8sCluster, K8sHostname, K8sIPPool, K8sNode, K8sServiceIP
from app.models.librenms import ARPEntry, FDBEntry, LibreNMSDevice, LibreNMSInstance
from app.models.location import Location, Rack
from app.models.maintenance import MaintenanceScope, MaintenanceSuppression, MaintenanceWindow
from app.models.migration_mapping import PhpIPAMMigrationMapping
from app.models.mikrotik import MikroTikAddressList, MikroTikNeighbor, MikroTikRouter, MikroTikRule
from app.models.nat import NATTranslation
from app.models.notification import Notification, WebhookSubscription
from app.models.ocs import OcsServer
from app.models.openstack import OpenStackInstance, OpenStackPort, OpenStackSubnet
from app.models.openwrt import OpenWrtIPSet, OpenWrtRouter, OpenWrtRule
from app.models.oui import OUIVendor
from app.models.paloalto import (
    PaloAltoAddressObject,
    PaloAltoFirewall,
    PaloAltoPolicy,
)
from app.models.permission import Permission
from app.models.pfsense import PfSenseFirewall, PfSenseSyncedAlias
from app.models.physical import (
    Cable,
    CableSuggestion,
    CableTermination,
    DevicePort,
    DevicePowerPort,
    DevicePowerProfile,
    PowerFeed,
    PowerOutlet,
    PowerPanel,
    VPNTunnel,
)
from app.models.pve_firewall import (
    PVEFirewallGroup,
    PVEFirewallIPSet,
    PVEFirewallRule,
    PVEFirewallState,
)
from app.models.rack_reservation import RackReservation
from app.models.recog import RecogDatabase
from app.models.relay_node import RelayNode, RelayNodeScope, RelaySession
from app.models.rustdesk import RustDeskAuditEvent, RustDeskPeer, RustDeskPeerDelete, RustDeskServer
from app.models.scan_agent import ScanAgent
from app.models.scan_agent_cycle import ScanAgentCycle
from app.models.section import Section
from app.models.snmp import SnmpCredential, SnmpNeighbor, SnmpRun, SnmpTarget
from app.models.sophos import SophosFirewall, SophosHostObject, SophosRule
from app.models.ssh_credential import SSHCredential
from app.models.subnet import Subnet
from app.models.sunshine import SunshineGrant, SunshineHost, SunshineSession
from app.models.system_setting import SystemSetting
from app.models.technitium import TechnitiumDhcpScope, TechnitiumDhcpServer
from app.models.topology_layout import TopologyLayout, TopologyLayoutDefault
from app.models.unmanaged_sighting import UnmanagedSighting
from app.models.user import APIToken, Group, User, UserGroupMember, UserPreference
from app.models.user_session import UserRecoveryCode, UserSession
from app.models.virt import (
    ProxmoxInstance,
    VirtCluster,
    VirtualMachine,
    VMInterface,
)
from app.models.vlan import VLAN, DeviceVLAN, VLANDomain
from app.models.vrf import VRF
from app.models.vyos import VyOSGroup, VyOSRouter, VyOSRule
from app.models.warroom_intel import WarroomIntelBatch, WarroomIntelStream
from app.models.wazuh import WazuhAgent, WazuhInstance
from app.models.windows_dhcp import WindowsDhcpServer
from app.models.zabbix import ZabbixHost, ZabbixInstance

__all__ = [
    "ASN",
    "VLAN",
    "VRF",
    "AIChatConversation",
    "AIChatMessage",
    "APIToken",
    "ARPEntry",
    "AnomalyObservation",
    "AuditLog",
    "Base",
    "Cable",
    "CableSuggestion",
    "CableTermination",
    "CardModel",
    "CertAgent",
    "CertDeployNotice",
    "CertPushTarget",
    "CertVersion",
    "Certificate",
    "CfAccessApp",
    "CfTunnel",
    "CfTunnelIngress",
    "CfTunnelRoute",
    "CfZoneSecurity",
    "ChangePlan",
    "ChangePlanRevision",
    "ChangeTask",
    "CheckmkHost",
    "CheckmkInstance",
    "Circuit",
    "CircuitType",
    "Contact",
    "ContactAssignment",
    "ContactGroup",
    "ContactRole",
    "CustomFieldDefinition",
    "DHCPExclusion",
    "DHCPPoolRange",
    "DNSCompareGroup",
    "DNSCompareGroupDiff",
    "DNSPublicChange",
    "DNSRecord",
    "DNSServer",
    "DNSZone",
    "Device",
    "DeviceCard",
    "DeviceGroup",
    "DeviceLibraryEntry",
    "DeviceModel",
    "DevicePort",
    "DevicePowerPort",
    "DevicePowerProfile",
    "DeviceVLAN",
    "Domain",
    "DrayTekACS",
    "DrayTekACSDevice",
    "DrayTekPort",
    "DrayTekRouter",
    "DrayTekVLAN",
    "EncryptedSecret",
    "EventRule",
    "ExternalDnsChange",
    "ExternalDnsResult",
    "FDBEntry",
    "Group",
    "HyperVInstance",
    "IPAddress",
    "IPChangeLog",
    "IPCooldown",
    "IPHostnameObservation",
    "IPLivenessDay",
    "IPPathHop",
    "IPRange",
    "IPRequest",
    "IPRequestEvent",
    "IPRequestStageApproval",
    "ImpactAIArtifact",
    "ImpactDependencyGroup",
    "ImpactDependencyMember",
    "ImpactEvidence",
    "ImpactFinding",
    "ImpactGap",
    "ImpactRelation",
    "ImpactReview",
    "ImpactRun",
    "ImpactService",
    "ImpactServiceEndpoint",
    "IntegrationOwnAddress",
    "JumpHost",
    "K8sCidr",
    "K8sCluster",
    "K8sHostname",
    "K8sIPPool",
    "K8sNode",
    "K8sServiceIP",
    "LibreNMSDevice",
    "LibreNMSInstance",
    "Location",
    "MaintenanceScope",
    "MaintenanceSuppression",
    "MaintenanceWindow",
    "MikroTikAddressList",
    "MikroTikNeighbor",
    "MikroTikRouter",
    "MikroTikRule",
    "ModuleLibraryEntry",
    "NATTranslation",
    "Notification",
    "OPNsenseAliasMapping",
    "OPNsenseFirewall",
    "OPNsenseRuleLabel",
    "OPNsenseSyncedAlias",
    "OcsServer",
    "OpenStackInstance",
    "OpenStackPort",
    "OpenStackSubnet",
    "OpenWrtIPSet",
    "OpenWrtRouter",
    "OpenWrtRule",
    "PVEFirewallGroup",
    "PVEFirewallIPSet",
    "PVEFirewallRule",
    "PVEFirewallState",
    "Permission",
    "PfSenseFirewall",
    "PfSenseSyncedAlias",
    "PhpIPAMMigrationMapping",
    "PowerFeed",
    "PowerOutlet",
    "PowerPanel",
    "Provider",
    "ProxmoxInstance",
    "Rack",
    "RackReservation",
    "RelayNode",
    "RelayNodeScope",
    "RelaySession",
    "SSHCredential",
    "ScanAgent",
    "ScanAgentCycle",
    "Section",
    "SnmpCredential",
    "SnmpNeighbor",
    "SnmpRun",
    "SnmpTarget",
    "SophosFirewall",
    "SophosHostObject",
    "SophosRule",
    "Subnet",
    "SunshineGrant",
    "SunshineHost",
    "SunshineSession",
    "Tenant",
    "TenantGroup",
    "TopologyLayout",
    "TopologyLayoutDefault",
    "UnmanagedSighting",
    "User",
    "UserGroupMember",
    "UserPreference",
    "UserRecoveryCode",
    "UserSession",
    "VLANDomain",
    "VMInterface",
    "VPNTunnel",
    "VirtCluster",
    "VirtualMachine",
    "VyOSGroup",
    "VyOSRouter",
    "VyOSRule",
    "WarroomIntelBatch",
    "WarroomIntelStream",
    "WazuhAgent",
    "WazuhInstance",
    "WebhookSubscription",
    "WirelessLink",
    "WirelessSSID",
    "ZabbixHost",
    "ZabbixInstance",
]
