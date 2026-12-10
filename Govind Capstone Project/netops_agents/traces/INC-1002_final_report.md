# Incident Report: INC-1002

**Final status:** RESOLVED (SIMULATED)
**Status reason:** Approved change executed in the simulator and verification passed.

> Simulated training exercise. All changes were applied only to a local JSON simulator.

## Incident summary
INC-1002: Employees in VLAN 10 could not access application servers in VLAN 20 while devices within each VLAN could communicate. The approved change was to enable R1 Gi0/0.20 in the simulator. The change was executed locally in the simulator only, and verification passed. Final status is RESOLVED (SIMULATED).

## Key evidence
- SW1 inventory showed VLAN 10 and VLAN 20 endpoints on SW1 and the SW1 Gi1/0/24 <-> R1 Gi0/0 link (call_mrbgwhMaLmHtjrYw4lwoGKZd)
- SW1 diagnostics showed VLAN 10 and VLAN 20 active, access ports assigned correctly, and trunk Gi1/0/24 up in 802.1Q mode with VLANs 10 and 20 allowed and active (call_liECHVbIfQvc3uJuFHlBLpgb)
- R1 diagnostics showed Gi0/0 up/up, Gi0/0.10 up/up, and Gi0/0.20 administratively down/down with dot1Q 20 and IP 10.20.20.1/24; the routing table only had the connected route for 10.10.10.0/24 via Gi0/0.10 (call_Orwgs2bLpnKlJ3rObCoZlsLU)
- Connectivity from PC1 to APP1 failed with 0/4 replies and 100% loss (call_yu6iIw8ErmUOD7uPsm36m3WP)
- Connectivity from PC1 to 10.20.20.21 failed with 0/4 replies and 100% loss (call_6ZPVxDgfSVhBKODfgvvNilpC)

## Root cause
R1 subinterface Gi0/0.20 was administratively down, which disabled the VLAN 20 gateway for router-on-a-stick inter-VLAN routing.

## Corrective action
Approved CR-INC-1002-001 to issue `interface Gi0/0.20` followed by `no shutdown` on R1, preserving existing settings. The change was executed in the simulator only.

## Action lifecycle
| Stage | Result |
|---|---|
| PROPOSED | YES - CR-INC-1002-001 on R1: `interface Gi0/0.20; no shutdown` |
| APPROVED | APPROVED by auto-approve-test-flag at 2026-12-10T06:30:06.097609+00:00 (hash 65b1f3883bd3...) |
| EXECUTED | EXECUTED (simulator only) |
| VERIFIED | PASSED - all checks passed |

## Verification results
Verification passed. The approved change was confirmed in effect on R1 Gi0/0.20, and all listed ping checks passed, including APP1 to APP2, APP1 to PC1, APP1 to PC2, APP2 to PC1, APP2 to PC2, and PC1 to PC2.

## Next steps
- No further simulator action is indicated by the provided case file.
- Record that the fix was applied and verified in the simulator only.

## Review history
| Attempt | Score | Decision |
|---|---|---|
| 1 | 74 | REJECTED |
| 2 | 95 | APPROVED |
