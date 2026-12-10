# Inter-VLAN Routing with Router-on-a-Stick

## Concept
Hosts in different VLANs are in different IP subnets. To talk to each other, their
traffic must be routed. In a router-on-a-stick design, one physical router interface
connects to a switch trunk port. The router has one logical subinterface per VLAN.
Each subinterface uses 802.1Q encapsulation with the VLAN number and holds the
default gateway IP address for that VLAN.

## Required pieces for traffic between two VLANs
1. Each host port is an access port in the correct VLAN and is up.
2. Each VLAN exists in the switch VLAN database.
3. The switch port facing the router is a trunk, is up, and carries every VLAN that must be routed.
4. The router physical interface is up (not shut down).
5. For every VLAN, a router subinterface exists, is up, uses `encapsulation dot1Q <vlan-id>`
   with the matching VLAN, and has the gateway IP address for that subnet.
6. Hosts use the router subinterface IP as their default gateway.
7. The router routing table shows a connected route for each VLAN subnet.

## Symptom patterns
- Hosts in the same VLAN can reach each other, but not other VLANs: the problem is
  usually between the switch and the router (trunk or router subinterface), or a gateway problem.
- Only one VLAN cannot reach anything outside itself: check the parts of the path that are
  specific to that VLAN (its trunk membership, its subinterface, its gateway).
- No VLAN can reach another VLAN: check the trunk link and the router physical interface.

## Useful commands (Cisco IOS)
- Switch: `show vlan brief`, `show interfaces trunk`, `show interfaces status`
- Router: `show ip interface brief`, `show interfaces <subif>`, `show ip route connected`
