# Incident Report: INC-1001

**Final status:** PENDING
**Status reason:** The human rejected the proposed change; nothing was executed.

> Simulated training exercise. All changes were applied only to a local JSON simulator.

## Incident summary
Employees in VLAN 10 cannot access application servers in VLAN 20. The proposed minimal change was to add VLAN 20 to SW1 Gi1/0/24 using `switchport trunk allowed vlan add 20`, preserving existing trunk settings. The human rejected the change request, so nothing was executed in the simulator and no verification was run.

## Key evidence
- Inventory shows SW1 as the switch, R1 as the inter-VLAN router, VLAN 10 endpoints on SW1 Gi1/0/1-2, VLAN 20 endpoints on SW1 Gi1/0/11-12, and the uplink as SW1 Gi1/0/24 <-> R1 Gi0/0. (call_OjJtktGDfaF4octSm2HsYiGv)
- SW1 has VLAN 10 and VLAN 20 active with access ports assigned correctly, but trunk Gi1/0/24 to R1 is up and only allows VLAN 10; VLAN 20 is not listed as allowed or active on the trunk. (call_JEuzrKEBD61Kw7UInPPQMyI6)
- R1 shows Gi0/0 up/up with subinterfaces Gi0/0.10 and Gi0/0.20 up/up, dot1Q 10 and dot1Q 20, IPs 10.10.10.1/24 and 10.20.20.1/24, and connected routes for both 10.10.10.0/24 and 10.20.20.0/24. (call_SRCVx5Ol195Ji3olLX4JaxiN)
- Connectivity test from PC1 (10.10.10.11) to APP1 (10.20.20.21) sent 3 and received 0, indicating failed inter-VLAN host-to-host reachability. (call_ftrbw9GIk7UxAJYAkfysx79V)
- Connectivity test from PC1 to the VLAN 20 gateway 10.20.20.1 sent 3 and received 3. (call_dKioGzIuJOzoDob4yIFhtQKb)
- Knowledge-base snippet states the safe trunk fix is to add to the existing allowed list using `switchport trunk allowed vlan add <vlan-id>` and warns not to replace the whole list. (call_u22kGGgFsA4tFFbqsCQ24Yq5)

## Root cause
SW1 Gi1/0/24 trunk is missing VLAN 20 in its allowed VLAN list, preventing VLAN 20 frames from reaching R1 for inter-VLAN routing.

## Corrective action
Proposed change request CR-INC-1001-001 to add VLAN 20 to SW1 Gi1/0/24 with `switchport trunk allowed vlan add 20`, preserving the existing allowed VLAN list and native VLAN settings. The human rejected the change, so no simulator execution occurred.

## Action lifecycle
| Stage | Result |
|---|---|
| PROPOSED | YES - CR-INC-1001-001 on SW1: `interface Gi1/0/24; switchport trunk allowed vlan add 20` |
| APPROVED | REJECTED by govind at 2026-12-10T06:45:59.011414+00:00 (hash 36a434ae88fd...) |
| EXECUTED | NOT EXECUTED |
| VERIFIED | NOT RUN |

## Verification results
Not run. Final status indicates the change was rejected and nothing was executed in the simulator.

## Next steps
- Re-submit the minimal change request only if approved by the human.
- If approved later, recheck SW1 Gi1/0/24 trunk allowed VLANs to confirm VLAN 20 is present and VLAN 10 remains allowed.
- If approved later, retest PC1 to APP1 reachability and PC1 to 10.20.20.1.
- If approved later, confirm R1 Gi0/0.20 remains up/up and the connected route for 10.20.20.0/24 remains present.

## Review history
| Attempt | Score | Decision |
|---|---|---|
| 1 | 88 | REJECTED |
| 2 | 95 | APPROVED |
