"""Local network simulator.

This is a pretend network stored in a JSON file. Nothing here talks to a
real device. Read functions never write to the file. The only function
that writes is `apply_change`, and it refuses to run without a matching
human approval.

Analogy: the JSON file is a dollhouse model of the office network. Tools
look at the dollhouse; only the approved "change executor" may move a piece.
"""

from __future__ import annotations

import copy
import hashlib
import ipaddress
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Actions the simulator knows how to perform. Anything else is refused.
SUPPORTED_ACTIONS = (
    "add_trunk_allowed_vlan",
    "no_shutdown_interface",
    "set_subinterface_encapsulation",
)


class SimulatorError(ValueError):
    """Raised when a request does not make sense for the simulated network."""


def change_hash(change: dict[str, Any]) -> str:
    """Fingerprint of an exact change request.

    Any edit to the change (even one character) gives a different hash,
    so an approval for one change can never be reused for another.
    """
    canonical = json.dumps(change, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class NetworkSimulator:
    def __init__(self, path: Path):
        self.path = Path(path)
        with open(self.path, "r", encoding="utf-8") as handle:
            self.data: dict[str, Any] = json.load(handle)

    # ------------------------------------------------------------------ lookups
    @property
    def devices(self) -> dict[str, Any]:
        return self.data["devices"]

    @property
    def endpoints(self) -> dict[str, Any]:
        return self.data["endpoints"]

    def device(self, name: str) -> dict[str, Any]:
        if name not in self.devices:
            raise SimulatorError(f"Unknown device '{name}'. Known: {sorted(self.devices)}")
        return self.devices[name]

    def interface(self, device: str, name: str) -> dict[str, Any]:
        interfaces = self.device(device)["interfaces"]
        if name not in interfaces:
            raise SimulatorError(
                f"Unknown interface '{name}' on {device}. Known: {sorted(interfaces)}"
            )
        return interfaces[name]

    def known_vlans(self) -> set[int]:
        """Every VLAN ID that exists in any switch VLAN database."""
        vlans: set[int] = set()
        for dev in self.devices.values():
            vlans.update(int(v) for v in dev.get("vlans", {}))
        return vlans

    def switches(self) -> list[str]:
        return [n for n, d in self.devices.items() if d["type"] == "switch"]

    def routers(self) -> list[str]:
        return [n for n, d in self.devices.items() if d["type"] == "router"]

    def known_ips(self) -> dict[str, str]:
        """Map of IP address -> owner name (endpoints and router interfaces)."""
        ips: dict[str, str] = {}
        for name, ep in self.endpoints.items():
            ips[ep["ip"].split("/")[0]] = name
        for router in self.routers():
            for ifname, iface in self.device(router)["interfaces"].items():
                if iface.get("ip"):
                    ips[iface["ip"].split("/")[0]] = f"{router} {ifname}"
        return ips

    # --------------------------------------------------------- interface status
    def interface_status(self, device: str, name: str) -> str:
        iface = self.interface(device, name)
        if not self.device(device).get("reachable", True):
            return "unknown"
        if iface.get("shutdown"):
            return "administratively down"
        parent = iface.get("parent")
        if parent and self.interface(device, parent).get("shutdown"):
            return "down"
        if not iface.get("parent") and self._peer_is_down(device, name):
            return "down"
        return "up"

    def _peer_is_down(self, device: str, name: str) -> bool:
        for link in self.data.get("links", []):
            for side, other in (("a", "b"), ("b", "a")):
                if link[side]["device"] == device and link[side]["interface"] == name:
                    peer = link[other]
                    return bool(self.interface(peer["device"], peer["interface"]).get("shutdown"))
        return False

    def _link_peer(self, device: str, interface: str) -> tuple[str, str] | None:
        for link in self.data.get("links", []):
            for side, other in (("a", "b"), ("b", "a")):
                if link[side]["device"] == device and link[side]["interface"] == interface:
                    return link[other]["device"], link[other]["interface"]
        return None

    # ----------------------------------------------------------- read "commands"
    def inventory(self) -> dict[str, Any]:
        devices = [
            {
                "name": name,
                "type": d["type"],
                "model": d["model"],
                "role": d.get("role", ""),
                "mgmt_ip": d["mgmt_ip"],
                "reachable": d.get("reachable", True),
            }
            for name, d in self.devices.items()
        ]
        endpoints = [
            {
                "name": name,
                "ip": ep["ip"],
                "vlan": ep["vlan"],
                "connected_to": f"{ep['switch']} {ep['port']}",
            }
            for name, ep in self.endpoints.items()
        ]
        links = [
            f"{l['a']['device']} {l['a']['interface']} <-> {l['b']['device']} {l['b']['interface']}"
            for l in self.data.get("links", [])
        ]
        return {"devices": devices, "endpoints": endpoints, "links": links}

    def vlan_trunk_diagnostics(self, device: str) -> dict[str, Any]:
        dev = self.device(device)
        if dev["type"] != "switch":
            raise SimulatorError(f"{device} is a {dev['type']}, not a switch.")
        vlan_db = {int(v): info for v, info in dev.get("vlans", {}).items()}
        vlans = []
        for vid in sorted(vlan_db):
            ports = [
                n
                for n, i in dev["interfaces"].items()
                if i.get("mode") == "access" and i.get("access_vlan") == vid
            ]
            vlans.append({"vlan": vid, "name": vlan_db[vid]["name"], "status": "active", "access_ports": ports})
        trunks = []
        for name, iface in dev["interfaces"].items():
            if iface.get("mode") != "trunk":
                continue
            allowed = sorted(iface.get("allowed_vlans", []))
            trunks.append(
                {
                    "interface": name,
                    "description": iface.get("description", ""),
                    "status": self.interface_status(device, name),
                    "mode": "on (802.1Q)",
                    "native_vlan": iface.get("native_vlan", 1),
                    "vlans_allowed_on_trunk": allowed,
                    "vlans_allowed_and_active": [v for v in allowed if v in vlan_db],
                }
            )
        access_ports = [
            {
                "interface": n,
                "vlan": i["access_vlan"],
                "status": self.interface_status(device, n),
                "description": i.get("description", ""),
            }
            for n, i in dev["interfaces"].items()
            if i.get("mode") == "access"
        ]
        return {"device": device, "vlans": vlans, "trunks": trunks, "access_ports": access_ports}

    def router_diagnostics(self, device: str, interface: str | None = None) -> dict[str, Any]:
        dev = self.device(device)
        if dev["type"] != "router":
            raise SimulatorError(f"{device} is a {dev['type']}, not a router.")
        names = [interface] if interface else list(dev["interfaces"])
        rows = []
        for name in names:
            iface = self.interface(device, name)
            status = self.interface_status(device, name)
            rows.append(
                {
                    "interface": name,
                    "status": status,
                    "protocol": "up" if status == "up" else "down",
                    "encapsulation": (
                        f"dot1Q {iface['encapsulation_vlan']}" if "encapsulation_vlan" in iface else None
                    ),
                    "ip_address": iface.get("ip"),
                    "description": iface.get("description", ""),
                }
            )
        routes = []
        for name, iface in dev["interfaces"].items():
            if iface.get("ip") and self.interface_status(device, name) == "up":
                net = ipaddress.ip_interface(iface["ip"]).network
                routes.append({"code": "C", "network": str(net), "via": f"directly connected, {name}"})
        return {"device": device, "interfaces": rows, "routing_table": routes}

    # ------------------------------------------------------------- connectivity
    def _endpoint_l2_ok(self, ep: dict[str, Any]) -> bool:
        """Is the endpoint's own switch port up and in its VLAN?"""
        if not self.device(ep["switch"]).get("reachable", True):
            return False
        port = self.interface(ep["switch"], ep["port"])
        return (
            self.interface_status(ep["switch"], ep["port"]) == "up"
            and port.get("access_vlan") == ep["vlan"]
            and str(ep["vlan"]) in self.device(ep["switch"]).get("vlans", {})
        )

    def _router_interface_for_vlan(self, switch: str, vlan: int) -> tuple[str, str] | None:
        """Follow trunks from the switch and find a router subinterface that
        receives frames for this VLAN. Returns (router, subinterface) or None."""
        sw = self.device(switch)
        for name, iface in sw["interfaces"].items():
            if iface.get("mode") != "trunk" or self.interface_status(switch, name) != "up":
                continue
            if vlan not in iface.get("allowed_vlans", []):
                continue
            peer = self._link_peer(switch, name)
            if not peer:
                continue
            router, parent = peer
            if self.device(router)["type"] != "router":
                continue
            for sub_name, sub in self.device(router)["interfaces"].items():
                if (
                    sub.get("parent") == parent
                    and sub.get("encapsulation_vlan") == vlan
                    and self.interface_status(router, sub_name) == "up"
                ):
                    return router, sub_name
        return None

    def _reaches_gateway(self, ep: dict[str, Any]) -> tuple[str, str] | None:
        """Can this endpoint reach the router interface that owns its gateway IP?"""
        if not self._endpoint_l2_ok(ep):
            return None
        found = self._router_interface_for_vlan(ep["switch"], ep["vlan"])
        if not found:
            return None
        router, sub = found
        sub_ip = self.interface(router, sub).get("ip", "").split("/")[0]
        if sub_ip != ep["gateway"]:
            return None
        return found

    def _same_subnet(self, ip_a: str, ip_b_with_mask: str) -> bool:
        return ipaddress.ip_address(ip_a) in ipaddress.ip_interface(ip_b_with_mask).network

    def _ping_ok(self, source: str, destination: str) -> bool:
        src = self.endpoints[source]
        if destination in self.endpoints:
            dst = self.endpoints[destination]
            dst_ip = dst["ip"].split("/")[0]
            if self._same_subnet(dst_ip, src["ip"]):
                # Same VLAN: frames stay inside the switch.
                return (
                    src["vlan"] == dst["vlan"]
                    and src["switch"] == dst["switch"]
                    and self._endpoint_l2_ok(src)
                    and self._endpoint_l2_ok(dst)
                )
            # Different subnet: both sides need a working path to their gateway,
            # because the request and the reply both travel through the router.
            src_gw = self._reaches_gateway(src)
            dst_gw = self._reaches_gateway(dst)
            return bool(src_gw and dst_gw and src_gw[0] == dst_gw[0])

        # Destination is an IP address owned by a router interface.
        owner = self.known_ips().get(destination)
        if owner is None or owner in self.endpoints:
            return False
        router, ifname = owner.split(" ", 1)
        if self.interface_status(router, ifname) != "up":
            return False
        if self._same_subnet(destination, src["ip"]):
            found = self._router_interface_for_vlan(src["switch"], src["vlan"])
            return self._endpoint_l2_ok(src) and found == (router, ifname)
        gw = self._reaches_gateway(src)
        return bool(gw and gw[0] == router)

    def ping(self, source: str, destination: str, count: int = 5) -> dict[str, Any]:
        """Simulated ping, computed fresh from the current network state."""
        if source not in self.endpoints:
            raise SimulatorError(f"Unknown source endpoint '{source}'. Known: {sorted(self.endpoints)}")
        if destination in self.endpoints:
            dst_ip = self.endpoints[destination]["ip"].split("/")[0]
        elif destination in self.known_ips():
            dst_ip = destination
        else:
            raise SimulatorError(
                f"Unknown destination '{destination}'. Use an endpoint name or a known IP."
            )
        ok = self._ping_ok(source, destination)
        received = count if ok else 0
        return {
            "source": source,
            "source_ip": self.endpoints[source]["ip"].split("/")[0],
            "destination": destination,
            "destination_ip": dst_ip,
            "sent": count,
            "received": received,
            "loss_percent": 0 if ok else 100,
            "output": ("!" * count) if ok else ("." * count),
            "result": "SUCCESS" if ok else "FAILED",
        }

    # ----------------------------------------------------------------- changes
    def validate_change(self, change: dict[str, Any]) -> None:
        """Check a change makes sense for the current network. Raises on problems."""
        action = change.get("action")
        if action not in SUPPORTED_ACTIONS:
            raise SimulatorError(f"Unsupported action '{action}'. Allowed: {list(SUPPORTED_ACTIONS)}")
        device, interface, vlan = change["device"], change["interface"], change.get("vlan")
        dev = self.device(device)
        iface = self.interface(device, interface)
        if vlan is not None and vlan not in self.known_vlans():
            raise SimulatorError(f"VLAN {vlan} does not exist. Known VLANs: {sorted(self.known_vlans())}")

        if action == "add_trunk_allowed_vlan":
            if dev["type"] != "switch" or iface.get("mode") != "trunk":
                raise SimulatorError(f"{device} {interface} is not a switch trunk port.")
            if vlan is None:
                raise SimulatorError("add_trunk_allowed_vlan needs a 'vlan'.")
            if not change.get("preserve_existing", False):
                raise SimulatorError(
                    "Refusing: changing a trunk allowed list without preserve_existing=true "
                    "would REPLACE the list and could cut off VLANs that work today."
                )
            if vlan in iface.get("allowed_vlans", []):
                raise SimulatorError(f"VLAN {vlan} is already allowed on {device} {interface}.")
        elif action == "no_shutdown_interface":
            if not iface.get("shutdown"):
                raise SimulatorError(f"{device} {interface} is not shut down; nothing to change.")
        elif action == "set_subinterface_encapsulation":
            if dev["type"] != "router" or not iface.get("parent"):
                raise SimulatorError(f"{device} {interface} is not a router subinterface.")
            if vlan is None:
                raise SimulatorError("set_subinterface_encapsulation needs a 'vlan'.")
            if iface.get("encapsulation_vlan") == vlan:
                raise SimulatorError(f"{device} {interface} already uses dot1Q {vlan}.")

    def already_applied(self, idempotency_key: str) -> bool:
        return any(c["idempotency_key"] == idempotency_key for c in self.data.get("applied_changes", []))

    def apply_change(self, change: dict[str, Any], approval: dict[str, Any] | None) -> dict[str, Any]:
        """Apply ONE approved change to the simulator file.

        Safety checks (all must pass, otherwise nothing is written):
        1. There is an approval with status APPROVED.
        2. The approval hash equals the hash of this exact change.
        3. This change was not applied before (idempotency key).
        4. The change is valid for the current network.
        """
        expected = change_hash(change)
        if not approval or approval.get("status") != "APPROVED":
            raise SimulatorError("Refusing: change has no human approval.")
        if approval.get("hash") != expected:
            raise SimulatorError("Refusing: approval hash does not match this exact change.")
        if self.already_applied(expected):
            raise SimulatorError("Refusing: this change was already applied (duplicate).")
        self.validate_change(change)

        iface = self.interface(change["device"], change["interface"])
        before = copy.deepcopy(iface)
        action = change["action"]
        if action == "add_trunk_allowed_vlan":
            iface["allowed_vlans"] = sorted(set(iface.get("allowed_vlans", [])) | {change["vlan"]})
        elif action == "no_shutdown_interface":
            iface["shutdown"] = False
        elif action == "set_subinterface_encapsulation":
            iface["encapsulation_vlan"] = change["vlan"]
        after = copy.deepcopy(iface)

        record = {
            "idempotency_key": expected,
            "change_request_id": change.get("change_request_id"),
            "device": change["device"],
            "interface": change["interface"],
            "action": action,
            "vlan": change.get("vlan"),
            "approved_by": approval.get("approved_by"),
            "applied_at": datetime.now(timezone.utc).isoformat(),
            "before": before,
            "after": after,
        }
        self.data.setdefault("applied_changes", []).append(record)
        self._save()
        return record

    def _save(self) -> None:
        """Write atomically: write to a temp file, then rename over the original."""
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, indent=2)
            handle.write("\n")
        os.replace(tmp, self.path)


def cli_preview(change: dict[str, Any]) -> list[str]:
    """Show the human what the change would look like as Cisco IOS commands."""
    action, intf, vlan = change.get("action"), change.get("interface"), change.get("vlan")
    if action == "add_trunk_allowed_vlan":
        return [f"interface {intf}", f" switchport trunk allowed vlan add {vlan}"]
    if action == "no_shutdown_interface":
        return [f"interface {intf}", " no shutdown"]
    if action == "set_subinterface_encapsulation":
        return [f"interface {intf}", f" encapsulation dot1Q {vlan}"]
    return ["<unsupported action>"]
