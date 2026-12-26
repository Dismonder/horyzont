# Modele bloków funkcyjnych (W2-M1)

Pliki w `game/assets/blocks/`. Odtworzenie: `blender --background --factory-startup --python tools/art/block_models.py -- --out game/assets/blocks --sources <folder na tekstury CC0>`.

## Pliki i obiekty

| Plik | Obiekty (najwyższy poziom) | Sloty materiałów |
|---|---|---|
| `chest_wood.glb`, `chest_metal.glb`, `bed.glb` | `body` | `blocks` |
| `lamp.glb` | `body`, `glass` | `blocks`, `glass` |
| `door_wood.glb` | `closed_single`, `closed_bottom`, `closed_middle`, `closed_top` i to samo z `open_` | `blocks` |

## Osie

Metry, Y w górę, początek w środku komórki, spód na y = -0,5. **Przód przedmiotu patrzy w +Z** (tył bloku w sensie `BlockOrientation`, bo `Forward` = -Z): zamek i zatrzaski skrzyń, nogi łóżka (wezgłowie jest po stronie -Z). Drzwi zamknięte stoją w środku grubości komórki; otwarte skrzydło leży przy ściance -X, a ościeżnica na +X.

## Co przypisuje gra

Pliki GLB wskazują wspólne tekstury obok siebie (nie są osadzone):

- `blocks_albedo.png`: kolor (sRGB);
- `blocks_normal.png`: normalne OpenGL (+Y), tangenty są w modelu;
- `blocks_orm.png`: R = cień zagłębień, G = szorstkość, B = metaliczność (liniowo).

Slot `glass` (tylko lampa) ma dostać osobny materiał: ten sam kolor z atlasu jako barwa mlecznego szkła, a przy świecącej lampie emisja `#FFD9A0` z danych instancji (decyzja D6). Nie włączaj cienia od klosza, inaczej światło w środku nic nie oświetli.
