# Connectivity Testing Method

## Divide and conquer with ping
Test in steps from the user outward, so each result narrows down where traffic stops:
1. Host to another host in the same VLAN (tests the access switch and the VLAN itself).
2. Host to its own default gateway (tests the path from the VLAN to the router).
3. Host to the gateway of the other VLAN (tests routing on the router).
4. Host to a host in the other VLAN (tests the full round trip).
Run tests from both sides. A reply must come back the same way, so a problem on either
side breaks the round trip.

## Reading results
- `!!!!!` means all replies received (success).
- `.....` means no replies (timeout). This tells you that traffic stopped somewhere,
  not where. Use the step-by-step method above and device diagnostics to find where.

## Limits
A ping cannot see host settings such as a wrong default gateway on a server. If all
network checks pass but pings between VLANs still fail, check the host configuration.
