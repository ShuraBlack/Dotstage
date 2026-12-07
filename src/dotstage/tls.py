"""HTTPS certificates: Dotstage's own small CA (<data>/tls/ca.crt, install it on your devices to trust
Dotstage) and a server certificate for this Pi's names and addresses, made with the openssl CLI (no
extra Python dependency). The server certificate is renewed when the names/addresses change or it
is about to expire; the CA stays, so devices only install it once."""

from __future__ import annotations

import ipaddress
import logging
import os
import shutil
import socket
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)

CA_DAYS = 3650
SERVER_DAYS = 800  # Apple rejects longer-lived server certificates, even from a CA you installed
RENEW_SECONDS = 30 * 86400


def hosts() -> list[str]:
    """Names and addresses this Pi is reached by: hostname, hostname.local, localhost, its IPs."""
    name = socket.gethostname()
    out = {name, f"{name}.local", "localhost", "127.0.0.1"}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # UDP connect sends nothing; only picks the outgoing address
            out.add(s.getsockname()[0])
    except OSError:
        pass
    try:
        out |= {a[4][0] for a in socket.getaddrinfo(name, None, socket.AF_INET)}
    except OSError:
        pass
    return sorted(out)


def _openssl(*args: str, cwd: Path) -> None:
    exe = shutil.which("openssl")
    if not exe:
        raise RuntimeError("openssl not found (sudo apt install openssl)")
    r = subprocess.run([exe, *args], check=False, cwd=cwd, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(f"openssl {args[0]} failed: {r.stderr.strip()[-300:]}")


def _private(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _expiring(crt: Path, d: Path) -> bool:
    try:
        _openssl("x509", "-checkend", str(RENEW_SECONDS), "-noout", "-in", crt.name, cwd=d)
        return False
    except RuntimeError:
        return True


def san(names: list[str]) -> str:
    def entry(n: str) -> str:
        try:
            ipaddress.ip_address(n)
            return f"IP:{n}"
        except ValueError:
            return f"DNS:{n}"
    return ",".join(entry(n) for n in names)


def ensure(data_dir: Path, names: list[str] | None = None) -> tuple[Path, Path]:
    """(certificate, key) for this Pi, created or renewed as needed."""
    d = data_dir / "tls"
    d.mkdir(parents=True, exist_ok=True)
    names = names or hosts()
    ca_crt, ca_key = d / "ca.crt", d / "ca.key"
    crt, key, names_file = d / "server.crt", d / "server.key", d / "names"
    if not (ca_crt.exists() and ca_key.exists()):
        log.info("creating the Dotstage certificate authority")
        _openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.crt",
                 "-days", str(CA_DAYS), "-subj", f"/CN=Dotstage {socket.gethostname()} CA",
                 "-addext", "basicConstraints=critical,CA:TRUE",
                 "-addext", "keyUsage=critical,keyCertSign,cRLSign", cwd=d)
        _private(ca_key)
        crt.unlink(missing_ok=True)  # signed by the old CA
    stale = (not crt.exists() or not key.exists()
             or (names_file.read_text("utf-8") if names_file.exists() else "") != "\n".join(names)
             or _expiring(crt, d))
    if stale:
        log.info("creating the HTTPS certificate for %s", ", ".join(names))
        (d / "server.ext").write_text(
            f"subjectAltName={san(names)}\nbasicConstraints=CA:FALSE\n"
            "keyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n", "utf-8")
        _openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-keyout", "server.key", "-out", "server.csr",
                 "-subj", f"/CN={socket.gethostname()}", cwd=d)
        _private(key)
        _openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-set_serial",
                 str(int.from_bytes(os.urandom(8), "big")), "-days", str(SERVER_DAYS), "-sha256",
                 "-extfile", "server.ext", "-out", "server.crt", cwd=d)
        names_file.write_text("\n".join(names), "utf-8")
    return crt, key
