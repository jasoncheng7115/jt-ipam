#!/usr/bin/env bash
# =============================================================================
# 系統匯入的大檔要過得了 nginx（不做任何真實安裝；不需 root；不碰系統）
#
# 2027-01-02：後端收到 512 MB，nginx 的站台設定卻只放 16 MB，從網頁匯入大一點的匯出檔會被擋（413）。
# 有裝 nginx 時，另外在自己的暫存目錄跑一個 nginx，真的送一個 20 MB 的檔案過去。
# =============================================================================
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../jt-ipam.sh"; ROOT="$HERE/../.."
PASS=0; FAIL=0
ok()  { echo "  ok: $*"; PASS=$((PASS+1)); }
bad() { echo "  FAIL: $*" >&2; FAIL=$((FAIL+1)); }
echo "== nginx: system import =="

TMP="$(mktemp -d)"; PIDS=()
trap 'for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null || true; done; rm -rf "$TMP"' EXIT
run() { ( set +e; source "$SCRIPT" >/dev/null 2>&1; trap - EXIT; nginx_transfer_import "$1" ) >/dev/null 2>&1 || true; }

for f in jt-ipam.conf jt-ipam-external-proxy.conf; do
    # 舊站台：拿掉這一段，升級後要與範本相同
    awk '/# jt-ipam-transfer-import:/ {skip=1} /^    location \/api\/ \{/ {skip=0} !skip' "$ROOT/deploy/nginx/$f" > "$TMP/site"
    grep -q 'transfer/import' "$TMP/site" && bad "舊設定準備錯了"
    run "$TMP/site"
    cmp -s "$TMP/site" "$ROOT/deploy/nginx/$f" && ok "$f 升級後與範本相同" || { bad "$f 升級後與範本不同"; diff "$ROOT/deploy/nginx/$f" "$TMP/site" >&2 || true; }
    cp "$TMP/site" "$TMP/once"; run "$TMP/site"; cmp -s "$TMP/once" "$TMP/site" && ok "$f 重跑不會再改" || bad "$f 重跑又改了一次"
