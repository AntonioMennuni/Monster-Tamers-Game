# Smoke-test a TLS endpoint with trusted, untrusted, and mismatched identities.
import argparse
import socket
import ssl
from urllib.error import URLError
from urllib.request import urlopen
from urllib.parse import urlparse


def https_target(url):
    # Require HTTPS URLs and reject local files or other schemes as invalid input.
    # Reject non-HTTPS targets and URLs that could smuggle credentials.
    target = urlparse(url)
    if target.scheme != "https" or not target.hostname or target.username or target.password:
        raise ValueError("Expected an HTTPS URL without credentials")
    return url


def verification_failure(url, context):
    # A failed TLS validation is the expected result for an untrusted identity.
    try:
        with urlopen(https_target(url), context=context, timeout=5):  # nosec B310
            pass
    except URLError as exc:
        reason = exc.reason
        if isinstance(reason, ssl.SSLCertVerificationError):
            # Certificate validation, rather than a network error, is the expected rejection.
            return
        raise RuntimeError(f"Expected a certificate verification error, got: {reason}") from exc
    raise RuntimeError("Connection unexpectedly succeeded without trusting the certificate")


def main():
    # Check success for the trusted CA, then rejection of an unknown CA and wrong hostname.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="HTTPS URL of the endpoint, for example https://localhost:8000/health")
    parser.add_argument("--ca", required=True, help="PEM bundle containing trusted self-signed certificates")
    args = parser.parse_args()
    target = urlparse(args.url)
    if target.scheme != "https" or not target.hostname:
        parser.error("url must be an HTTPS URL")

    trusted = ssl.create_default_context(cafile=args.ca)
    # First confirm the endpoint succeeds when its CA and hostname are trusted.
    with urlopen(https_target(args.url), context=trusted, timeout=5) as response:  # nosec B310
        if response.status < 200 or response.status >= 300:
            raise RuntimeError(f"Trusted TLS request returned HTTP {response.status}")
    print("PASS: trusted certificate and hostname accepted")

    untrusted = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    verification_failure(args.url, untrusted)
    print("PASS: untrusted certificate rejected")

    mismatch_context = ssl.create_default_context(cafile=args.ca)
    # Connect to the requested host but deliberately authenticate it under a different name.
    port = target.port or 443
    address = "127.0.0.1" if target.hostname in ("localhost", "127.0.0.1") else target.hostname
    try:
        raw = socket.create_connection((address, port), timeout=5)
        with raw:
            mismatch_context.wrap_socket(raw, server_hostname="wrong-name.invalid")
    except ssl.SSLCertVerificationError:
        print("PASS: hostname mismatch rejected")
    else:
        raise RuntimeError("Connection unexpectedly accepted a mismatched hostname")


if __name__ == "__main__":
    main()
