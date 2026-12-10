# Incident Report: INC-2002

**Final status:** RESOLVED (SIMULATED)
**Status reason:** Approved change executed in the simulator and verification passed.

> Simulated training exercise. All changes were applied only to a local JSON simulator.

## Incident summary
INC-2002: PC1 could not reach APP1 because R1 Gi0/0.20 was administratively down, preventing VLAN 20 inter-VLAN routing. The approved minimal change was executed in the simulator only, and verification passed.

## Key evidence
- PC1 is 10.10.10.11/24 on SW1 Gi1/0/1 in VLAN 10; APP1 is 10.20.20.21/24 on SW1 Gi1/0/11 in VLAN 20; SW1 Gi1/0/24 connects to R1 Gi0/0. (call_PeonQu3nabTpPtYjsDqLoBjY)
- SW1 VLAN 10 and VLAN 20 are active; the access ports are up; the SW1-to-R1 trunk Gi1/0/24 is up in 802.1Q mode and allows VLANs 10 and 20. (call_DvaJPFn2OcgSbtfSZNGYjdw6)
- R1 Gi0/0.20 was administratively down while configured with dot1Q 20 and IP 10.20.20.1/24; the routing table only showed 10.10.10.0/24 as directly connected. (call_MFAwj4mWgxLN7HtiTvst8Emi)
- A connectivity test from PC1 to APP1 sent 3 packets and received 0, resulting in 100% loss and a FAILED result. (call_Bhn3vRtfoxSjrzvjjp0co88l)
- Knowledge-base guidance stated that an administratively down router subinterface should be brought up with 'no shutdown' and that router-on-a-stick subinterfaces must be enabled to carry the VLAN gateway IP. (call_IDhnZQxvTbsiGlAivbpiHaMk)

## Root cause
R1 Gi0/0.20 was administratively down, which removed VLAN 20 routing and blocked PC1-to-APP1 connectivity.

## Corrective action
Approve and apply the minimal change to R1 Gi0/0.20 only: `no shutdown`, preserving the existing encapsulation dot1Q 20 and IP 10.20.20.1/24.

## Action lifecycle
| Stage | Result |
|---|---|
| PROPOSED | YES - CR-INC-2002-001 on R1: `interface Gi0/0.20; no shutdown` |
| APPROVED | APPROVED by govind at 2026-12-10T08:19:02.867490+00:00 (hash 37054cf63203...) |
| EXECUTED | EXECUTED (simulator only) |
| VERIFIED | PASSED - all checks passed |

## Verification results
Verified in the simulator after execution. R1 Gi0/0.20 was brought up (shutdown changed from true to false) with the same encapsulation and IP settings. Verification checks passed, including the approved change in effect and successful ping tests between APP1 and PC1, as well as other listed end-to-end pings.

## Next steps
- No further corrective action is indicated in the case file.
- Keep the simulator-only change record associated with CR-INC-2002-001.

## Review history
| Attempt | Score | Decision |
|---|---|---|
| 1 | 88 | REJECTED |
| 2 | 96 | APPROVED |
