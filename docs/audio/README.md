# Dźwięk

Pierwszy zestaw dźwięków. Pliki leżą w `game/assets/audio/`, pochodzenie każdego w `game/assets/provenance.json`. Kod gry jeszcze ich nie odtwarza.

**Stan:** wszystkie pliki przeszły pomiary (format, true peak, głośność, cisza na brzegach, składowa stała, przesterowania, szew pętli) i niezależny, ślepy odsłuch modelu z dwoma celowo zepsutymi plikami dla kontroli. Człowiek jeszcze ich nie oceniał.

## Kierunek

Spokojna eksploracja i zdziwienie światem: ciepło, miękko, czysto, lekko magicznie, ale z prawdziwych materiałów. Bez głosów i wokalu. Muzyka ma wspólną paletę (pady, filcowe pianino, szklane pałki), tonację D lidyjską, ok. 72 BPM i motyw D, A, Gis, E.

## Pliki

| Katalog | Nazwy | Format |
|---|---|---|
| `ambience/` | `wind_light`, `wind_strong`, `forest_day`, `night`, `cave`, `orbit_quiet`, `ship_interior` | stereo OGG, pętla 20 s |
| `effects/` | `footstep_{stone,dirt,sand,wood,metal}_01..06`, `jump_`, `land_soft_`, `land_hard_01..03` | mono WAV |
| `effects/` | `dig_`, `fill_01..04`, `place_`, `remove_{stone,wood,metal}_01..03` | mono WAV |
| `effects/` | `hit_{wood,stone,crystal}_01..04`, `hit_bush_01..03`, `tree_fall`, `rock_break`, `crystal_break` | mono WAV (`tree_fall` OGG) |
| `effects/` | `chest_{wood,metal}_{open,close}`, `door_{open,close}`, `lamp_{on,off}`, `bed_use` | mono WAV |
| `effects/` | `engine_idle_loop`, `engine_thrust_loop`, `pulse_loop`, `pulse_start`, `touchdown`, `takeoff` | mono OGG (pętle po 6 s) |
| `interface/` | `hover`, `click`, `back`, `denied`, `inventory_open`, `inventory_close`, `inventory_full`, `notification`, `item_pickup_01..03` | stereo OGG |
| `music/` | `menu_theme`, `explore_day`, `explore_night`, `space_drift` (pętle po 48 s), `discovery_sting` | stereo OGG |

Efekty pozycyjne są mono, żeby Godot poprawnie ustawiał je w 3D. Stereo w tle i muzyce znosi sumowanie do mono.

## Głośność

True peak każdego pliku: najwyżej -1 dBTP. Dla pętli i muzyki LUFS to wartość zintegrowana; dla krótkich dźwięków to najgłośniejsze okno 400 ms (zintegrowana zależy tam od długości ogona).

| Rodzaj | Cel (LUFS) |
|---|---|
| muzyka | -18 |
| tło | -26 |
| kroki | -24 |
| skok, miękkie lądowanie | -24, -23 |
| interfejs (`hover` -28, `item_pickup` -22) | ok. -22 |
| pętle statku | -22 |
| narzędzie, bloki, uderzenia, mechanizmy | -21 do -18 |
| rozpad, upadek drzewa, twarde lądowanie | -19 do -17 |

Bardzo krótkie dźwięki mogą wyjść cichsze od celu, bo limit true peak ma pierwszeństwo.

## Szyny (spec 06)

`Master` -> `Music`, `Effects`, `Ambience`, `Interface`. Katalog pliku wskazuje szynę. Suwaki ustawiają głośność szyn, nie plików.

## Wyzwalacze

| Dźwięk | Kiedy | Miejsce w kodzie |
|---|---|---|
| `footstep_*` | krok w `Walking` i `Sprinting`, materiał spod stóp | `CharacterVisual`, `MovementMode`, `TerrainMaterials` |
| `jump_*`, `land_*` | wejście w `Jumping`; koniec `Falling` (twarde od dużej prędkości) | `PlayerBody`, `MovementMode` |
| `dig_*`, `fill_*` | przyjęte kopanie lub dosypanie | `ToolNode.DigAccepted`, `ToolNode.IntentAnswered` |
| `place_*`, `remove_*` | przyjęte postawienie lub zdjęcie bloku, wg materiału | `ToolNode.IntentAnswered`, `blocks.json` |
| `hit_*`, `tree_fall`, `rock_break`, `crystal_break` | zbieranie | pakiet K6-31 (jeszcze nie na `main`) |
| `chest_*`, `lamp_*`, `bed_use` | użycie bloku | pakiet K6-30 (jeszcze nie na `main`) |
| `door_*` | otwarcie i zamknięcie drzwi | `BlockFunctionKind.Door` |
| `engine_idle_loop`, `engine_thrust_loop` | włączony silnik; ciąg | `ShipFlightModel` |
| `pulse_start`, `pulse_loop` | włączenie i lot impulsowy | `ShipButtons.PulseDrive` |
| `takeoff`, `touchdown` | oderwanie od ziemi i przyziemienie | `ShipFlightModel` |
| `hover`, `click`, `back`, `denied` | przyciski menu; odmowa akcji | `MainMenu`, `PauseMenu`, `SlotView.HoverChanged` i `Clicked` |
| `inventory_open`, `inventory_close` | panel ekwipunku | `InventoryNode.OpenChanged` |
| `item_pickup_*`, `inventory_full` | zebrany przedmiot; brak miejsca | `PickupToasts` |
| `notification` | komunikat, błąd | `ErrorDialog` |
| `wind_*`, `forest_day`, `night`, `cave` | pora dnia, biom, wysokość, jaskinia | `PlanetSky`, `PlanetAtmosphere` |
| `orbit_quiet`, `ship_interior` | poza atmosferą; w kabinie | `FlightHud` (wysokość), statek |
| `menu_theme`; `explore_day`, `explore_night`; `space_drift` | menu; na planecie wg pory dnia; w kosmosie | `MainMenu`, `PlanetSky` |
| `discovery_sting` | pierwsze wejście na planetę | spec, `PlanetVisitOp` (jeszcze brak) |
