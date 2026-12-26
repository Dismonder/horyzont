# W2: Docelowa grafika (półfotorealistyczna, jak No Man's Sky)

| | |
| --- | --- |
| Decyzja właściciela | 2026-12-26: maksymalna jakość i wydajność na poziomie nowych gier AAA, FSR 4 i DLSS, Rust i Zig dozwolone; wybór silnika zostawił prowadzącemu |
| Prowadzi | Opus 5.6 (plan, przegląd), wykonanie Sonnet 5.6 |
| Zależy od | Godot 4.8 na `main` (PR 64), K6-30 na `main` |
| Zmienia | `docs/spec/05-tresc-ea.md`, wiersz „Grafika”: koniec z celem „stylizowane low-poly” |

## Decyzja o silniku: Godot zostaje, three.js odpada

| Wymaganie | Godot (własny build, Vulkan) | three.js (przeglądarka) |
| --- | --- | --- |
| FSR 4 | SDK 2.4 (październik 2026) ma FSR 4.1 i generowanie klatek także dla Vulkana ([AMD](https://gpuopen.com/amd-fsr-sdk/)); No Man's Sky 7.15 używa go właśnie na Vulkanie ([opis](https://windowsforum.com/news/no-mans-sky-7-15-adds-native-amd-fsr-4-upscaling-for-vulkan-on-pc.454186/)) | znalezione rozwiązania to odtworzenia FSR 2/3 w shaderach, bez udziału AMD ([upscaler](https://github.com/pmndrs/upscaler)) |
| DLSS, DLAA, generowanie klatek | działa w cudzym buildzie Godota 4.8 na Vulkanie, licencja MIT ([concept-engine](https://github.com/GravyDigital/concept-engine)) | nie znaleziono żadnej integracji |
| DLSS 5 | na razie tylko karty RTX 50; obsługi Vulkana nie potwierdzono ([NVIDIA](https://developer.nvidia.com/blog/whats-new-for-game-developers-dlss-5-with-3d-guided-neural-rendering-nvidia-ace-updates-and-new-rtx-kit-capabilities/)) | nie znaleziono żadnej integracji |
| Rust, Zig, C++ | moduły natywne w procesie gry | tylko WebAssembly w piaskownicy przeglądarki |
| Koszt | istniejąca gra zostaje | ok. 75 tys. linii gry i 68 tys. linii testów od nowa |

Dlaczego dziś gra wygląda jak klocki: 0 plików tekstur, 2 modele, shader terenu bez map normalnych, a oświetlenie pośrednie, mgła wolumetryczna i odbicia ekranowe nigdzie nie są włączone. To brak zasobów i ustawień, a nie granica silnika.

## Etap A: jedno miejsce w docelowej jakości (bramka właściciela)

Jedno miejsce na planecie domowej, które właściciel ocenia po zrzutach i filmie, zanim ruszy reszta.

- Teren: tekstury PBR (kolor, normalne, szorstkość, wysokość) dla trawy, ziemi, piasku, skały, śniegu; mieszanie po wysokości, usuwanie powtórzeń, detal z bliska i z daleka. Tylko licencje pozwalające na publiczne repozytorium (np. CC0), wpis w rejestrze pochodzenia.
- Światło: oświetlenie pośrednie, mgła wolumetryczna z promieniami, odbicia, cienie kontaktowe, ekspozycja. Wybór techniki po pomiarze, bo teren jest edytowalny, a planeta kulista.
- Roślinność: gęsta trawa, drzewa i krzewy z LOD i impostorami, ruch na wietrze.
- Woda: fale, załamanie, piana, głębia.
- Modele: skrzynia drewniana i metalowa, łóżko, drzwi, lampa (świecąca), skały i kryształy.
- Postać: przegląd PR 58.

Odbiór: zrzuty i film 60 kl./s z prawdziwej karty graficznej, porównanie przed i po, czas klatki GPU i CPU, akceptacja właściciela.

## Etap B: technologie AAA

1. Wektory ruchu dla terenu, roślin i budowli. Bez nich każda technika czasowa smuży.
2. FSR 4.1 (Vulkan, SDK 2.4) z powrotem do FSR 3.1 i 2.2 na starszych kartach; na bazie ustawień z PR 48.
3. DLSS Super Resolution i DLAA przez Streamline, potem generowanie klatek obu producentów. DLSS 5 dopiero, gdy NVIDIA potwierdzi Vulkana i będzie karta do testu.
4. Presety jakości: Steam Deck, średni, wysoki, maksymalny.

Bibliotek AMD i NVIDIA nie dodaje się do repozytorium, dopóki nie sprawdzimy ich licencji na rozpowszechnianie.

## Etap C: wydajność

Najpierw pomiar, potem kod natywny. Kandydaci do Rusta albo Ziga: siatki budowli, rozstawianie roślin, próbkowanie generatora. Przepisuje się tylko to, co pomiar wskaże jako wąskie gardło, i tylko przy zachowaniu tych samych wyników (złote skróty z ZASAD, punkt 3).

## Czego ten pakiet nie zmienia

Symulacji, zapisu, protokołu ani generatora `core:planet/1`: wygląd jest tylko po stronie klienta, tak jak w W1.
