# Incident Report: INC-1003

**Final status:** ESCALATED
**Status reason:** The change was executed but verification FAILED; further investigation is needed.

> Simulated training exercise. All changes were applied only to a local JSON simulator.

## Incident summary
INC-1003: Employees in VLAN 10 could not access application servers in VLAN 20. The proposed change was to add VLAN 20 to SW1 Gi1/0/24’s allowed VLAN list while preserving the existing trunk configuration. The change was approved, executed in the simulator only, and verified with mixed results; the final status is ESCALATED because verification failed.

## Key evidence
- SW1 Gi1/0/24 trunk was up with native VLAN 1 and allowed only VLAN 10; VLAN 20 was not in the allowed VLAN list. (call_HGXX0lofm7GpeYKVByjcBAEi)
- R1 Gi0/0 was up/up, and subinterfaces Gi0/0.10 and Gi0/0.20 were up/up with connected routes for 10.10.10.0/24 and 10.20.20.0/24. (call_eYnRwFvitPBjU8ko6Dg5zIaU)
- A change request was proposed to add VLAN 20 to SW1 Gi1/0/24 using `switchport trunk allowed vlan add 20`. (call_OiOPZwrdtrqOKfK2PzlqkALh)
- The simulator applied the change on SW1 Gi1/0/24, changing allowed VLANs from [10] to [10, 20]. (execution_result)
- Verification failed on end-to-end traffic checks: APP1 -> PC1, APP1 -> PC2, APP2 -> PC1, and APP2 -> PC2 all failed. (verification_result)

## Root cause
SW1 Gi1/0/24 was missing VLAN 20 from its trunk allowed VLAN list, which prevented VLAN 20 traffic from reaching R1 for inter-VLAN routing.

## Corrective action
Add VLAN 20 to the allowed VLAN list on SW1 Gi1/0/24 while preserving the existing trunk configuration.

## Action lifecycle
| Stage | Result |
|---|---|
| PROPOSED | YES - CR-INC-1003-001 on SW1: `interface Gi1/0/24; switchport trunk allowed vlan add 20` |
| APPROVED | APPROVED by auto-approve-test-flag at 2026-12-10T06:30:52.911687+00:00 (hash 944ada52b3ee...) |
| EXECUTED | EXECUTED (simulator only) |
| VERIFIED | FAILED - failed checks: Ping APP1 -> PC1, Ping APP1 -> PC2, Ping APP2 -> PC1, Ping APP2 -> PC2 |

## Verification results
The approved change was in effect on SW1 Gi1/0/24 and VLAN 10 remained allowed. APP1 -> APP2 and PC1 -> PC2 passed, but APP1 -> PC1, APP1 -> PC2, APP2 -> PC1, and APP2 -> PC2 failed. Overall verification failed.

## Next steps
- Investigate why VLAN 20 traffic still failed after the trunk change.
- Recheck the inter-VLAN path between VLAN 10 and VLAN 20 in the simulator.
- Retest end-to-end connectivity after further investigation.

## Review history
| Attempt | Score | Decision |
|---|---|---|
| 1 | 78 | REJECTED |
| 2 | 92 | REJECTED |
| 3 | 92 | APPROVED |
