"""轉送節點測試共用：憑證、登記好而且能啟用的節點。"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

URL = "https://relay.example.net:8443"


def make_cert(name: str = "relay.example.net", *, days: int = 60, self_signed: bool = False) -> tuple[str, str]:
    """(憑證 PEM, 私鑰 PEM)。"""
    key = ec.generate_private_key(ec.SECP256R1())
    ca = key if self_signed else ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    issuer = subject if self_signed else x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test CA")])
    now = dt.datetime.now(dt.UTC)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=90))
            .not_valid_after(now + dt.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
            .sign(ca, hashes.SHA256()))
    return (cert.public_bytes(serialization.Encoding.PEM).decode(),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()).decode())


def status(cert_pem: str, *, rdp: bool = True, gateway: bool = True) -> dict[str, Any]:
    """節點回報的狀況。"""
    return {"components": {"guacd": {"protocols": {"rdp": rdp, "vnc": True}, "version": "1.6.1"},
                           "gateway": {"ok": gateway, "version": "3.1.0"}},
            "cert_pem": cert_pem, "system": {"hostname": "relay1", "cpus": 4, "cpu_percent": 12.5, "memory_percent": 20}}


class NodeClient:
    """扮演一個節點：登記、回報。"""

    def __init__(self, client: Any, node: dict[str, Any], key: str) -> None:
        self.client, self.id, self.key = client, node["id"], key
        self.headers = {"X-Relay-Key": key, "X-Agent-Tls": "pinned"}

    async def beat(self, sessions: list[tuple[str, str]] = (), **extra: Any):  # type: ignore[assignment,no-untyped-def]
        return await self.report([{"id": i, "state": s} for i, s in sessions], **extra)

    async def report(self, sessions: list[dict[str, Any]], **extra: Any):  # type: ignore[no-untyped-def]
        """beat 的完整形式：Sunshine 的連線另外帶 stream 與 stats"""
        return await self.client.post("/api/v1/relay-node/beat", headers=self.headers, json={
            "version": "1.0.0", "protocol": 1, "sessions": sessions, **extra})

    async def redeem(self, kind: str, ticket: str, **kw: Any):  # type: ignore[no-untyped-def]
        return await self.client.post("/api/v1/relay-node/redeem", headers=self.headers, json={
            "kind": kind, "ticket": ticket, "client_ip": "198.51.100.77", **kw})


async def register(client: Any, admin: dict[str, str], *, cert: str | None = None, **node: Any) -> NodeClient:
    """新增並登記一個節點，回報一次狀況（還沒啟用）。"""
    r = await client.post("/api/v1/relay-nodes", headers=admin, json={
        "name": f"relay-{uuid.uuid4().hex[:6]}", "public_url": URL, **node})
    assert r.status_code == 201, r.text
    made = r.json()
    r = await client.post("/api/v1/relay-node/enroll", json={
        "code": made["enroll_code"], "version": "1.0.0", "protocol": 1, "hostname": "relay1"})
    assert r.status_code == 200, r.text
    nc = NodeClient(client, made, r.json()["key"])
    assert (await nc.beat(status=status(cert or make_cert()[0]))).status_code == 200
    return nc


async def pass_test(client: Any, admin: dict[str, str], nc: NodeClient) -> Any:
    """走一次管理員瀏覽器的測試。"""
    t = (await client.post(f"/api/v1/relay-nodes/{nc.id}/test", headers=admin)).json()
    answer = (await nc.redeem("check", t["ticket"])).json()["answer"]
    return await client.post(f"/api/v1/relay-nodes/{nc.id}/test/result", headers=admin, json={"answer": answer})


async def ready(client: Any, admin: dict[str, str], **node: Any) -> NodeClient:
    """可以處理連線的節點。"""
    nc = await register(client, admin, **node)
    assert (await pass_test(client, admin, nc)).status_code == 200
    r = await client.patch(f"/api/v1/relay-nodes/{nc.id}", headers=admin, json={"enabled": True})
    assert r.status_code == 200 and r.json()["enabled"], r.text
    return nc
