"""Argument schemas for every tool (Pydantic models).

Every tool call from the LLM is checked against one of these models
BEFORE the tool runs. Unknown devices, interfaces, VLANs or extra fields
are rejected. Validators look up real names in the simulator, which is
passed in through Pydantic's "validation context".

Analogy: a post office clerk who checks the address on every parcel
before it is accepted. A parcel to a street that does not exist is refused.
"""

from __future__ import annotations

import ipaddress
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from src.simulator import SUPPORTED_ACTIONS, NetworkSimulator


def _sim(info: ValidationInfo) -> NetworkSimulator:
    context = info.context or {}
    if "sim" not in context:
        raise ValueError("internal error: validation needs the simulator in context")
    return context["sim"]


class StrictArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetDeviceInventoryArgs(StrictArgs):
    """No arguments needed."""


class GetVlanTrunkDiagnosticsArgs(StrictArgs):
    device: str = Field(description="Name of a switch from the inventory.")

    @field_validator("device")
    @classmethod
    def device_must_be_switch(cls, value: str, info: ValidationInfo) -> str:
        sim = _sim(info)
        if value not in sim.devices:
            raise ValueError(f"unknown device '{value}'. Known devices: {sorted(sim.devices)}")
        if sim.devices[value]["type"] != "switch":
            raise ValueError(f"'{value}' is not a switch. Switches: {sim.switches()}")
        return value


class GetRouterInterfaceDiagnosticsArgs(StrictArgs):
    device: str = Field(description="Name of a router from the inventory.")
    interface: str | None = Field(
        default=None, description="Optional single interface name. Omit to see all interfaces."
    )

    @model_validator(mode="after")
    def check_names(self, info: ValidationInfo) -> "GetRouterInterfaceDiagnosticsArgs":
        sim = _sim(info)
        if self.device not in sim.devices:
            raise ValueError(f"unknown device '{self.device}'. Known devices: {sorted(sim.devices)}")
        if sim.devices[self.device]["type"] != "router":
            raise ValueError(f"'{self.device}' is not a router. Routers: {sim.routers()}")
        if self.interface is not None and self.interface not in sim.devices[self.device]["interfaces"]:
            raise ValueError(
                f"unknown interface '{self.interface}' on {self.device}. "
                f"Known: {sorted(sim.devices[self.device]['interfaces'])}"
            )
        return self


class TestConnectivityArgs(StrictArgs):
    __test__ = False  # tells pytest this is not a test class

    source: str = Field(description="Endpoint name to ping from (see inventory endpoints).")
    destination: str = Field(description="Endpoint name, or an IP address that exists in the network.")
    count: int = Field(default=5, ge=1, le=10, description="Number of ping packets (1-10).")

    @model_validator(mode="after")
    def check_names(self, info: ValidationInfo) -> "TestConnectivityArgs":
        sim = _sim(info)
        if self.source not in sim.endpoints:
            raise ValueError(f"unknown source '{self.source}'. Endpoints: {sorted(sim.endpoints)}")
        if self.destination not in sim.endpoints:
            try:
                ipaddress.ip_address(self.destination)
            except ValueError:
                raise ValueError(
                    f"unknown destination '{self.destination}'. Use an endpoint name or an IP address."
                ) from None
            if self.destination not in sim.known_ips():
                raise ValueError(f"IP '{self.destination}' does not exist in this network.")
        return self


class RetrieveKnowledgeArgs(StrictArgs):
    query: str = Field(min_length=3, max_length=200, description="Keywords to search the troubleshooting docs.")
    top_k: int = Field(default=3, ge=1, le=5, description="How many snippets to return (1-5).")


ChangeAction = Literal[SUPPORTED_ACTIONS]  # type: ignore[valid-type]


class CreateChangeRequestArgs(StrictArgs):
    device: str = Field(description="Device to change (from the inventory).")
    interface: str = Field(description="Interface on that device.")
    action: ChangeAction = Field(description="One of the supported change actions.")
    vlan: int | None = Field(default=None, ge=1, le=4094, description="VLAN ID, if the action needs one.")
    preserve_existing: bool = Field(
        description="True means keep all existing settings (for trunks: add to the list, never replace it)."
    )
    reason: str = Field(min_length=10, max_length=600, description="Why this change fixes the problem.")
    evidence_ids: list[str] = Field(
        min_length=1, description="tool_call_ids of the observations that justify this change."
    )

    @model_validator(mode="after")
    def check_against_network(self, info: ValidationInfo) -> "CreateChangeRequestArgs":
        sim = _sim(info)
        if self.device not in sim.devices:
            raise ValueError(f"unknown device '{self.device}'. Known devices: {sorted(sim.devices)}")
        if self.interface not in sim.devices[self.device]["interfaces"]:
            raise ValueError(
                f"unknown interface '{self.interface}' on {self.device}. "
                f"Known: {sorted(sim.devices[self.device]['interfaces'])}"
            )
        if self.vlan is not None and self.vlan not in sim.known_vlans():
            raise ValueError(f"unknown VLAN {self.vlan}. Known VLANs: {sorted(sim.known_vlans())}")
        known_ids = (info.context or {}).get("known_tool_call_ids", set())
        unknown = [e for e in self.evidence_ids if e not in known_ids]
        if unknown:
            raise ValueError(f"evidence_ids not found in successful tool results: {unknown}")
        # Final check: does the change make sense for the device right now?
        sim.validate_change(self.model_dump())
        return self
