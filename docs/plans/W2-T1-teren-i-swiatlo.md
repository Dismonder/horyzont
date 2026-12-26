# W2-T1: Teren i światło (etap A grafiki docelowej)

| | |
| --- | --- |
| Decyzja właściciela | 2026-12-26: półfotorealistyczny wygląd jak No Man's Sky, najwyższa jakość i wydajność |
| Prowadzi | Opus 5.6 (plan, przegląd), wykonanie Sonnet 5.6 |
| Zależy od | `main` z K6-30; zmiana wersji silnika nie jest potrzebna |
| Część | [W2](W2-grafika-docelowa.md), etap A, punkty „Teren” i „Światło” |

**Cel:** ziemia pod nogami i widok na horyzont wyglądają jak w nowej grze, a klatka nie kosztuje więcej niż dziś. Zmienia się tylko obraz: wokseli, generatora, zapisu i skrótów pakiet nie dotyka.

## Stan dziś (zmierzony w kodzie)

- `PlanetTerrainMaterial` tworzy z szumu 9 warstw koloru 256×256. Nie ma map normalnych, szorstkości ani wysokości, więc grunt jest gładki i jednolicie matowy.
- `planet_terrain.gdshader` czyta tekstury do 60 razy na piksel: 10 próbek warstw, każda w 3 rzutach i 2 skalach, także dla warstw o wadze 0.
- `PlanetSky` ma cieniowanie otoczenia (SSAO), poświatę i zwykłą mgłę. Nie ma światła odbitego od terenu, mgły z promieniami ani dopasowania ekspozycji.

## Decyzje

- **D1. Warstwy.** Indeksy 0–8 zostają (0–4 leżą w danych wokseli). Dochodzą trzy malowane: ściółka leśna (9), rumosz (10), mokra skała z mchem (11). Wybór z wysokości, nachylenia i szumu, tak jak dziś.
- **D2. Tekstury.** Skany CC0 (ambientCG, Poly Haven), 1024×1024, dwie tablice: kolor z wysokością oraz normalna (dwa kanały), szorstkość i cień zagłębień. Kompresja BC7, mipmapy, filtr anizotropowy. Średni kolor warstwy dopasowany do palety planety, a kolory impostora (`BaseColor`) do średnich nowych tekstur, żeby planeta z orbity i z ziemi miała te same barwy. Razem do 30 MB. Źródła w `docs/art/zasoby-zewnetrzne.md`. Skrypt przygotowania: `tools/art/terrain_textures.py`.
- **D3. Próbkowanie.** Shader liczy najpierw wagi warstw, potem czyta tylko dwie albo trzy najcięższe. Dwa rzuty zamiast trzech (najsilniejsze osie), z własnymi pochodnymi. Próg: najwyżej 24 odczyty na piksel z bliska i 12 z daleka.
- **D4. Mieszanie i detal.** Przejścia według wysokości z tekstury (kamień wystaje z trawy), a nie płynne przenikanie. Powtórzenia łamie losowe przesunięcie i obrót kafli oraz szum w dużej skali. Normalna i szorstkość mają pełny detal z bliska i gasną z odległością, żeby grunt nie migotał.
- **D5. Mokro.** Przy wodzie grunt jest ciemniejszy i gładszy. Śnieg ma drobną normalną i niższą szorstkość.
- **D6. Światło słońca.** Cienie kaskadowe z miękką krawędzią zależną od odległości, bez migotania przy obrocie słońca. Zasięg i rozdzielczość z ustawień jakości.
- **D7. Światło odbite.** Do porównania na prawdziwej karcie: SDFGI, SSIL z jaśniejszym niebem, oba razem. Wybór po obrazie i czasie klatki. Teren jest edytowalny, więc odpada wszystko, co wymaga wypalania.
- **D8. Niebo.** Rozpraszanie Rayleigha i Mie liczone w shaderze nieba zamiast stałych barw, z tym samym słońcem i wysokością nad planetą. Zachód, półmrok i widok z orbity wynikają ze wzoru. Gwiazdy zostają.
- **D9. Mgła.** Mgła wolumetryczna z promieniami, gęstość z promienia planety (własny `FogVolume`), bo wbudowana mgła wysokościowa zakłada płaską ziemię. Z daleka barwa nieba na szczytach.
- **D10. Ekspozycja.** Automatyczna, wolna, z wąskim zakresem, żeby noc została nocą. Odwzorowanie barw AgX zostaje.
- **D11. Ustawienia jakości.** Każdy kosztowny efekt ma przełącznik w `graphics.cfg` (z PR 48): niski (Steam Deck), średni, wysoki, maksymalny.

## Kroki

- [ ] T1. Punkty widokowe: sześć stałych kamer (łąka, las, plaża, klif, śnieg, zachód słońca) i zrzuty stanu obecnego.
- [ ] T2. Tekstury (D1, D2) i skrypt.
- [ ] T3. Shader terenu (D3–D5) z testem: żadna warstwa nie znika, szew bloków bez śladu, kopanie dalej odsłania kamień i ziemię.
- [ ] T4. Słońce, światło odbite, ekspozycja (D6, D7, D10).
- [ ] T5. Niebo i mgła (D8, D9).
- [ ] T6. Zrzuty z tych samych kamer obok starych, film 60 kl./s, czas klatki przed i po na karcie właściciela.
- [ ] T7. Ocena właściciela, dopiero potem scalenie.

## Odbiór

Testy zielone, złote skróty bez zmian, sześć par zrzutów, czas klatki GPU nie dłuższy niż dziś przy ustawieniu wysokim bez D7, akceptacja właściciela.

## Poza pakietem

Roślinność (gęsta trawa, drzewa), woda, chmury i postać: osobne pakiety po akceptacji terenu.
