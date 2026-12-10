# Incident Report: INC-1001-REJECTED

**Final status:** PENDING
**Status reason:** The human rejected the proposed change; nothing was executed.

> Simulated training exercise. All changes were applied only to a local JSON simulator.

## Incident summary
Employees in VLAN 10 could not access application servers in VLAN 20, while devices inside each VLAN could communicate with each other. The proposed change was to add VLAN 20 to SW1 Gi1/0/24’s trunk allow-list, but the human rejected the change and nothing was executed in the simulator. Final status is pending.

## Key evidence
- Device inventory identified SW1 as the switch, R1 as the inter-VLAN router, VLAN 10 hosts on SW1 access ports, VLAN 20 hosts on SW1 access ports, and the SW1 Gi1/0/24 to R1 Gi0/0 link (call_572pIBs1ufNRuHRhuEGmD86S).
- SW1 diagnostics showed VLAN 10 and VLAN 20 active, but trunk Gi1/0/24 toward R1 allowed only VLAN 10 (call_dVnwIUdrO17cpgiwN7eHltiM).
- R1 diagnostics showed Gi0/0.10 and Gi0/0.20 up/up with dot1Q 10 and dot1Q 20, gateway IPs 10.10.10.1/24 and 10.20.20.1/24, and directly connected routes for both subnets (call_brqv4Lxa2TxrWQDETVsbq6Q7).
- PC1 to PC2 ping succeeded with 3/3 replies, confirming same-VLAN VLAN 10 communication worked (call_cQ1mHEyxJP1LvPU9iAIbHqOK).
- PC1 to APP1 ping failed with 0/3 replies, confirming VLAN 10 to VLAN 20 communication was broken (call_dVv6Mb9BVyoUUV90Sz2Lo0Gf).
- Knowledge-base guidance recommended adding a VLAN to the existing trunk allow-list with 'switchport trunk allowed vlan add <vlan-id>' (call_IxUww8nxs4YqQrTXXcgUk5Cl).
- A change request was proposed to add VLAN 20 to SW1 Gi1/0/24 while preserving existing settings, with preview 'switchport trunk allowed vlan add 20' (call_7LYlbae54hgjZaQR3zP1S9X9).

## Root cause
SW1 Gi1/0/24 trunk toward R1 was missing VLAN 20 in its allowed VLAN list, preventing VLAN 20 traffic from reaching the router for inter-VLAN routing.

## Corrective action
Propose adding VLAN 20 to SW1 Gi1/0/24’s trunk allow-list while preserving the existing allowed VLANs using the minimal safe change 'switchport trunk allowed vlan add 20'.

## Action lifecycle
| Stage | Result |
|---|---|
| PROPOSED | YES - CR-INC-1001-REJECTED-001 on SW1: `interface Gi1/0/24; switchport trunk allowed vlan add 20` |
| APPROVED | REJECTED by auto-reject-test-flag at 2026-12-10T06:29:34.111621+00:00 (hash 7e22ce46733b...) |
| EXECUTED | NOT EXECUTED |
| VERIFIED | NOT RUN |

## Verification results
Verification was not run. The approved verification steps were to re-check SW1 Gi1/0/24 trunk diagnostics for VLAN 20, ping from PC1 to APP1, and re-test PC1 to PC2. Final lifecycle shows VERIFIED as NOT RUN.

## Next steps
- No execution occurred because the human rejected the change.
- If retried in a simulator, verify VLAN 20 appears in SW1 Gi1/0/24 trunk allowed VLANs.
- If retried in a simulator, re-test PC1 to APP1 and PC1 to PC2 after the change.

## Review history
| Attempt | Score | Decision |
|---|---|---|
| 1 | 72 | REJECTED |
| 2 | 98 | APPROVED |
