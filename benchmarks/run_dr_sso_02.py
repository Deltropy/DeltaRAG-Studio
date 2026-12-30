"""Disposable Keycloak protocol rehearsal. Not a Studio deployment or an enforcement test."""

import argparse
import json
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import tempfile
import time
from contextlib import contextmanager
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx

from deltarag import workspace_oidc as oidc

CLIENT = "studio-lab"
CALLBACK = "https://studio.example.test/api/v1/auth/sso/callback"


class LoginForm(HTMLParser):
    action = ""

    def handle_starttag(self, tag, attrs):
        if tag == "form" and dict(attrs).get("id") == "kc-form-login":
            self.action = dict(attrs)["action"]


@contextmanager
def local_idp(home, root, secret, password):
    # Never start, configure or import into an existing realm.
    lab = root / "keycloak"
    for name in ("bin", "lib", "conf", "providers", "themes"):
        shutil.copytree(home / name, lab / name)
    realm = {
        "realm": "lab",
        "enabled": True,
        "clients": [
            {
                "clientId": CLIENT,
                "secret": secret,
                "publicClient": False,
                "redirectUris": [CALLBACK],
                "standardFlowEnabled": True,
                "directAccessGrantsEnabled": False,
                "attributes": {"pkce.code.challenge.method": "S256"},
            }
        ],
        "users": [
            {
                "username": "tester",
                "enabled": True,
                "emailVerified": True,
                "email": "tester@example.test",
                "firstName": "Test",
                "lastName": "User",
                "credentials": [{"type": "password", "value": password, "temporary": False}],
            }
        ],
    }
    data = lab / "data/import"
    data.mkdir(parents=True)
    (data / "lab-realm.json").write_text(json.dumps(realm), encoding="utf-8")
    cert, key = root / "cert.pem", root / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        stderr=subprocess.DEVNULL,
        timeout=20,
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"https://127.0.0.1:{port}"
    issuer = base + "/realms/lab"
    env = {k: os.environ[k] for k in ("JAVA_HOME", "PATH") if k in os.environ}
    env["HOME"] = str(root)
    with subprocess.Popen(
        [
            str(lab / "bin/kc.sh"),
            "start-dev",
            "--import-realm",
            "--http-host=127.0.0.1",
            "--http-enabled=false",
            "--hostname=" + base,
            f"--https-port={port}",
            f"--https-certificate-file={cert}",
            f"--https-certificate-key-file={key}",
            "--cache=local",
        ],
        env=env,
        cwd=lab,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    ) as server:
        try:
            with httpx.Client(
                verify=ssl.create_default_context(cafile=str(cert)),
                trust_env=False,
                follow_redirects=False,
                timeout=10,
            ) as client:
                for _ in range(120):
                    if server.poll() is not None:
                        raise RuntimeError("Keycloak stopped during startup")
                    try:
                        ready = client.get(issuer + "/.well-known/openid-configuration")
                        if ready.status_code == 200:
                            yield client, issuer, ready.json()
                            return
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.5)
                raise TimeoutError("Keycloak startup")
        finally:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()


def exercise(client, issuer, metadata, secret, password):
    if metadata["issuer"] != issuer:
        raise ValueError("issuer mismatch")
    provider = oidc.Provider(
        issuer,
        metadata["authorization_endpoint"],
        metadata["token_endpoint"],
        metadata["jwks_uri"],
        "client_secret_basic",
    )
    origin = issuer.split("/realms/")[0] + "/"
    if not all(
        url.startswith(origin) for url in (provider.authorize, provider.token, provider.jwks)
    ):
        raise ValueError("non-local endpoint")
    state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
    url = oidc.authorize_url(
        provider,
        client_id=CLIENT,
        redirect_uri=CALLBACK,
        state=state,
        nonce=nonce,
        verifier=verifier,
        prompt_login=True,
    )
    form = LoginForm()
    form.feed(client.get(url).text)
    if not form.action.startswith(origin):
        raise ValueError("expected a local login form")
    login = client.post(form.action, data={"username": "tester", "password": password})
    redirect = login.headers.get("location", "")
    params = parse_qs(urlsplit(redirect).query)
    if not redirect.startswith(CALLBACK + "?") or params.get("state") != [state]:
        raise ValueError("callback or state mismatch")
    # Inspect the redirect; the example callback is never contacted.
    response = client.post(
        provider.token,
        auth=(CLIENT, secret),
        data={
            "grant_type": "authorization_code",
            "code": params["code"][0],
            "redirect_uri": CALLBACK,
            "code_verifier": verifier,
        },
    )
    token = response.raise_for_status().json()["id_token"]
    keys = client.get(provider.jwks).raise_for_status().json()
    oidc._claims(token, keys, issuer=issuer, client_id=CLIENT, nonce=nonce)
    try:
        oidc._claims(token, keys, issuer=issuer, client_id=CLIENT, nonce=nonce + "x")
    except oidc.OIDCError:
        return
    raise AssertionError("mismatched nonce accepted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keycloak", type=Path, help="clean extracted Keycloak distribution")
    args = parser.parse_args()
    secret, password = (secrets.token_urlsafe(32) for _ in range(2))
    with (
        tempfile.TemporaryDirectory() as tmp,
        local_idp(args.keycloak, Path(tmp), secret, password) as connection,
    ):
        exercise(*connection, secret, password)
    print("Keycloak: HTTPS, S256, code exchange, RS256, nonce mismatch rejection OK")
