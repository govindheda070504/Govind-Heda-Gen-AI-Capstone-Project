# Safe Network Change Practices

## Before the change
- Collect evidence first. Every conclusion must point to a real command output.
- Change only one thing at a time, and the smallest thing that fixes the problem.
- Write down the exact device, interface, and command, plus why it is needed.
- Make sure the change keeps everything that works today working (no collateral damage).
- Get human approval for the exact change. If the change is edited, approval is needed again.

## During the change
- Apply exactly what was approved, nothing more.
- Never apply the same change twice.

## After the change
- Re-run the same diagnostics that showed the problem.
- Test the user-facing symptom (for example, ping between the affected VLANs).
- Test that previously working traffic still works.
- If verification fails, do not declare the incident resolved. Escalate with the evidence.

## Rollback
Keep the "before" configuration so the change can be reversed if verification fails.
