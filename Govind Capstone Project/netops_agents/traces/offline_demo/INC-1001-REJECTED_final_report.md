# Incident Report: INC-1001-REJECTED

**Final status:** PENDING
**Status reason:** The human rejected the proposed change; nothing was executed.

> Simulated training exercise. All changes were applied only to a local JSON simulator.

## Incident summary
Incident INC-1001-REJECTED

## Key evidence
- see report (call_1)

## Root cause
From the researcher report.

## Corrective action
See lifecycle.

## Action lifecycle
| Stage | Result |
|---|---|
| PROPOSED | YES - CR-INC-1001-REJECTED-001 on SW1: `interface Gi1/0/24; switchport trunk allowed vlan add 20` |
| APPROVED | REJECTED by auto-reject-test-flag at 2026-12-10T06:14:47.340738+00:00 (hash b1783f97e1be...) |
| EXECUTED | NOT EXECUTED |
| VERIFIED | NOT RUN |

## Verification results
The human rejected the proposed change; nothing was executed.

## Review history
| Attempt | Score | Decision |
|---|---|---|
| 1 | 60 | REJECTED |
| 2 | 92 | APPROVED |