done
# 手改過的站台：後端位址照它自己的、大括號換行、多個 server 都要加；註解裡提到不算有
cat > "$TMP/hand" <<'C'
# example: location /api/v1/system/transfer/import/ { ... }
upstream ipam { server 10.9.8.7:9000; }
server {
  listen 443;
  location   ^~  /api/
  {
      # proxy_pass http://127.0.0.1:1;
      include /etc/nginx/snippets/jt-ipam-proxy.conf; proxy_set_header Host $host;
      proxy_pass http://ipam;
  }
}
server {
	location /api/ { # second
		if ($request_method = TRACE) { return 405; }
		proxy_pass http://10.9.8.7:9000 ;
	}
}
server {
    location /api/ { limit_req zone=api burst=80 nodelay; proxy_pass http://one:8000; include /etc/nginx/snippets/jt-ipam-proxy.conf; } # one line
}
C
run "$TMP/hand"
[[ "$(grep -c 'location /api/v1/system/transfer/import/ {' "$TMP/hand")" == 4 && "$(grep -c "^            proxy_pass http://one:8000;$" "$TMP/hand")" == 1 ]] && ok "手改過的站台每個 server 都加上" || { bad "手改過的站台沒有都加"; cat "$TMP/hand" >&2; }
[[ "$(grep -c '^            proxy_pass http://ipam;$' "$TMP/hand")" == 1 && "$(grep -c '^            proxy_pass http://10.9.8.7:9000;$' "$TMP/hand")" == 1 ]] && ok "後端位址照站台原本的" || bad "後端位址不對"
grep -q '127.0.0.1:8000' "$TMP/hand" && bad "寫成預設的後端位址" || ok "沒有寫死預設的後端位址"
if command -v mawk >/dev/null 2>&1; then                     # Debian 預設的 awk 是 mawk
    mkdir "$TMP/bin"; ln -s "$(command -v mawk)" "$TMP/bin/awk"
    sed '/# jt-ipam-transfer-import:/,/^$/d' "$TMP/hand" > "$TMP/hand2"; PATH="$TMP/bin:$PATH" run "$TMP/hand2"
    cmp -s "$TMP/hand" "$TMP/hand2" && ok "mawk 的結果一樣" || { bad "mawk 的結果不同"; diff "$TMP/hand" "$TMP/hand2" >&2 || true; }
fi
cp "$TMP/hand" "$TMP/hand1"; run "$TMP/hand"; cmp -s "$TMP/hand" "$TMP/hand1" && ok "手改過的站台重跑不會再加" || bad "重跑又加了一次"
# 看不懂的寫法不動它
# 也不動：有自己的轉送規則（照抄一份沒有這些的，檔案可能送到別的主機）
for pass in 'proxy_pass http://127.0.0.1:8000/api/;' 'proxy_pass $backend;' 'uwsgi_pass ipam;' \
            'proxy_pass https://ipam; proxy_ssl_server_name on;' 'proxy_pass http://ipam; proxy_set_header Host ipam.example;' \
            'proxy_pass http://ipam; include /etc/nginx/snippets/own.conf;' 'proxy_pass http://ipam; allow 192.0.2.0/24; deny all;' \
            'if ($http_x_site = b) { proxy_pass http://b; } proxy_pass http://a;'; do
    printf 'server {\n    location /api/ {\n        %s\n    }\n}\n' "$pass" > "$TMP/odd"; cp "$TMP/odd" "$TMP/odd0"
    run "$TMP/odd"; cmp -s "$TMP/odd" "$TMP/odd0" && ok "不動：$pass" || bad "改了看不懂的寫法：$pass"
done
# 兩個 server，其中一個已經有了：只補另一個
{ printf 'server {\n    location /api/v1/system/transfer/import/ { client_max_body_size 1g; proxy_pass http://a; }\n    location /api/ { proxy_pass http://a; }\n}\n'
  printf 'server {\n    location /api/ { proxy_pass http://b; }\n}\n'; } > "$TMP/two"
run "$TMP/two"
[[ "$(grep -c 'location /api/v1/system/transfer/import/' "$TMP/two")" == 2 && "$(grep -c '^            proxy_pass http://b;$' "$TMP/two")" == 1 ]] && ok "另一個 server 已經有，仍補沒有的那個" || { bad "兩個 server 補得不對"; cat "$TMP/two" >&2; }
# 看得出來、但不能自動改的：要算在「還沒有」裡，升級才會提示
missing() { ( set +e; source "$SCRIPT" >/dev/null 2>&1; trap - EXIT; nginx_transfer_import_missing "$1" ) 2>/dev/null; }
odd() { printf '%b' "$2" > "$TMP/odd"; cp "$TMP/odd" "$TMP/odd0"; run "$TMP/odd"; [[ "$(missing "$TMP/odd")" == 1 ]] && { [[ "${3:-same}" != same ]] || cmp -s "$TMP/odd" "$TMP/odd0"; } && ok "$1" || { bad "$1"; cat "$TMP/odd" >&2; }; }
odd "引號寫法：不動並算進未處理" 'server {\n    location "/api/" { proxy_pass http://a; }\n}\n'
odd "匯入的網址另有自己的路徑：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location /api/v1/system/ { proxy_pass http://b; }\n}\n'
odd "正規表示式的路徑包含匯入：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location ~ ^/api/v1/(system|users)/ { proxy_pass http://b; }\n}\n'
odd "沒有寫 api 的正規表示式也接得到匯入：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location ~ /system/transfer/ { proxy_pass http://b; }\n}\n'
odd "版本號用 \\d 的正規表示式：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location ~* ^/API/v\\d+/System/ { proxy_pass http://b; }\n}\n'
odd "awk 看不懂的正規表示式：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location ~ ^/api/(?!v2)v1/ { proxy_pass http://b; }\n}\n'
odd "不分大小寫的正規表示式：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location ~* /System/Transfer/ { proxy_pass http://b; }\n}\n'
odd "修飾符寫在引號裡：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location "~*^/API/v1/System/" { proxy_pass http://b; }\n}\n'
odd "樣式寫在下一行：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location\n      "~*^/API/v1/System/" { proxy_pass http://b; }\n}\n'
odd "修飾符之後換行：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location ~*\n      ^/API/v1/System/ { proxy_pass http://b; }\n}\n'
odd "樣式寫在下一行（CRLF 換行）：不動" 'server {\r\n    location /api/ { proxy_pass http://a; }\r\n    location\r\n      "/api/v1/system/" { proxy_pass http://b; }\r\n}\r\n'
odd "修飾符之後換行（CRLF 換行）：不動" 'server {\r\n    location /api/ { proxy_pass http://a; }\r\n    location ~*\r\n      ^/API/v1/System/ { proxy_pass http://b; }\r\n}\r\n'
odd "修飾符單獨加引號：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location "~*" "^/API/v1/System/" { proxy_pass http://b; }\n}\n'
odd "只有套用的網址另有後端：不動" 'server {\n    location /api/ { proxy_pass http://a; }\n    location = /api/v1/system/transfer/import/apply { proxy_pass http://b; }\n}\n'
odd "標頭寫在 server 層：不動" 'server {\n    proxy_set_header Host ipam.example;\n    location /api/ { proxy_pass http://a; }\n}\n'
odd "只有套用的網址有設定：還是算未處理" 'server {\n    location = /api/v1/system/transfer/import/apply { proxy_pass http://a; }\n    location "/api/" { proxy_pass http://a; }\n}\n'
odd "同一行接著下一個 server：第二個算未處理" 'server {\n    location /api/v1/system/transfer/import/ { proxy_pass http://a; }\n    location /api/ { proxy_pass http://a; }\n} server { location /api/ { proxy_pass http://b; } }\n'
[[ "$(missing "$ROOT/deploy/nginx/jt-ipam.conf")$(missing "$ROOT/deploy/nginx/jt-ipam-external-proxy.conf")" == 00 ]] && ok "範本都算已經有" || bad "範本被當成沒有"
# 整支升級步驟：備份檔名每次不同、不碰管理者自己的 .new／.bak；nginx -t 不過就還原
patch() { ( set +e; source "$SCRIPT" >/dev/null 2>&1; trap - EXIT; rc="$2"; nginx() { :; }; apply_nginx_config() { return "$rc"; }; patch_nginx_transfer_import "$1" ) >/dev/null 2>&1 || true; }
mkdir "$TMP/site.d"; printf 'server {\n    location /api/ { proxy_pass http://b; }\n}\n' > "$TMP/site.d/jt-ipam"; cp "$TMP/site.d/jt-ipam" "$TMP/orig"
echo mine > "$TMP/site.d/jt-ipam.new"; echo mine > "$TMP/site.d/jt-ipam.pre-transfer.bak"
patch "$TMP/site.d/jt-ipam" 1
cmp -s "$TMP/site.d/jt-ipam" "$TMP/orig" && [[ "$(ls "$TMP/site.d" | wc -l)" == 3 ]] && ok "nginx -t 不過：還原，不留下自己的檔案" || { bad "沒有還原或留下檔案"; ls "$TMP/site.d" >&2; }
patch "$TMP/site.d/jt-ipam" 0
grep -q 'transfer/import' "$TMP/site.d/jt-ipam" && cmp -s "$TMP"/site.d/jt-ipam.pre-transfer.?????? "$TMP/orig" && ok "改好，並留下改之前的檔案" || bad "升級步驟沒有改好"
[[ "$(cat "$TMP/site.d/jt-ipam.new" "$TMP/site.d/jt-ipam.pre-transfer.bak")" == $'mine\nmine' ]] && ok "管理者自己的檔案沒有被蓋掉" || bad "蓋掉管理者的檔案"
[[ -z "$(find "$TMP" -maxdepth 1 -name '*.??????' -o -name '*.tmp')" ]] && ok "沒有留下暫存檔" || bad "留下暫存檔"
printf 'server {\n    location / { return 404; }\n}\n' > "$TMP/other"; cp "$TMP/other" "$TMP/other0"
run "$TMP/other"; cmp -s "$TMP/other" "$TMP/other0" && ok "沒有 /api/ 的站台不改" || bad "改到別的站台"
[[ "$(grep -cE '^\s+patch_nginx_transfer_import$' "$SCRIPT")" == 1 ]] && ok "升級時會套用" || bad "升級沒有套用"

if command -v nginx >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1 && command -v curl >/dev/null 2>&1; then
    cat > "$TMP/backend.py" <<'P'
import http.server, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers["Content-Length"]); got = 0
        while got < n: got += len(self.rfile.read(min(65536, n - got)))
        b = f"{got} {self.headers.get('X-Forwarded-Proto')}".encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); open(sys.argv[1], "w").write(str(s.server_port)); s.serve_forever()
P
    python3 "$TMP/backend.py" "$TMP/port" & PIDS+=($!)
    for _ in $(seq 50); do [[ -s "$TMP/port" ]] && break; sleep 0.1; done
    BP="$(cat "$TMP/port")"; NP="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
    mkdir -p "$TMP/ng"; head -c 20000000 /dev/zero > "$TMP/big"
    # 從範本取出這一段與一般 API 那一段，換成自己的埠與暫存目錄
    { [[ $EUID == 0 ]] && echo 'user root root;'; printf 'pid %s/ng/pid;\nerror_log %s/ng/err;\nevents {}\nhttp {\n  access_log off;\n  client_body_temp_path %s/ng/b;\n  proxy_temp_path %s/ng/p;\n  fastcgi_temp_path %s/ng/f;\n  uwsgi_temp_path %s/ng/u;\n  scgi_temp_path %s/ng/s;\n  limit_req_zone $binary_remote_addr zone=login:1m rate=10r/m;\n  limit_req_zone $binary_remote_addr zone=api:1m rate=1200r/m;\n  server {\n    listen 127.0.0.1:%s;\n    client_max_body_size 16m;\n' "$TMP" "$TMP" "$TMP" "$TMP" "$TMP" "$TMP" "$TMP" "$NP"
      awk '/# jt-ipam-transfer-import:/ {on=1} on {print} on && /^    location \/api\/ \{/ {last=1} last && /^    \}/ {exit}' "$ROOT/deploy/nginx/jt-ipam.conf" \
        | sed -e "s#/etc/nginx/snippets/#$ROOT/deploy/nginx/#" -e "s#127.0.0.1:8000#127.0.0.1:$BP#"
      printf '  }\n}\n'; } > "$TMP/ng/conf"
    if nginx -p "$TMP/ng" -c "$TMP/ng/conf" -e "$TMP/ng/err" -g 'daemon off;' 2>"$TMP/ng/out" & then PIDS+=($!); fi
    for _ in $(seq 50); do curl -s -o /dev/null "http://127.0.0.1:$NP/" && break; sleep 0.1; done
    send() { curl -s -w ' %{http_code}' --data-binary "@$TMP/big" "http://127.0.0.1:$NP$1"; }
    r="$(send /api/v1/system/transfer/import/analyze || true)"
    [[ "$r" == "20000000 http 200" ]] && ok "20 MB 的匯入檔送得到後端，代理標頭也在" || { bad "匯入檔沒有送到：$r"; cat "$TMP/ng/out" "$TMP/ng/err" >&2 || true; }
    r="$(send /api/v1/devices/import || true)"
    [[ "$r" == *" 413" ]] && ok "其他網址的上限不變" || bad "其他網址也放寬了：$r"
else
    echo "  (沒有 nginx：略過實際傳送)"
fi

echo "== $PASS passed, $FAIL failed =="
[[ $FAIL -eq 0 ]]
