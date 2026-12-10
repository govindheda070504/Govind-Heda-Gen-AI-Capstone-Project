# Router Subinterface Troubleshooting

## Subinterface basics
A subinterface such as `GigabitEthernet0/0.<n>` is a logical interface on a physical port.
It needs:
- `encapsulation dot1Q <vlan-id>` that matches the VLAN tag sent by the switch.
- An IP address that is the default gateway for that VLAN.
- To be enabled (not `shutdown`).

## Reading `show ip interface brief`
- "administratively down": someone configured `shutdown` on this interface.
- "down/down": a lower layer problem, for example the parent physical interface is down.
- "up/up": the interface is working at layers 1 and 2.

Note: a subinterface can show up/up even when the switch does not send that VLAN
on the trunk. Up/up on the router alone does not prove the VLAN path works end to end.

## Common subinterface faults
- Subinterface is administratively down. Fix: `interface <subif>` then `no shutdown`.
- Wrong VLAN in `encapsulation dot1Q`. Fix: set the encapsulation to the VLAN the hosts use.
- Wrong IP address or mask, so it does not match the hosts' default gateway.
- Missing connected route because the interface is down.

## Verification after a subinterface change
1. `show ip interface brief` shows the subinterface up/up.
2. `show ip route connected` lists the VLAN subnet.
3. Hosts in that VLAN can ping the gateway IP, and hosts in other VLANs can reach them.
