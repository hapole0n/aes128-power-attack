**Atak metodą różnicowej analizy mocy (DPA) na szyfr AES‑128 w układzie FPGA — symulacja ataku i obrona przez maskowanie**

**Cel projektu**

Pokażę, że poprawnie działający moduł AES‑128 można złamać bez atakowania matematyki szyfru. Pobór mocy układu zależy od przetwarzanych danych, więc z wielu pomiarów da się odtworzyć tajny klucz. Całość wykonuję jako symulację w Vivado, ale rdzeń AES jest syntezowalny i można go przenieść na płytkę z Artix‑7 (np. Basys 3) i zmierzyć prąd oscyloskopem.

**Co układ ma robić**

Moduł AES‑128 w Verilogu szyfruje blok 128 bitów w 10 rundach (jedna runda na takt). Ma sygnały start/busy/done oraz trigger. Poprawność sprawdzam wektorem testowym z normy FIPS‑197.

Z symulacji zbieram ślady mocy dla kilku tysięcy losowych bloków. Model mocy to dystans Hamminga rejestru stanu w ostatniej rundzie. Klucz odzyskuję bajt po bajcie dwiema metodami: DPA (różnica średnich) i CPA (korelacja śladów z modelem mocy), i porównuję, ile śladów potrzebuje każda z nich.

Następnie dodaję maskowanie losową wartością i powtarzam ten sam atak, który nie powinien już trafiać. Wyciek oceniam testem t Welcha (TVLA), a koszt ochrony (LUT/FF, częstotliwość, moc) odczytuję z raportów Vivado.

**Jak planuję to zrealizować** (wersja wstępna)

Układ: Artix‑7 xc7a35tcpg236‑1. Moduły: rdzeń AES, generator maski, UART, sygnał trigger. Analizę i wykresy robię w Pythonie, a korelator piszę także jako moduł w Verilogu. Kolejność pracy: przetestowany rdzeń AES, ślady i atak bez zabezpieczeń, maskowanie i powtórny atak, na końcu test t i porównanie zasobów wersji z maską i bez niej.

**Schemat blokowy** (wersja wstępna)
