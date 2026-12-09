# Generate local secrets without replacing encryption keys already used by stored data.
import argparse
import json
import os
import secrets
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
import base64
import ipaddress

# Certificate names become Subject Alternative Names for local service-to-service TLS.
SERVICES = {
    "apache": ["localhost"], "gateway": ["api-gateway", "localhost"],
    "us06": ["us06-collection", "service", "localhost"],
    "us10": ["us10-catalog", "service", "localhost"],
    "players": ["players", "service", "localhost"],
    "us14": ["us14-encounters", "service", "localhost"],
    "auth": ["auth", "localhost"], "dependency-stub": ["dependencies", "localhost"],
    "mysql-component": ["database"],
    **{name: [name, "database"] for name in ["mysql-us06", "mysql-us10", "mysql-players", "mysql-us14", "mysql-auth"]},
}


def private_bytes(key):
    # Serialize a private key in unencrypted PKCS#8 PEM format for local secret files.
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def key_pair(out, name):
    # Reuse an existing private key so data and tokens are not invalidated unnecessarily.
    private, public = out / (name + "-private.pem"), out / (name + "-public.pem")
    if private.exists():
        key = serialization.load_pem_private_key(private.read_bytes(), password=None)
    else:
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        private.write_bytes(private_bytes(key))
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    return key


def b64(value):
    # Encode JWT segments with URL-safe Base64 and omit padding as required by JWT.
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def generate(out, rotate_tls=False):
    # Create missing credentials and keys; explicit rotation applies only to TLS certificates.
    out.mkdir(parents=True, exist_ok=True)
    # Issue a self-signed certificate for each service name used in its Docker networks.
    for service, names in SERVICES.items():
        directory = out / service
        directory.mkdir(exist_ok=True)
        if rotate_tls or not (directory / "server.crt").is_file():
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])])
            now = datetime.now(timezone.utc)
            certificate = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=365))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names] +
                    [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
                .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                .sign(key, hashes.SHA256()))
            (directory / "server.key").write_bytes(private_bytes(key))
            (directory / "server.crt").write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        # Give each MySQL instance separate application and root credentials.
        if service.startswith("mysql-"):
            for name in ["password", "root-password"]:
                path = directory / name
                if not path.exists():path.write_text(secrets.token_hex(32) + "\n", encoding="ascii", newline="\n")
    # Generate independent at-rest encryption keys for services that own encrypted data.
    for name in ["auth", "players", "us06", "us14"]:
        path = out / (name + "-data-key")
        if not path.exists():path.write_bytes(Fernet.generate_key() + b"\n")
    for name in ["auth-lookup-key", "client-us06", "client-us14", "test-admin-password", "load-password-key"]:
        path = out / name
        if not path.exists():path.write_text(secrets.token_hex(32) + "\n", encoding="ascii", newline="\n")
    # Keep production signing keys separate from the key used by isolated component tests.
    production = key_pair(out, "jwt")
    component = key_pair(out, "component-jwt")
    now = int(time.time())
    # Only isolated component environments use this RSA pair; production rejects its tokens.
    claims = {"iss": "monster-tamers-auth", "aud": "monster-tamers-api", "sub": "component-admin",
              "iat": now, "exp": now + 7200, "roles": ["admin"], "scope": "catalog:read game:play"}
    data = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + b"." + b64(json.dumps(claims).encode())
    signature = component.sign(data, padding.PKCS1v15(), hashes.SHA256())
    (out / "component-token").write_bytes(data + b"." + b64(signature) + b"\n")
    expired = {**claims, "iat": now - 600, "exp": now - 300}
    expired_data = b64(json.dumps({"alg":"RS256","typ":"JWT"}).encode()) + b"." + b64(json.dumps(expired).encode())
    expired_signature = production.sign(expired_data, padding.PKCS1v15(), hashes.SHA256())
    (out / "expired-token").write_bytes(expired_data + b"." + b64(expired_signature) + b"\n")
    (out / "ca-bundle.pem").write_bytes(b"".join((out / name / "server.crt").read_bytes() for name in SERVICES))
    # Local containers run with different UIDs, so mounted secret files need readable permissions.
    # Secrets are excluded from images and Git; protect their host directory with private ACLs.
    for path in out.rglob("*"):
        if path.is_file() and path.name.lower() != "desktop.ini":os.chmod(path, 0o644)
    print("Certificates, encryption keys and credentials ready; existing data keys preserved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "backend" / "secrets")
    parser.add_argument("--seed", type=Path)
    parser.add_argument("--rotate-tls", action="store_true")
    args = parser.parse_args()
    if args.seed and args.seed.is_dir():
        shutil.copytree(args.seed, args.out, dirs_exist_ok=True, ignore=shutil.ignore_patterns("desktop.ini"))
    generate(args.out, args.rotate_tls)
