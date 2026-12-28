"""非機架式（U 數為 0）的型號長什麼樣子：攝影機、基地台、桌上型設備、導軌設備、直立式 PDU……

型號庫只有 U 數與連接埠，沒有說外形。這裡從型號命名規則與規格頁網址裡的字判斷，匯入型號庫時算好存進
`data["shape"]`，前端 faceplate/shapes.ts 照著畫。判斷不出來的攝影機回 `cam`（畫通用的），其他回 None。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

# 網址與說明裡的字，由明確到籠統
_WORDS = [(s, re.compile(p)) for s, p in (
    ("intercom", r"door-?bell|intercom|door[-_ ]?station|video-?door"),
    ("cam-ptz", r"ptz|speed[-_ ]?dome|pan[-_ ]?tilt|positioning|[-_ ]pt[-_ ]cam"),
    ("cam-fisheye", r"fish-?eye|hemispher"),
    ("cam-turret", r"turret|eye-?_?ball"),
    ("cam-bullet", r"bullet"),
    ("cam-cube", r"\bcube|[-_/]cube|indoor[-_ ]cam"),
    ("cam-dome", r"dome"),
    ("cam-box", r"box[-_ ]?(?:cam|type|style|ip)|c-?mount"),
)]

# 各廠牌的型號命名規則：外形代號 → 樣式。T 半球（turret）、B 槍型、D 圓頂、P 旋轉、F 魚眼、C 立方、X 方型、M 多鏡頭
_CODE = {"T": "cam-turret", "B": "cam-bullet", "D": "cam-dome", "P": "cam-ptz", "F": "cam-fisheye", "C": "cam-cube",
         "X": "cam-box", "M": "cam-multi", "I": "intercom", "H": "cam-pinhole"}
_DAHUA = "T:HDW|PDW|MDW|-T\\d|-DF|TPC-DF B:HFW|PFW|MFW|-B\\d|BF|-AEBF X:-HF P:SD\\d|PTZ|PTS|-PT|-SD|HPTS|PTL|PSDW D:HD[BPE]|-D\\d|MBW|MD F:EBW|EW\\d H:HUM|-UM I:VT[OH] C:PICOO|-C\\d|-K\\d|-A\\d"
_HIK = "I:DS-K|KV|KH P:2DE|2DF|2SE|2SF|2TX|2TD4|2DY|2PT|DP|DE\\d F:2CD29|2CD63|2CD\\dE|2XE T:2CD\\d?\\d3|2CD\\dH3|2TD1217 B:2CD\\d[0T46E]|2CD\\d[A-Z]?A\\d6|2CD\\dA|2TD2|2XS C:2CD\\d4|2CV D:2CD\\d[1257FHPD] X:2CD\\d8"
BRANDS: dict[str, str] = {
    "dahua": _DAHUA, "empiretech": _DAHUA + "|T54|T58 B:B5|Color4K", "kbvision": "B:N$|2\\d{3}N?|3\\d{3} T:4N",
    "hikvision": _HIK, "vikylin": "T:PG23|DT[0T]?|YC23|2T[M8] B:PG20|PG2T|YC20|2B|1T D:PG21|YC21|2F|VK", "annke": "T:C\\d+[DT]|HK|HW|HZ|GK|EG B:FB|FR|FT",
    "hilook": "T:-T B:-B D:-D P:-P C:-C X:-X F:-F", "hikmicro": "X:TD2 B:TD1 P:TD4|TD9|TX", "prama": "T:[A-Z]3 D:[A-Z]1 B:NC1|T\\d P:PZ",
    "uniview": "F:IPC8 P:IPC[56]|EC-P X:IPC5 T:IPC36|IPC3[0-9]?T|-T B:IPC2|IPCB|-B|S3B D:IPC3|-D C:IPC-?[CH]|Uho", "uniarch": "B:-B T:-T D:-D P:-P C:Uho",
    "i-pro": "F:4\\d{3}|SF4 X:[SUX]1[1-4]|SP|SC11|B1 B:[SUXB]\\d?1[57]|17|SPW|W5|M-44 P:6\\d{3}|SC|SW39|SW5|V25 D:.", "panasonic": "F:F4 X:SP[^WV]|[SUX]1[1-3] B:SPW|SPV|[SUX]15 P:SC|SW[35]9|X6|S6 D:WV",
    "vivotek": "F:^FE|^CC|^SF P:^SD|^PZ|^PT M:^MA|^MS T:^IT B:^IB|^TB X:^IP[79]|^IP81 C:^IP D:^FD|^MD|^VD H:^VC",
    "tvt digital": "D:TD-9\\d[235]\\dS?|TD-E\\d1 T:TD-9\\d4|TD-9\\d8|TD-55 B:TD-94[24]2|TD-9\\d[43]|TD-54|TD-95[34] P:TD-8|TD-E3",
    "tiandy": "P:TC-H F:3PN|-F|C35[VP]\\w* 1 M:C35[VX] D:C\\d{1,2}[KJ] T:C\\d{1,2}[HXMYE] B:C\\d{1,2}\\w*", "lilin": "P:^IPS|^PS|^SP|^S[78]|^P[IS] D:^IPD|^LD|^P\\dT|^P[67]R3|^.\\dR[356]\\dx F:^F|IPF B:R8|^LR|^IPR|^ZR|^[A-Z]\\dR T:R[356]|^LE",
    "sunell": "P:IPS|PMD|PTZ|TPT F:FE|IPC80 D:IPD|CHP T:IPV|IRD B:IPR|TPC|TPH X:MV|IPC", "longse": "B:^BM|^BP|LBH T:^CM|^TH D:^DM|LIRD P:^PT|^SP|LPT",
    "trassir": "B:D[24]1|D2[12]\\d{2}W?D?(?:Z?IR[67])|D\\dB|W\\dB T:D[24]S|8[1-4]\\d*\\w*IR2 D:D[2-4]3|D3|D\\dD|W\\dD C:D7|W\\dC|W\\dS P:P\\d|D6", "kedacom": "D:IPC2[62]?5\\d-?[GH]|IPC2[1-3]\\d+-HN|IPC2[36]5 P:IPC4 C:IPC98|IPC5 X:IPC1 B:IPC2|LC",
    "bosch": "M:NDM|NDS-5703 F:NDS|NIN-7[03]|NUC-5|NIN-832 T:NTE|NTV|NDE-3|NUE|NEI B:NBE|NTI|NHT|NBI|NII C:NBC|NUC D:N[DITU][DVEINC]|N[IU]N|NEV|NTD|NTC-2 X:NB[NT]|NTC P:MIC|NDP|NEZ|VG5|AUTODOME|NEP",
    "novus": "F:12F|FE|-6F|9F P:SD|DPT|P/|2DPT B:-\\d+H|-H-|IH T:VE|-\\d+E D:-\\d*[DV]|DV|VP", "anpviz": "P:PT|-X|-[4-9]X B:-B T:-D2|-T D:-D|-V", "safire": "P:SD|PT\\d T:DM|-?T\\d|IPT B:IPB|IPCV|IPTB D:IPD|DM C:CU H:HOLE",
    "hyundai": "", "avycon": "T:N?[KN]?[EKTN]E\\d|N.E T:N.K B:N.B|N[ABT]B D:N.[VD]|NLD F:N.F|N.C P:N.[TZ]|PT M:NM|PNN", "speco technologies": "P:P\\d|PT|\\dX F:F\\d?EYE|\\dF[E] T:^O\\d+[FLV]*[TK] B:^O\\d+[FLVI]*B D:^O\\d+[FLVBTI]*D|DD",
    "cp plus": "P:NP- B:-[NC][CPS]-[TBE][^H]|-T D:-[DV]|-VC T:-[WE]|-DA C:-E\\d|-Q", "arecont vision": "F:AV\\d*8[15]|AV20\\d+|360|180 D:PM|AV\\d+E|D4|AM",
    "sony": "D:-[DEX][HM]|-VM|-EM|-DF|-DM|-HM|-C?X?M\\d P:-[WER][RSPXHZ]|-EP|-ZP|-W[RL] X:-[CEVZ]B|-CH1|-ZB|-CS B:-CH2|-EB6[34]|-CX", "eneo": "D:^I[NEM]?D|^IND|^IPD|^IED T:^I.S|^ISM|^IPP X:^I[NEP]?B|^ICB B:^I.B|^ITB P:^ISD|^I.P F:^I.[MN]",
    "mobotix": "F:Q\\d|c\\d|c ?ONE|i\\d|C2[56] D:V|D\\d|v2 T:Mx-VT|Mx-TT B:Mx-[BT]B|M\\d|M ?ONE|BC P:SD|MOVE P M:S\\d|S ?ONE|T2 C:.",
    "trendnet": "P:IP4|IP[68]\\d\\d?[PI].* D:IP3[2]1|IP342|IP345|IP3\\d1|IP1315|IP262 T:IP1[34]1[579]|IP328|IP1329 B:IP3[012]\\d|IP344|IP13[12][0-9]|IP1328|IP8 C:.",
    "reolink": "T:RLC-[5-8]2|CX8|D[458]|-T|RLC-1220|PCT D:RLC-[5-8]4|RLC-1240 B:RLC-[4-8]1|RLC-12?1|B[458]|PCB|CX4|Bullet P:RLC-8[23]|823|E1|TrackMix|P[34]|Argus PT|TRACK F:FE M:Duo I:Doorbell C:.",
    "interlogix": "D:TVD|TVW T:TVT B:TVB P:TVP|UVP|Legend F:TVF C:TVC|TVQ", "avtech": "B:DGM[125]\\d{2}[1356]|DGM[38]4[46] D:DGM\\d{2}0|DGM24|DGM5[24] T:DGM84|DGM\\d4[2] P:DGM\\d8|DGM.*Z F:DGM\\d.*F",
    "axis": "P:^P5|^Q6|^V5|^M50|^XPQ|^Q8|^D201|^M5 M:^P37|^P47|^P38|^Q37|^M47 F:30[05-9]\\d-|^M43|^M30[57]|^M42 I:^A8 reader:^A1|^A4 C:^M10|^M11[^0-9]|^M20[^2-4] H:^P12|^F D:^[PQM]3|^M4 B:^M20|^P14|^P13.*E$|^Q17|^Q18|^Q19|^P14|ExCam X:^[PQM]1",
    "infinova": "T:VT B:VH|VS2 D:V68|VD|VS P:V17|V6[1-3]|VP X:V62|VK", "vigi": "T:S4 B:S3|C3 D:S2|C2 P:S6|C5|C540 C:.",
    "edimax": "P:PT|IC-7 I:DB F:MD|IC-6230 D:ND|VD B:IR C:IC", "zavio": "D:^D B:^B P:^P C:^F M:^M F:^CF|^CD6 T:^CD B:^CB", "luminys": "T:-\\d*T|\\dT- B:\\dB- D:\\dD- P:\\dP- F:\\dF-|-12F B:\\dL-",
    "imou": "P:Cruiser|Ranger|Rex|A1|PS[2378]|PU|P[ST] T:T[A-Z]*2|IPC-T|Turret B:Bullet|S41|Titan|IPC-F D:Dome C:.", "matrix": "B:CIBR|MIBR|PIBR|BR D:DR T:TR|DT P:PZ F:FE", "avtron": "D:-D|-UM B:-S[FM]|-B P:-X|-HM|-F?PTZ T:-T|-F",
    "homaxi": "T:^IPC\\d+TF B:^IPC\\d+BF|^IPC\\d+BV D:^IPC\\d+D T:^IPC\\d+TV M:MST F:FE P:^IPT", "dallmeier": "D:DDF|DF\\d|SDF|MDF X:^DF P:DDZ|DMZ M:PANOMERA D:RDF", "geovision": "F:FER B:BL T:EB[DF]|TDR D:VD|TVD|TFD|EFD|MFD|FD|MD F:FER P:SD|PTZ|PPTZ M:PNR",
    "d-link": "P:DCS-[56]\\d2|DCS-8[56]|DCS-5\\d B:DCS-7|DCS-47|DCS-4[67]0[13]|DCS-8302 D:DCS-6[0-4]|DCS-4[56]0?2|DCS-F F:DCS-60[01]|DCS-46[23] X:DCS-3 C:DCS", "cnb": "B:^T?B|^V?B|^TB T:^TD D:^V|^D P:^TP|^S C:^C",
    "costar": "D:CDI|CVD|D B:CBI|CBT T:CTI X:CID|DN|AV F:CFE P:CPD", "openeye": "T:B[TB]|CC53T|T\\d B:B\\d|C99 D:D\\d|CC5[0-2] P:P\\d|Z\\d", "eagle eye networks": "T:^D[TP]|^DE B:^[SD]B D:^D[DMF] P:^D?P|^PT X:^DX F:^DF I:^DS C:^C", "vicon": "D:^V9[23]|^V-CELL|D-|D\\d*W B:^V.*B|^V9[58] P:SVFT|^V.*[CX]3|S5 F:FE T:-?T-|W",
    "flir": "P:PT-|Ariel PTZ|DP-|TRITON-PT D:CM-|Quasar CM|Quasar CP-63|DM- X:F[CB]|Elara|CB|Saros|FH X:TCX|Corner T:N\\d+E|CE F:Quasar CF|CP-64 C:.", "brickcom": "D:VD|FD|MD B:OB|WOB|GOB P:OSD|PZ C:CB|WCB X:FB F:-360", "vitek": "T:TNT|TNE|T\\d D:TND|D\\d B:TNB|IVB|B\\d P:P[T|I|O]R|PTZ F:FE",
    "videotec": "P:ULISSE|MPX|MPXL|MAXIMUS MP|MIC B:.", "tenda": "T:-?IT|TC3|ITA|IT\\d B:I?C[TH]|CT|CH\\d|IB D:ID|IC P:RH|RP|CP|TC2|RT", "hanwha": "M:PNM P:XNP|QNP|PNP|TNP|LNP F:NF D:N[DV]-?|NV T:NE B:NO X:NB C:L60",
    "yudor": "D:-K[DHF]|-H B:-K[6BZX] C:.", "tapo": "P:C2[0-2]|C5|TC[4-7]\\d|C56 B:TC65|C3[1-4]|C6|C4 I:D2 C:.", "geutebrueck": "D:EFD|EVD|FD T:EBD P:PTZ|ESD F:FE B:EBC|EFC|BL X:.", "truen": "D:TN-D|TX-D B:TN-B|TX-B P:TN-P|TX-P C:.", "nuvico": "B:-B|B\\d T:-E|-T D:-D|-V P:-P",
    "zmodo": "B:B[GIHSU] D:D[QRPLC] C:.", "escam": "P:Q|PVR B:Brick|QD9|QD3 D:QD5 T:QH", "jvc": "D:V[^X]*2[156]\\d|T21 P:V68|H557|H657|V6 X:H[13]|X3 B:T216", "toshiba": "P:WB[12]1|WP B:WB|WR D:WD|WR", "instar": "P:28|68|90[12]\\d|IN-3 B:98|94|59|29 C:.", "sunba": "P:.", "canon": "P:VB-[RCHM]4 F:VB-H6[34]\\d?|VB-S8[01] D:VB",
    "sparsh": "D:ID|ND|DR B:IB|BR P:P C:.", "everfocus": "D:^E[HD]N B:^EZN X:^E[AQC]N T:^E[BM]N F:SNC", "verint": "D:^V(?:RT|4|5)|FD B:^V.*B|BX P:PTZ", "airlive": "D:VD|MD|DD T:EYDL B:BU|OD P:SD", "sannce": "T:I[59]1\\w*D|D B:I\\d1F C:.", "hiseeu": "P:WHD|HBF|HC|HB6 B:B\\d|HB T:D9",
    "amcrest": "T:-T|T\\dM D:-V|-D|M P:P\\dM-10|PT|HX B:-E|-B|2899", "ernitec": "D:Mercury|Deimos-?D|Wolf|Saturn B:Deimos|Hyperion", "zkteco": "B:IR|BL P:SD D:MD", "zosi": "T:C1[89]|C22 P:C2[89]|C5 B:.", "illustra": "B:-B D:-D F:-F P:-P M:-M X:-C T:-E",
    "honeywell": "T:E5 B:WB D:W4 F:WF P:WZ|PTZ", "hiwatch": "B:.", "verkada": "D:^CD P:^CP F:^CF M:^CH|^CR B:^CB D:^CM", "w box": "B:B D:ID", "rhombus": "D:R[12358] M:R[56]", "pelco": "D:IMP|IME|IBD P:SPE|ESP B:IBE F:EVO|IMF X:IXE", "luma": "T:T B:B", "grandstream": "I:GDS D:GSC36[12]0|GSC36[34] B:GSC36[13]5?0 C:GSC",
    "linovision": "T:TO B:B|ANPR F:FE P:P8|PT", "planet": "D:ICA-[45]\\d B:ICA-3[2-4]|ICA-M3 P:ICA-(?:H|E)?6 C:ICA-W", "moxa": "D:VPort .*P? X:VPort \\d\\w-?2M|VPort 36 B:VPort 07", "intelbras": "D:D B:B P:S[DP]", "360 vision technology": "P:.", "siqura": "B:BL D:FD|MD X:BC F:FE P:PD|HSD",
    "camius": "B:Bolt P:SPOT|TRILUX", "techage": "P:PT|605", "quarkview": "P:.", "ctronics": "P:.", "srihome": "P:.", "google": "C:Nest|Cam", "ring": "I:Doorbell B:.", "eufy": "P:.", "xiaomi": "P:CW C:.", "kerlink": "", "akuvox": "I:.", "2n": "I:.", "fermax": "I:.", "yale": "I:.", "swann": "", "costar video": "", "avertx": "D:D\\d|HD4 P:C B:B",
    "vstarcam": "P:.", "redvision": "P:.", "montavue": "B:MNB|MTB D:MND T:MNT|MTT P:MPT", "digital watchdog": "D:DWC-[MPV][SFVD] B:DWC-[MP][BP]", "iqinvision": "X:IQ7|IQ0 D:IQA|IQD|IQM", "bolin technology": "P:.", "verizon": "", "ajax": "T:Turret B:Bullet D:Dome I:Door",
}


def _compile(rules: str) -> list[tuple[str, re.Pattern[str]]]:
    # 「樣式:正規表示式」一段一段接起來；段落以「空白＋代號＋冒號」分開，樣式裡可以有空白
    parts = re.split(r"(?:^|\s)(\w+):", rules)[1:]
    return [(_CODE.get(k, k), re.compile(v.strip(), re.I)) for k, v in zip(parts[::2], parts[1::2], strict=True)]


_RULES = {k: _compile(v) for k, v in BRANDS.items()}
SEEN = Path(__file__).parent.parent / "resources" / "camera_shapes.txt"


def _seen() -> dict[str, list[tuple[str, re.Pattern[str]]]]:
    """對照實品照片整理出來的規則，比上面照字面猜的優先。"""
    out: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
    for line in SEEN.read_text(encoding="utf-8").splitlines() if SEEN.is_file() else []:
        if line and not line.startswith("#"):
            maker, code, *rx, _proof, _note = line.split("|")
            out.setdefault(maker.lower(), []).append((_CODE.get(code, code), re.compile("|".join(rx), re.I)))
    return out


_SEEN = _seen()
# 這些廠牌的單一網路埠設備不是攝影機
_NOT_CAM = {
    "apc", "eaton", "raritan", "avocent", "panduit", "rittal", "cyberpower", "server technology", "vertiv", "schneider electric", "triton", "legrand", "netio", "bachmann", "powercom", "delta", "bastion", "zpas", "netping", "hw-group", "digital loggers", "zonit",
    "lifesafety power", "wti", "hpe", "hp", "dell", "supermicro", "synology", "qnap", "apple", "raspberry pi", "shelly", "rockwell automation", "mikrotik", "lancom", "avm", "zyxel", "netgear", "tenda router", "konica minolta", "canon printer", "xerox", "ricoh",
    "brother", "intel", "gmktec", "lenovo", "asus", "fujitsu", "ibm", "netapp", "cohesity", "juniper", "ciena", "silex", "snr", "fs", "ruckus", "mimosa networks", "cambium", "teltonika", "nvidia", "philips", "nec", "aten", "asrock", "kerlink", "ripe ncc", "generic", "algo", "moxa nport",
    "smartlabs", "seeed studio", "unipi technology", "wireless-tag technology", "uptime industries", "genetec", "firebat", "allnet", "terramaster", "fanvil", "yealink", "snom", "avaya", "patton", "datto", "sophos", "huawei", "arista", "extreme networks", "fortinet", "palo alto networks",
    "most", "solid optics", "telcord", "ssd", "cisco", "ubiquiti", "tp-link", "allied telesis", "cxr", "pix-link", "ivanti", "nokia", "engenius", "alta labs", "gl.inet", "gl-inet", "phoenix contact", "siemens", "etherwan", "ruggedcom", "digi", "lantronix", "opengear", "perle", "mellanox",
}


def _by_model(maker: str, model: str) -> str | None:
    return next((shape for shape, rx in _SEEN.get(maker, ()) if rx.search(model)), None)


def _camera(maker: str, model: str, text: str) -> str:
    if known := _by_model(maker, model):
        return known
    for shape, rx in _WORDS:
        if rx.search(text):
            return shape
    for shape, rx in _RULES.get(maker, ()):
        if rx.search(model):
            return shape
    return "cam"


def _media(ports: list[dict[str, Any]]) -> list[str]:
    return [str(p.get("media") or "") for p in ports if p.get("type") == "network"]


_CAM_HINT = re.compile(r"camera|cctv|surveillance|bullet|turret|fish-?eye|\bptz|\bdome\b|\bmv\d|protect-?(?:g|ai|cam)|\bdcs-|\bnc\d{3}|tl-ipc|ipcam|vport|^vb-|\buvc\b|unifi protect|\bg[3-6] (?:instant|bullet|dome|pro|flex|turret|ptz)", re.I)


# 沒有重量資料，或重一點、但確定是桌上型的系列
_BOX = re.compile(
    r"^fortinet forti(?:gate|wifi)(?: rugged)? \d\d[a-z]|^allied telesis ar\d+v|^cisco (?:c11[12]\d|isr c?11[1-6]\d|isr8[89]\d|8[19]\d|meraki mx(?:6\d|75)|asa550[56]|c888|c81\d\d|catalyst (?:8[89]\d|1000-8|c9200cx)|ir1?8\d\d|ie-3[2-5])"
    r"|^sophos xgs? ?1\d\d|^sonicwall (?:tz|soho)|^watchguard firebox t\d|^netgate [1246]\d00|^deciso dec[678]\d\d|^forcepoint fp ngfw (?:120|352)|^stormshield sn-s-"
    r"|^securepoint (?:black|rc[12]00)|^barracuda f(?:[12]\d|\d)\db|^hpe aruba (?:2930f-8g|700[58]|ec-1010\d)|^huawei ar6\d\dw|^lancom (?:uf-60|wlc-(?:30|4006))|^mikrotik (?:c53|crs(?!3\d\d.*rm)|css6|rb2011uias-in)"
    r"|^netgear gs1(?:05|08|16)|^pc engines apu|^sangoma pbxact \d\d\b|^tp-link (?:er707|oc200|tl-sg2008)|^yamaha swx2110-[58]g|^zte zxa10 f8|^datto dsw100-8|^orange |^sonar sna-|^lantronix emg|^hpe aruba ec-(?:xs|us)|^supermicro .*-e300-|^juniper srx(?:1[01]0|210|300|320)", re.I)
_NOT_BOX = re.compile(r"rack|\brm\b|\d-rm|\b1u\b|\bkit\b|hikvision|supermicro|flex 700|ericsson|\buap\b", re.I)


def boxed(name: str, u_height: float, data: dict[str, Any]) -> bool:
    """型號庫寫成 1U、實際上是放在層板上的小機器（FortiGate 60F、ER-X）：很輕、孔不多，多半用變壓器供電。"""
    kg, ports, power = data.get("weight_kg"), data.get("ports") or [], data.get("power") or []
    if not 0 < u_height <= 1 or not power or any(p.get("type") in ("front", "rear") for p in ports) or not any(p.get("type") == "network" for p in ports):
        return False
    if _BOX.search(name) and len(ports) <= 24 and not re.search(r"-rm\b|\+rm\b", name, re.I):
        return True
    if not kg or _NOT_BOX.search(name):
        return False
    adapter = all(str(p.get("media") or "").startswith(("dc-", "usb", "molex")) for p in power)
    return (kg <= 1.6 and len(ports) <= 24) if adapter else (kg <= 1.1 and len(ports) <= 11)


def certain(manufacturer: str, model: str) -> str | None:
    """只看名稱就能確定的外形；確定不了回 None。"""
    name = f"{manufacturer.strip()} {model}".lower()
    return next((shape for shape, rx in _FIRST if rx.search(name)), None)


def corrected(manufacturer: str, model: str, old: str | None) -> str | None:
    """已經裝好的型號庫，照現在的規則應該是哪種外形（device_library._apply_extra）；不必改就回 None。"""
    new = certain(manufacturer, model)
    if not new and old and old.startswith(("cam", "intercom")):          # 逐廠牌的規則只看型號，不是攝影機的不能套
        new = _by_model(manufacturer.strip().lower(), model)
    return new if new != old else None


def shape_of(manufacturer: str, model: str, u_height: float, data: dict[str, Any], comments: str = "", *,
             child: bool = False) -> str | None:
    """回外形代號；機架式的（U 數大於 0）回 None。"""
    if u_height > 0:
        return None
    maker, ports = manufacturer.strip().lower(), data.get("ports") or []
    text = f"{model} {comments}".lower()
    nets = _media(ports)
    wired = [m for m in nets if not m.startswith(("ieee802.1", "other-wireless", "gsm", "cdma", "lte", "4g", "5g", "virtual", "bridge", "lag"))]
    radio = any(m.startswith("ieee802.11") for m in nets)
    name = f"{maker} {model}".lower()
    if first := certain(manufacturer, model):
        return first
    if child and (not data.get("power") or _BLADE.search(name)):
        return "module"
    if len(data.get("outlets") or []) >= 2:
        return "strip" if len(data["outlets"]) > 5 or re.search(r"pdu|\bap7|\bap8", text) else "ups"
    if len(wired) <= 2 and (_CAM_HINT.search(text) or (len(nets) in (1, 2) and maker not in _NOT_CAM and not radio)
                            or (radio and maker in BRANDS)):
        if maker == "canon" and not model.startswith("VB-"):
            return "printer"
        return _camera(maker, model, text)
    for shape, rx in _OTHER:
        if rx.search(name):
            return shape
    if radio and len(wired) <= 2:
        return "ap"
    return "desk" if ports or data.get("power") else None


_BLADE = re.compile(r"poweredge|proliant|synergy|ucs|thinksystem|supermicro|bladecenter|-node|controller")
# 看連接埠之前就能確定的
_FIRST = [(s, re.compile(p)) for s, p in (
    ("intercom", r"^fanvil i6\d"), ("cam-turret", r"synology tc\d"), ("cam-bullet", r"synology bc\d"),
    ("cam-fisheye", r"unifi protect ai 360"), ("cam-ptz", r"^indigovision .*ptz|^hikvision ds-2td6"), ("cam-bullet", r"^indigovision .*bullet"),
    ("cam-dome", r"^indigovision .*dome"), ("cam-box", r"^(?:siqura|tkh security) bc\d"), ("cam", r"^indigovision .*fixed camera|^grundig g[du]-ci-bc"),
    ("board", r"motherboard|\bmbd-|raspberry|banana pi|seeed|^asrock \d|^asus (?:prime|pro ws|tuf|rog)"),
    ("ap", r"nest wifi|datto ap\d|snom m\d|yealink w\d"), ("module", r"primergy bx\d|\bpsu\b"), ("strip", r"netio powerbox"),
    ("ap", r"fortiap |google wifi|tew-\d+dap|in-wall\b"), ("cam-box", r"autovu sharp"), ("board", r"wt32-|jetson"),
    ("inject", r"tpe-1\d\dg|ipoe-16|poe texas gbt|^generic wall box|ubiquiti (?:poe \d|instant poe|10g poe|surge)|media-converter|dis-m100g|typec0502g"),
    ("din", r"allied telesis ie\d|cisco ir11|dis-100g|fs i(?:es|mc)\d|\bim?c?-2m2t|fortigate rugged|\bisw-\d"),
    ("tower", r"celsius w|as-3015a"), ("nas", r"^asustor "),
    ("mini", r"minisforum|zimaboard|thinkcentre \S+ tiny|dgx spark"),
    ("desk", r"\bgl-axt?\d|genexis fiber|hitron ht|motorola mb\d|wiprobe|adtran 4\d\d|apc ap9319|silex [ds][sd]-"),
    ("din", r"rockwell|controllogix|shelly|phoenix contact|unipi|\bnport"),
    ("ups", r"\bsmt\d|\bsmc\d|\bsua\d|apc sc\d{3}|apc b[xc]\d{3}|cp\d+avr|smart-ups|back-ups|\bups\b|powercom|ultrablok"),
    ("mini", r"yealink (?:mcore|roomcast)|optiplex \S+ micro|promini|hp 260 g|aoostar|latitude|pro 14 plus|thinkpad|macbook"), ("tower", r"macpro"),
    ("desk", r"algo \d|ubiquiti ai port|fritz!box|archer|\bhap\b|\bhex\b|unifi express|cloud gateway|\blt\d{3} v"),
)]
_OTHER = [(s, re.compile(p)) for s, p in (
    ("dish", r"powerbeam|litebeam|gigabeam|nanobeam|airgrid|airfiber|\brblhg|\blhg|\bldf|dynadish|mimosa (?:networks )?[bc]\d|wireless wire|cube 60"),
    ("panel", r"nanostation|isostation|liteap|\brocket|sxt|mantbox|\bdisc lite|basebox|mimosa (?:networks )?a\d|\bcpe\d|sector"),
    ("board", r"motherboard|\bmbd-|raspberry|banana|seeed|\bboard\b"),
    ("printer", r"laserjet|pagewide|designjet|officejet|bizhub|xerox|ricoh|brother|imagerunner|mfp"),
    ("phone", r"fanvil|yealink|snom|avaya|\bphone\b|\bcp-[78]\d"),
    ("din", r"rockwell|controllogix|phoenix contact|siemens|ruggedcom|etherwan|\bnport|shelly|unipi|teltonika|\bies?-|\bids-|simatic|eds-|\bdin\b"),
    ("nas", r"synology|qnap|terramaster|microserver"),
    ("ups", r"\bsmt|\bsmc|\bsua|\bups\b|smart-ups|back-ups|powercom|cyberpower"),
    ("tower", r"optiplex|prodesk|elitedesk|poweredge t|precision|\btower\b|storeever"),
    ("mini", r"nuc|nucbox|mac mini|mac studio|appletv|thin client|minisforum|firebat|acemagician|t-bao|\bg\d mini|datto"),
    ("module", r"poweredge (?:fc|m)\d|proliant bl|\bblade\b|controller\b|-hnt[a-z]*\b|interconnect|\bmodule\b|storage processor"),
    ("ap", r"airengine|\bap-?\d|\bap\d|aironet|\bwap\b|\bwap|\bcap\b|cap a|\bmr\d|u6|u7|\buap|unifi ac|nanostation|nanobeam|litebeam|powerbeam|rocket|airgrid|mimosa|\bbullet m|access point|\bsxt|lhg|\beap\d|nwa|wac|wax|ruckus"),
    ("strip", r"\bpdu\b|\bpx[234]"),
    ("inject", r"injector|\bpoe-|media converter|\bmc\d{3}|sfp module"),
)]

# 規則的指紋：變了就重新更正已經裝好的型號庫
FIRST_MARK = hashlib.sha256(repr([[(s, rx.pattern) for s, rx in rules] for rules in (_FIRST, *_SEEN.values())]).encode()).hexdigest()[:12]
