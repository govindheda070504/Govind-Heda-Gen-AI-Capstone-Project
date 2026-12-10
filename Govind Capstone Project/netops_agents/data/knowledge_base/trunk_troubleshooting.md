# Switch Trunk Troubleshooting

## What a trunk does
A trunk carries frames from many VLANs over one link. Each frame gets an 802.1Q tag
with its VLAN number. The trunk has an "allowed VLAN list". Frames for a VLAN that is
not in that list are dropped at the trunk, even if the VLAN exists on the switch.

## Reading `show interfaces trunk`
- "Vlans allowed on trunk": the configured allowed list.
- "Vlans allowed and active in management domain": allowed VLANs that also exist on the switch.
- A VLAN that has access ports on the switch but is missing from these lists cannot
  leave the switch through that trunk.

## Common trunk faults
- VLAN missing from the allowed list (often after someone typed the command without `add`).
- Trunk port shut down, or the far end is shut down.
- Native VLAN mismatch between the two ends.
- The VLAN does not exist in the VLAN database.

## Safe fix for a missing VLAN on a trunk
Always ADD to the existing list. Do not replace it.
- Safe: `switchport trunk allowed vlan add <vlan-id>`
- Dangerous: `switchport trunk allowed vlan <vlan-id>` (this REPLACES the whole list and
  removes every other VLAN, causing a bigger outage).

## Verification after a trunk change
1. `show interfaces trunk` shows the VLAN in allowed and active lists.
2. Existing VLANs are still present in the allowed list.
3. Hosts in each VLAN can ping their default gateway.
4. Hosts in different VLANs can ping each other.
