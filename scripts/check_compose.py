"""Validate exposure and image invariants on rendered Compose JSON."""

import argparse
import json
import re
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("environment", choices=["research", "ops"])
environment = parser.parse_args().environment

try:
    config = json.load(sys.stdin)
except json.JSONDecodeError as error:
    sys.exit(f"Could not read rendered Compose configuration: {error}")

services = config["services"]
errors = []

expected = {"research-api", "research-web", "research-worker"} if environment == "research" else {"ops-web", "ops-api", "paper-runner"}
if set(services) != expected:
    errors.append(f"{environment}: expected services {sorted(expected)}")

for name, service in services.items():
    if service.get("env_file"):
        errors.append(f"{name}: use explicit service-local configuration")
    if environment == "research":
        if any(port.get("host_ip") != "127.0.0.1" for port in service.get("ports", [])):
            errors.append(f"{name}: research ports must bind to the loopback address")
        expected_mounts = (
            {("volume", "research-data", "/data")}
            if name in {"research-api", "research-worker"} else set()
        )
        mounts = {
            (mount.get("type"), mount.get("source"), mount.get("target"))
            for mount in service.get("volumes", [])
        }
        if mounts != expected_mounts or service.get("volumes_from"):
            errors.append(f"{name}: mount only its designated research volume")
        if name == "research-worker":
            if service.get("network_mode") != "none" or service.get("ports"):
                errors.append("research-worker: run without a network or published ports")
            if service.get("depends_on", {}).get("research-api", {}).get("condition") != "service_healthy":
                errors.append("research-worker: wait for the research API migration")
        continue

    if service.get("ports") or "build" in service:
        errors.append(f"{name}: ops services must use prebuilt images without host ports")
    if not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", service.get("image", "")):
        errors.append(f"{name}: ops services must pin a SHA-256 image digest")
    if not service.get("read_only") or not service.get("healthcheck") or not service.get("mem_limit"):
        errors.append(f"{name}: ops web requires a read-only filesystem, healthcheck and RAM limit")

if environment == "ops":
    networks = config["networks"]
    if not networks.get("ingress", {}).get("external") or not networks.get("backend", {}).get("internal"):
        errors.append("operations ingress must be external and the API link internal")
    expected_networks = {
        "ops-web": {"ingress", "backend"},
        "ops-api": {"backend", "auth-egress"},
        "paper-runner": {"feed-egress"},
    }
    expected_mounts = {
        "ops-web": set(),
        "ops-api": {("volume", "ops-data", "/data")},
        "paper-runner": {("volume", "ops-data", "/data"), ("volume", "paper-data", "/paper")},
    }
    for name in services:
        service = services[name]
        if set(service.get("networks", {})) != expected_networks.get(name):
            errors.append(f"{name}: attach only to the authorized networks")
        mounts = {
            (mount.get("type"), mount.get("source"), mount.get("target"))
            for mount in service.get("volumes", [])
        }
        if mounts != expected_mounts.get(name) or service.get("volumes_from"):
            errors.append(f"{name}: use only the designated state volumes")
        if service.get("privileged") or "ALL" not in service.get("cap_drop", []):
            errors.append(f"{name}: require an unprivileged runtime without capabilities")

if errors:
    sys.exit("\n".join(errors))

print(f"{environment}: Compose guardrails passed")
