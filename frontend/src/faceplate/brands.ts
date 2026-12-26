/** 廠牌 → 外觀配色（draw.ts 的 LOOKS）：models.txt 沒有寫的型號依規格排版時，至少顏色像那個廠牌。沒列的用 plain。 */
const LOOK_OF: [RegExp, string][] = [
  [/^dell.*(powerswitch|networking|force10|^dell n\d|s\d{4})/, "netblack"], [/^dell.*(powervault|compellent|equallogic|unity|emc|powerstore|storage)/, "storage"], [/^dell/, "dell14"],
  [/^hpe?\b.*(proliant|apollo|alletra|storeonce|synergy)/, "hpe"], [/^(hpe?|aruba)\b.*(aruba|procurve|officeconnect|comware|flexfabric|\bcx\b)/, "netgray"], [/^hpe?\b/, "netgray"],
  [/^cisco.*(ucs|hyperflex)/, "ucs"], [/^cisco meraki/, "netwhite"], [/^cisco.*(catalyst 9|c9|nexus 9|8[0-9]{3})/, "netsilver"], [/^cisco/, "netslate"], [/^meraki/, "netwhite"],
  [/^juniper/, "netgray"], [/^arista/, "netblack"], [/^(extreme|brocade|enterasys|avaya)/, "netslate"], [/^(ruckus|adtran|edgecore|accton|delta|quanta|ufispace|celestica)/, "netblack"],
  [/^(ubiquiti|unifi)/, "ubnt"], [/^mikrotik/, "netwhite"], [/^(fortinet|sophos|watchguard|zyxel|lancom|draytek|teldat)/, "netwhite"], [/^(palo alto|check point|sonicwall|barracuda|f5|a10|netgate|stormshield|forcepoint|clavister|securepoint)/, "netblack"],
  [/^(huawei|zte|h3c|ruijie|fiberhome|nokia|alcatel|ciena|infinera|ericsson)/, "netsilver"], [/^(d-link|tp-link|netgear|trendnet|tenda|linksys|edimax|cudy|planet|allied telesis|engenius|fs$|fs )/, "netblack"],
  [/^supermicro/, "smc"], [/^(lenovo|ibm)/, "lenovo"], [/^synology/, "syno"], [/^(qnap|netapp|infortrend|promise|hitachi|pure|nimble|truenas|ixsystems|seagate|asustor|overland|quantum)/, "storage"],
  [/^(hikvision|dahua|uniview|vivotek|axis|hanwha|bosch|milesight|reolink)/, "black"], [/^(apc|eaton|cyberpower|vertiv|liebert|raritan|servertech|server technology|tripp|legrand|riello|geist|salicru|socomec)/, "black"],
  [/^(panduit|commscope|corning|leviton|belden|digitus|legrand|r&m|telegartner|ortronics|excel|generic)/, "netblack"], [/^(opengear|lantronix|avocent|perle|digi|aten|raritan|wti)/, "netgray"], [/^(rittal|schroff)/, "netwhite"],
];
export const lookOf = (name: string): string => LOOK_OF.find(([re]) => re.test(name.toLowerCase()))?.[1] ?? "plain";
