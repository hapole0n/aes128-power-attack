[English](README.md) | **Polski**

![Okno ze śladami mocy rdzenia AES i 16 bajtów klucza, które po kolei robią się złote](docs/assets/banner.gif)

[![CI](https://github.com/hapole0n/aes128-power-attack/actions/workflows/ci.yml/badge.svg)](https://github.com/hapole0n/aes128-power-attack/actions/workflows/ci.yml)
[![Licencja: MIT](https://img.shields.io/badge/licencja-MIT-000080)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-008080)](pyproject.toml)
[![Verilog, Artix-7](https://img.shields.io/badge/Verilog-Artix--7-d02020)](rtl)

AES-128 to szyfr, który chroni Wi-Fi, dyski i strony internetowe, i nikt nie zna praktycznego sposobu na złamanie go samą
matematyką. Układ, który go liczy, pobiera jednak prąd, a pobór zależy od danych. To repozytorium zawiera
rdzeń AES w Verilogu. Po zasymulowaniu przełączeń w jego przewodach **500 szyfrowań bez szumu wystarcza, żeby odczytać cały
128-bitowy klucz**. Drugi rdzeń, z maskowaniem, ukrywa dane: ten sam atak na 523 635 szyfrowaniach nie znajduje jego klucza.

To projekt ze studiów na symulowanym układzie i z moimi własnymi kluczami. Nie mierzyłem ani nie atakowałem żadnego
prawdziwego urządzenia.

![Trzy rdzenie i ta sama liczba śladów: najpierw złote są bajty rdzenia bez ochrony, potem rdzenia z maską bez rejestrów, a rdzeń DOM nie oddaje klucza](docs/assets/race.gif)

## Wyniki

| | Bez ochrony | Maska bez rejestrów | Maska z rejestrami (DOM) |
|---|---|---|---|
| Najlepszy atak pierwszego rzędu bez szumu, ślady na cały klucz | **500** | **4000** | **nieznaleziony przy 523 635** |
| Test wycieku, same przerzutniki, maks. \|t\| | 402 | 2,1 | 3,1 |
| Test wycieku, wszystkie przewody z hazardami, maks. \|t\| | 565 | 156 | 3,1 |
| To samo dla stałego i losowego klucza | 367 | 109 | 3,5 |
| LUT / przerzutniki w Artix-7 (Yosys) | 1364 / 271 | 5442 / 527 | 5323 / 2696 |
| Takty zegara na blok | 11 | 11 | 91 |
| Świeże bity losowe na takt | 0 | 360 | 160 |

Wartość |t| powyżej 4,5 oznacza, że pobór mocy zależy od danych. W teście użyłem 102 400 śladów na kolumnę, a w dłuższym
przebiegu rdzenia DOM 1 048 576, gdzie największa wartość wyniosła 3,3. Pierwszy wiersz podaje liczbę śladów, od
której co najmniej 90 % ataków znajduje wszystkie 16 bajtów: na 100 niezależnych zestawach dla pierwszego rdzenia i na 30
dla drugiego.

**500 czy 600 śladów:** bez szumu rdzeń bez ochrony oddaje wszystkie 16 bajtów klucza po 500 śladach, a przy szumie
2 przełączeń po 600, i ten drugi wynik, 600 symulowanych śladów, podaję na moim profilu i stronie.

Wszystkie trzy rdzenie dają poprawny szyfrogram dla 286 wektorów z FIPS-197 i NIST AESAVS, w Icarus Verilog i w Verilatorze.

## Jak klucz wydostaje się z układu

![256 hipotez dla jednego bajtu klucza, w ostatniej rundzie rośnie ta poprawna, a obok pojawia się 16 bajtów klucza](docs/assets/attack.gif)

Przewód w układzie zużywa energię, kiedy zmienia się z 0 na 1 albo z 1 na 0. Prąd pokazuje więc, ile bitów się zmieniło,
choć nie mówi które. To wystarcza:

1. W ostatnim takcie AES 128-bitowy rejestr stanu przechodzi ze starej wartości do szyfrogramu, a szyfrogram atakujący
   widzi.
2. Między jednym bajtem starej wartości a szyfrogramem jest jedna tablica (S-box) i **jeden bajt klucza ostatniej rundy**.
   Bajt ma tylko 256 wartości, więc sprawdzam wszystkie.
3. Dla każdej hipotezy obliczam stary bajt w każdym szyfrowaniu i liczę bity, które musiały się zmienić. Dostaję 256
   przewidywań poboru mocy.
4. Poprawna hipoteza zgadza się ze zmierzonym poborem, a błędne nie. Na filmie to złota linia. Korelacja jest mała, 0,26,
   bo w tej samej chwili zmienia się 15 innych bajtów, ale utrzymuje się, kiedy pozostałe maleją.
5. Z resztą bajtów jest tak samo, więc zamiast 2^128 kluczy sprawdzam 16 * 256 hipotez. Harmonogram klucza AES da się
   policzyć wstecz i z klucza ostatniej rundy wychodzi klucz główny.

Ta metoda nazywa się CPA (correlation power analysis). Starsza DPA porównuje średnie i korzysta z jednego bitu zamiast z
ośmiu, dlatego potrzebuje dużo więcej śladów:

![Skuteczność CPA i DPA w zależności od liczby śladów dla czterech poziomów szumu](docs/assets/success.png)

| Szum, odchylenie standardowe w przełączeniach | 0 | 2 | 4 | 8 |
|---|---|---|---|---|
| CPA, ślady dla 90 % | 500 | 600 | 1000 | 1500 |
| DPA, ślady dla 90 % | 12 500 | 12 500 | 20 000 | ponad 20 000 |

Te liczby dotyczą najlepszego momentu, czyli zbocza zegara, na którym przełączają się tylko przerzutniki. Jeśli atakujący
przeszukuje wszystkie 84 próbki, potrzebuje bez szumu 750 śladów. Film powyżej to jeden taki atak, z szumem 2.

## Maska poprawna na papierze, a klucz i tak wychodzi

Zwykła ochrona dzieli każdy bajt `x` na dwa udziały: losowe `b` oraz `a = x ^ b`. Każdy udział osobno jest losowy. Rdzeń
liczy na udziałach i nigdy nie wystawia `x` na przewód. Mój pierwszy rdzeń z maską robi to poprawnie, jego rejestry
przechodzą test wycieku, a opisany wyżej atak nie znajduje żadnego bajtu w 245 760 śladach. Klucz da się jednak odczytać, a
powód widać tutaj:

![Jeden S-box w zwolnionym tempie: bez rejestrów przełączenia zależą od tajnego bajtu, z rejestrami nie](docs/assets/ripple.gif)

Film pokazuje wszystkie przewody jednego S-boxa, jedna klatka to jedno opóźnienie bramki. Wejścia bramki nie zmieniają się
równocześnie, więc jej wyjście może się przełączyć kilka razy, zanim się ustali. Te dodatkowe zmiany to **hazardy**
(glitches). Ich liczba zależy od obu udziałów naraz, a więc od tajnej wartości. Na dole są średnie po wszystkich maskach dla
dwóch tajnych bajtów: po lewej linie rozchodzą się nawet o 19 przełączeń, po prawej leżą na sobie.

Do ataku biorę drugi symulowany układ ze znanym mi kluczem, raz mierzę średni pobór dla każdej z 256 wartości bajtu (65 536
śladów) i wstawiam tę tabelę zamiast przewidywania z punktu 3.

![Po lewej przewody, które w jednym takcie zmieniają się do czterech razy, po prawej średnia aktywność dla każdego tajnego bajtu](docs/assets/glitch.png)

## Rdzeń odporny na ten sam atak

![Jedna runda rdzenia z maskowaniem i jeden układ mnożący z rejestrami](docs/assets/masked_round.png)

W maskowaniu DOM (domain oriented masking) udziały spotykają się tylko w układach mnożących. Każdy mieszany iloczyn dostaje
świeży bit losowy i czeka w rejestrze, aż się ustali. Rejestr zmienia się raz na takt, więc hazard przez niego nie
przechodzi. S-box liczę w wieży małych ciał, z sześcioma takimi układami i ośmioma stopniami rejestrów. Maskowane są stan i
harmonogram klucza.

![Test wycieku trzech rdzeni, w zielonym pasie zostaje tylko rdzeń DOM](docs/assets/tvla.png)

Test t mówi tylko tyle, że przy tej liczbie śladów niczego nie znaleziono. Jeden S-box jest na tyle mały, że można go
sprawdzić do końca: `aesleak probe` bierze każdy przewód, wszystkie 256 tajnych wartości, wszystkie maski i wszystkie bity
losowe, po czym porównuje rozkłady. Obserwator widzi wszystkie rejestry przed danym przewodem, czyli najwięcej, ile może
pokazać hazard.

| S-box | Przewody | Wyciek po ustaleniu | Wyciek przez hazardy | Test t, 2 mln śladów |
|---|---|---|---|---|
| bez rejestrów | 220 | 0 | 180 | |
| moja pierwsza wersja DOM | 210 | 0 | **26** | 12,5 |
| ostateczna wersja DOM | 212 | 0 | **0** | 2,3 |

Cały rdzeń zbudowany z pierwszej wersji DOM przechodzi test t (|t| najwyżej 3,6 przy 204 800 śladach), choć sprawdzenie
znajduje w nim 26 przewodów z wyciekiem. Zostawiłem go w [`rtl/first_try`](rtl/first_try) razem z opisem przyczyn.

![Ostateczny S-box po syntezie: niebieskie przewody widzą udział a, złote udział b, czerwone oba, z bitem losowym](docs/assets/sbox_graph.png)

Maska ukrywa średni pobór mocy, ale nie jego rozrzut. Atak drugiego rzędu patrzy właśnie na rozrzut: po 261 676 śladach
ma 15 z 16 bajtów klucza rdzenia DOM, a na końcu przebiegu, przy 523 635 śladach, wszystkie. To jeden przebieg bez
szumu. Maskowanie pierwszego rzędu utrudnia atak, ale go nie wyklucza.

## Co poszło nie tak i co zmieniłem

| Gdzie | Co się stało | Co zmieniłem |
|---|---|---|
| Wersja z zajęć, maska | Maska istniała tylko w modelu mocy w Pythonie i nic nie mówiła o Verilogu | Rdzeń z maskowaniem w Verilogu, ślady z jego netlisty |
| Wersja z zajęć, skuteczność | 20 losowań było przetasowaniem tych samych 5000 śladów, więc przy 5000 wszystkie 20 zestawów było identycznych. Wyglądało, że DPA wystarcza 5000 | 100 zestawów bez wspólnych śladów. DPA potrzebuje 12 500 |
| Pierwszy rdzeń z maską | Na przerzutnikach wygląda dobrze, a hazardy zdradzają klucz | Rejestry w S-boxie |
| Pierwszy S-box DOM | Jeden układ mnożący dostawał `l` oraz `h + l`, oba zależą od `l`, więc mieszany iloczyn widział oba jego udziały | Argumenty z różnych bitów rejestrów i rejestr po zmianie bazy |
| Synteza | Yosys może zamienić `fa*ga ^ fa*gb` na `fa*(ga ^ gb)` i tajne `g` trafia na przewód | Każdy iloczyn ma własną hierarchię aż do odwzorowania na LUT |
| Synteza | Tablica S-boxa stała się pamięcią ROM z kopiami rejestru stanu, co zmieniło pobór mocy | `proc -norom` |
| Porównanie z Icarusem | Mój symulator i Icarus liczyły inne hazardy w pierwszej rundzie po resecie, bo rejestry S-boxa nie mają resetu | Oba najpierw liczą jeden blok i od tego miejsca wszystkie liczby są równe |

## Uruchomienie

Netlisty są częścią pakietu, więc do ataków wystarczą Python i numpy.

```bash
git clone https://github.com/hapole0n/aes128-power-attack.git
cd aes128-power-attack
python3 -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

aesleak generate --core plain -n 1500 --sigma 2 -o traces.npz    # szyfruje i zapisuje pobór mocy
aesleak attack traces.npz                                        # szuka klucza
aesleak tvla --core naive -n 20000                               # test wycieku, także: plain, dom
aesleak probe                                                    # sprawdza każdy przewód S-boxów z maską
pytest                                                           # 70 testów, od 3 do 8 minut na dwóch rdzeniach
```

Notatnik [attack.ipynb](notebooks/attack.ipynb) przechodzi przez to samo z działającym kodem
(`pip install -e ".[notebook]"`). Po `sudo apt install iverilog verilator yosys` działają też:

```bash
aesleak verify            # znane odpowiedzi w Icarus Verilog i Verilatorze
aesleak synth --check     # robi netlisty od nowa i porównuje, Yosys 0.33
aesleak report            # wszystkie pomiary od nowa, około godziny na dwóch rdzeniach, zapisuje results.json
```

Obrazy rysują `pip install -e ".[pictures]"`, `python tools/make_assets.py` i `python tools/films.py`.
Filmy w formacie mp4 są w [wydaniu](https://github.com/hapole0n/aes128-power-attack/releases/latest).

## Budowa

```mermaid
flowchart LR
    V["rtl/*.v<br>trzy rdzenie AES"] -->|Yosys| N["netlista z LUT<br>i przerzutników"]
    N --> S["gatesim.py<br>liczy każdą zmianę przewodu"]
    S --> T["ślady mocy"]
    T --> A["attack.py<br>CPA, DPA, profil"]
    T --> L["tvla.py<br>test t"]
    N --> P["probing.py<br>dokładne sprawdzenie S-boxa"]
    V -->|Icarus, Verilator| K["286 znanych odpowiedzi"]
    N -->|Icarus, jednostkowe opóźnienia| S
```

Symulator mieści 64 szyfrowania w jednym słowie maszynowym i liczy 4096 naraz. Liczby hazardów są porównane z Icarus Verilog
krok po kroku, przy równych i przy losowych opóźnieniach bramek.

```text
rtl/           aes128.v: bez ochrony   aes128_masked.v: REG = 0 bez rejestrów, REG = 1 z rejestrami   first_try/: błędny
sim/           testbenche i 286 wektorów
src/aesleak/   gatesim, netlist, synth: od Veriloga do śladów       attack, tvla, probing, domains: co z nich widać
               report: wszystkie pomiary                            cli: polecenia podane wyżej
tests/         testy: 70      notebooks/   to samo z kodem       docs/   obrazy, sprawozdania, raporty z Vivado
coursework/    wersja z zajęć
```

## Ograniczenia

- Ślady pochodzą z symulacji: każdy przewód waży tyle samo, przewody nie wpływają na siebie, nie ma stabilizatora,
  wzmacniacza ani drgań zegara. Pomiar na płytce wymagałby większej liczby śladów i mógłby pokazać wycieki, których ten
  model nie zna.
- Jedna próbka to jedno opóźnienie bramki, czyli dużo dokładniej, niż widzi oscyloskop. Kiedy cały ostatni takt jest jedną
  próbką, atak potrzebuje około 2000 śladów, też bez szumu.
- Netlisty są po syntezie, ale bez rozmieszczenia i połączeń, więc prawdziwe opóźnienia są inne. Sprawdziłem też losowe
  opóźnienia od 1 do 3 kroków: |t| rdzenia DOM zostaje na 3,1.
- Dokładne sprawdzenie dotyczy jednego S-boxa, jednego przewodu i jednego taktu naraz. Cały rdzeń ma test t oraz kontrolę,
  że udziały nie spotykają się poza układami mnożącymi.
- Atak na maskę bez rejestrów wymaga drugiego układu ze znanym kluczem.
- Bity losowe daje testbench. Prawdziwy układ potrzebowałby generatora, którego w tym repozytorium nie ma.
- W Vivado był tylko rdzeń bez ochrony, na zajęciach: 1364 LUT, 271 przerzutników, zapas 4,65 ns przy zegarze 10 ns,
  szacunek po syntezie dla xc7a35tcpg236-1 ([raporty](docs/vivado)). Rdzeni z maską w Vivado nie uruchamiałem.

## O projekcie

Projekt semestralny z przedmiotu Układy programowalne, studia magisterskie, Politechnika Lubelska, 2026. Sprawozdania z zajęć
są w [docs/reports](docs/reports).

Oryginalne pliki z `coursework/` trafiły do gita w grudniu 2026, a każdy commit ma datę swojego pliku. Wszystko inne ma datę
dnia, w którym powstało.

Metoda: S. Mangard, E. Oswald, T. Popp, *Power Analysis Attacks*, 2007. H. Gross, S. Mangard, T. Korak, *Domain-Oriented
Masking*, 2016. Wektory testowe: FIPS-197 i NIST AESAVS.

Kod: [MIT](LICENSE). Kroje pisma na obrazach: Liberation i VT323, SIL Open Font License.
Kontakt: [mail@kropyva.com](mailto:mail@kropyva.com)
