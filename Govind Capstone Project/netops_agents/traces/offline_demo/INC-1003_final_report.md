# Incident Report: INC-1003

**Final status:** ESCALATED
**Status reason:** The change was executed but verification FAILED; further investigation is needed.

> Simulated training exercise. All changes were applied only to a local JSON simulator.

## Incident summary
Incident INC-1003

## Key evidence
- see report (call_1)

## Root cause
From the researcher report.

## Corrective action
See lifecycle.

## Action lifecycle
| Stage | Result |
|---|---|
| PROPOSED | YES - CR-INC-1003-001 on SW1: `interface Gi1/0/24; switchport trunk allowed vlan add 20` |
| APPROVED | APPROVED by auto-approve-test-flag at 2026-12-10T06:14:47.597122+00:00 (hash c610dc1e2a87...) |
| EXECUTED | EXECUTED (simulator only) |
| VERIFIED | FAILED - failed checks: Ping APP1 -> PC1, Ping APP1 -> PC2, Ping APP2 -> PC1, Ping APP2 -> PC2 |

## Verification results
The change was executed but verification FAILED; further investigation is needed.

## Review history
| Attempt | Score | Decision |
|---|---|---|
| 1 | 60 | REJECTED |
| 2 | 92 | APPROVED |
