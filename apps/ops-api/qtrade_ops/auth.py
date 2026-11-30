import base64
import binascii
import json
import re
import subprocess
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from urllib.request import urlopen


@dataclass(frozen=True)
class Identity:
    actor: str
    role: str


class Auth:
    def __init__(self, path: Path) -> None:
        config = json.loads(path.read_bytes())
        self.tokens = config.get("bearer", {})
        self.access = config.get("access")
        if self.access and not re.fullmatch(
            r"https://[a-z0-9][a-z0-9-]*\.cloudflareaccess\.com", self.access["issuer"]
        ):
            raise ValueError("Invalid Cloudflare Access issuer")
        if not self.tokens and not self.access:
            raise ValueError("Configure at least one authentication method")
        for actor, record in self.tokens.items():
            if not actor or len(actor) > 128 or not re.fullmatch(r"[a-f0-9]{64}", record["sha256"]):
                raise ValueError("Invalid bearer actor or token digest")
            _role(record["role"])
        if self.access:
            if not self.access["audience"] or not self.access["subjects"]:
                raise ValueError("Access requires an audience and a subject allowlist")
            for role in self.access["subjects"].values():
                _role(role)
        self._certs: dict[str, str] = {}
        self._expires = 0.0

    def identity(self, authorization: str, assertion: str) -> Identity | None:
        if authorization.startswith("Bearer ") and len(authorization) <= 512:
            digest = sha256(authorization[7:].encode()).hexdigest()
            for actor, record in self.tokens.items():
                if compare_digest(digest, record["sha256"]):
                    return Identity(actor, _role(record["role"]))
        if assertion and self.access and len(assertion) <= 8192:
            try:
                return self._access_identity(assertion)
            except (
                KeyError,
                ValueError,
                TypeError,
                OSError,
                binascii.Error,
                subprocess.SubprocessError,
            ):
                return None
        return None

    def _access_identity(self, token: str) -> Identity | None:
        encoded_header, encoded_claims, encoded_signature = token.split(".")
        header = json.loads(_base64(encoded_header))
        claims = json.loads(_base64(encoded_claims))
        if not isinstance(header, dict) or not isinstance(claims, dict):
            return None
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            return None
        issuer, audience = self.access["issuer"], self.access["audience"]
        expiry, valid_after = claims.get("exp"), claims.get("nbf", 0)
        if (
            claims.get("iss") != issuer
            or not isinstance(claims.get("aud"), list)
            or audience not in claims["aud"]
            or type(expiry) is not int
            or type(valid_after) is not int
            or not valid_after <= time() < expiry
        ):
            return None
        subject = claims.get("sub")
        if not isinstance(subject, str):
            return None
        role = self.access["subjects"].get(subject)
        if role not in ("operator", "auditor"):
            return None
        if time() >= self._expires:
            with urlopen(issuer + "/cdn-cgi/access/certs", timeout=4) as response:
                source = json.loads(response.read(65_536))
            self._certs = {cert["kid"]: cert["cert"] for cert in source["public_certs"]}
            self._expires = time() + 300
        cert = self._certs.get(header["kid"])
        if cert is None:
            return None
        with TemporaryDirectory() as directory:
            root = Path(directory)
            certificate, signature, key = root / "cert.pem", root / "signature", root / "key.pem"
            certificate.write_text(cert)
            signature.write_bytes(_base64(encoded_signature))
            public_key = subprocess.check_output(
                ["openssl", "x509", "-in", str(certificate), "-pubkey", "-noout"],
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            key.write_bytes(public_key)
            verified = (
                subprocess.run(
                    [
                        "openssl",
                        "dgst",
                        "-sha256",
                        "-verify",
                        str(key),
                        "-signature",
                        str(signature),
                    ],
                    input=(encoded_header + "." + encoded_claims).encode(),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                    check=False,
                ).returncode
                == 0
            )
        return Identity(subject, role) if verified else None


def _base64(value: str) -> bytes:
    return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)


def _role(role: str) -> str:
    if role not in ("operator", "auditor"):
        raise ValueError("Invalid operations role")
    return role
