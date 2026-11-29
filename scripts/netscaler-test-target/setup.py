# ruff: noqa: S310, S603, S607 -- 單機測試靶（不隨產品安裝）：只連參數給的 NITRO 位址（限 http/https）、openssl 產生自簽憑證
"""NetScaler 測試靶的初始設定：自簽憑證做成 certkey「site」，綁到 SSL 虛擬伺服器 lb-ssl（容器 IP:443）。

虛擬伺服器要是 UP 才會回 TLS：掛一個關掉健康檢查的服務（位址是文件保留範圍，不需要真的連得到）。
用法：python3 setup.py <NITRO http 位址> <nsroot 密碼檔> <容器 IP>
"""
import base64
import json
import subprocess
import sys
import tempfile
import time
import urllib.request

base, pwfile, ip = sys.argv[1], sys.argv[2], sys.argv[3]
if not base.startswith(("http://", "https://")):
    raise SystemExit("NITRO 位址要是 http:// 或 https://")
pw = open(pwfile).read().strip()


def call(method: str, path: str, body: dict | None = None, action: str = "") -> dict:
    url = f"{base}/nitro/v1/config/{path}" + (f"?action={action}" if action else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"X-NITRO-USER": "nsroot", "X-NITRO-PASS": pw,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        data = json.loads(e.read() or b"{}")
        if data.get("errorcode") in (273, 1642):          # 已經存在（重跑）
            return data
        raise SystemExit(f"{method} {path}: {data}")


with tempfile.TemporaryDirectory() as d:
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                    "-days", "30", "-subj", "/CN=site.example.net", "-addext", "subjectAltName=DNS:site.example.net",
                    "-keyout", f"{d}/k", "-out", f"{d}/c"], check=True, capture_output=True)
    for name, src in (("seed.crt", "c"), ("seed.key", "k")):
        call("POST", "systemfile", {"systemfile": {"filename": name, "filelocation": "/nsconfig/ssl/",
                                                   "filecontent": base64.b64encode(open(f"{d}/{src}", "rb").read()).decode(),
                                                   "fileencoding": "BASE64"}})
call("POST", "sslcertkey", {"sslcertkey": {"certkey": "site", "cert": "seed.crt", "key": "seed.key"}})
call("POST", "lbvserver", {"lbvserver": {"name": "lb-ssl", "servicetype": "SSL", "ipv46": ip, "port": 443}})
call("POST", "sslvserver_sslcertkey_binding", {"sslvserver_sslcertkey_binding": {"vservername": "lb-ssl", "certkeyname": "site"}})
call("POST", "service", {"service": {"name": "svc-dummy", "ip": "192.0.2.80", "servicetype": "HTTP", "port": 80,
                                     "healthmonitor": "NO"}})
call("POST", "lbvserver_service_binding", {"lbvserver_service_binding": {"name": "lb-ssl", "servicename": "svc-dummy"}})
call("POST", "nsconfig", {"nsconfig": {}}, action="save")
for _ in range(20):
    if (call("GET", "lbvserver/lb-ssl").get("lbvserver") or [{}])[0].get("curstate") == "UP":
        break
    time.sleep(2)
