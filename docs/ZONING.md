# Zoning

`town_plan(..., zoning=True)` assigns every building a zone and picks its GUID
from that zone. `map_design` enables zoning by default; direct `town_plan` calls
keep the old behaviour unless requested.

## Zones

| Zone | Placement | Asset terms |
|---|---|---|
| commercial | within 32% of town radius, plus explicit shop lots | `shop` |
| residential | 32–68% of radius | `house` |
| industrial | outer ring (non-military theme) | `industry` |
| military | outer ring when the brief theme is `military` | `military` |

Each object carries `zone`; the plan reports `stats.zones` counts. The theme
dictionary in `design.py` supplies house/shop/industry/military search terms.
Fallback GUIDs are distinct per zone so zoning is testable without the game
asset index.

## Test

`test_synthetic_town_zoning` checks commercial and residential buildings, at
least two zones, and distinct GUIDs. Existing town tests remain unchanged when
`zoning=False`.

## Limits

- This is a radial grammar, not a full parcel/block generator.
- No setbacks, street frontage rules, height limits or zone transitions.
- The zone only changes the building asset; lamps, trees, roads and fences are
  shared.
