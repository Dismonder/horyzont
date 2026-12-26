# W2-M1: Modele bloków funkcyjnych (skrzynie, łóżko, drzwi, lampa)

| | |
| --- | --- |
| Decyzja właściciela | 2026-12-26: „scal, potem modele”: K6-30 wszedł z tymczasowymi kostkami, prawdziwe modele zaraz po nim |
| Prowadzi | Opus 5.6 (plan, przegląd), wykonanie Sonnet 5.6 |
| Zależy od | K6-30 na `main` |
| Część | W2 „Docelowa grafika”, etap A, punkt „Modele” |

**Cel:** `core:chest_wood`, `core:chest_metal`, `core:bed`, `core:wood_door` i `core:lamp` wyglądają jak przedmioty z półfotorealistycznej gry (poziom No Man's Sky), a nie jak kostki. Zmienia się tylko obraz: kolizja, promień celownika, zapis, protokół i skróty zostają bez zmian.

## Decyzje

- **D1. Styl.** Jedna rodzina przedmiotów osadnika: naturalne deski ze słojami, malowany i obtarty metal, śruby, okucia, zaokrąglone krawędzie łapiące światło, tkanina ze szwami. Zużycie na krawędziach i brud w zagłębieniach, bez przesady. Bez napisów i znaków firmowych.
- **D2. Wymiary.** Model mieści się w swojej komórce 1 m (bryła kolizji się nie zmienia), stoi na jej dnie i wypełnia ją na tyle, żeby gracz nie stał w powietrzu: skrzynie co najmniej 0,94 m wysokości i szerokości, łóżko do 0,5 m (leżysko; zagłówek może być wyższy, do 0,8 m), lampa jest latarnią wypełniającą komórkę klatką z metalu z mlecznym szkłem w środku.
- **D3. Drzwi.** Zamknięte: ościeżnica wypełnia grubość ściany, skrzydło jest cofnięte od obu lic nie więcej niż o 0,15 m, bo kolizja zamkniętych drzwi to pełna komórka. Otwarte: skrzydło leży w bryle `DoorPanel` (0,1 m przy ścianie −X). Drzwi ustawione jedne na drugich (ten sam typ, orientacja i stan) wyglądają jak jedne: cztery odmiany części (pojedyncza, dół, środek, góra) wybiera się z sąsiadów w komórkach nad i pod.
- **D4. Dane.** Wpis bloku w `blocks.json` dostaje opcjonalne pole `model` (nazwa w `game/assets/blocks/`). Bez pola blok wygląda jak dotąd. Pole czyta tylko klient; nie trafia do rejestru świata ani do protokołu.
- **D5. Rysowanie.** `ChunkMesher` dla bloku z modelem nie wydaje ścian ani kształtu do siatki obrazu (sąsiednie ściany przestają być ukryte), kolizję wydaje jak dziś, a do wyniku dopisuje listę modeli: typ, odmiana, komórka, orientacja, stan. `ConstructChunkNode` rysuje je przez `MultiMeshInstance3D`, po jednym na parę model i część w kawałku. Duch stawiania zostaje jak dziś (`BlockGhostPreview` nie korzysta z siatki bloku).
- **D6. Lampa.** Świecące szkło sterowane daną instancji (stan bloku), w kolorze światła z `blocks.json`. Zgaszona wygląda jak mleczne szkło.
- **D7. Zasoby.** Modele powstają skryptem `tools/art/block_models.py` (Blender, tak jak `planet_flora.py`), żeby dało się je odtworzyć. Wspólny zestaw tekstur 2048×2048: kolor, normalne, szorstkość z metalicznością i cieniem zagłębień. Tekstury źródłowe tylko CC0; źródło, autor i licencja w `docs/art/zasoby-zewnetrzne.md`. Razem do 12 MB.
- **D8. Budżet.** Do 6 tys. trójkątów na model, poziomy szczegółowości z importu Godota. 200 modeli w jednym widoku nie dodaje więcej niż jednego wywołania rysowania na model, część i kawałek.

## Kroki

- [ ] M1. Testy (czerwone): lista modeli z meshera, brak ścian modelu w siatce obrazu, ściany sąsiadów widoczne, kolizja bez zmian co do bajtu, odmiany drzwi (1, 2, 3 bloki, inna orientacja obok), błędne pole `model`.
- [ ] M2. Kod D4–D6 bez pól `model` w `blocks.json` (gra wygląda jak dotąd); zielone testy.
- [ ] M3. Obraz wzorcowy dla każdego przedmiotu, potem modele i tekstury (D1–D3, D7); rendery z Blendera ocenione krytycznie, poprawki.
- [ ] M4. Import, materiały, lampa (D6), pola `model` w `blocks.json`.
- [ ] M5. Zrzuty z gry w dzień i w nocy obok starych, w `docs/reports/w2-m1/`.
- [ ] M6. Ocena właściciela na zrzutach, dopiero potem scalenie.

## Odbiór

Pełne `dotnet build` i `dotnet test`, testy silnika zielone na GitHubie, złote skróty i korpus bez zmian, zrzuty z M5, akceptacja właściciela.

## Czego pakiet nie zmienia

- Rozmiaru łóżka (jedna komórka). Łóżko na dwie komórki to zmiana zasad gry, osobna decyzja.
- Kolizji zamkniętych drzwi (pełna komórka). Cieńsza kolizja to zmiana Core.
- Ikon na pasku, animacji otwierania, bloków statku i zwykłych ścian.
