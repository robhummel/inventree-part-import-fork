# Strategy

Goal: import parts from suppliers (DigiKey, Mouser, LCSC, McMaster-Carr and others) into InvenTree from the command
line. This fork exists to add McMaster-Carr.

How this project should end up (**Planned setup**) and what is actually in place today (**Current setup**). When a
planned item is built, move it down to Current setup; the step's detail goes to `DONE.md`. Open work is in
`NEXT-STEPS.md`.

## Planned setup

The goal, by area. Only where it differs from the current setup; each gap names its step.

Nothing differs from today; open work is in `NEXT-STEPS.md`.

## Current setup

### general
- Upstream's importer plus the McMaster-Carr supplier (`inventree_part_import/suppliers/supplier_mcmaster.py`; design in `AGENTS.MD`). The McMaster steps in `TODO.md` are all checked off.
- `scripts/`: helpers such as `pfx_to_pem` for the McMaster certificate.
