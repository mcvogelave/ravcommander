"""Przykład 7 (wersja 1.5): obrazki C64 z Koala Paintera (.koa, .kla) pod F3.

Uczy: czytania bajtów pliku, pętli w pętli i rysowania obrazka z pikseli (p.piksele).

Budowa pliku Koala (10003 bajty):
  2 bajty    adres ładowania (zwykle $6000)
  8000 B     bitmapa: 40 × 25 pól po 8 bajtów, każdy bajt = 4 piksele po 2 bity
  1000 B     pamięć ekranu: dwa kolory na każde pole (górne i dolne 4 bity)
  1000 B     pamięć kolorów: trzeci kolor pola (dolne 4 bity)
  1 B        kolor tła
Para bitów: 00 = tło, 01 = ekran górne bity, 10 = ekran dolne bity, 11 = pamięć kolorów.
"""

# Paleta C64 (wartości „Pepto”) – 16 kolorów jako (czerwony, zielony, niebieski)
PALETA_C64 = [
    (0, 0, 0), (255, 255, 255), (104, 55, 43), (112, 164, 178), (111, 61, 134), (88, 141, 67),
    (53, 40, 121), (184, 199, 111), (111, 79, 37), (67, 57, 0), (154, 103, 89), (68, 68, 68),
    (108, 108, 108), (154, 210, 132), (108, 94, 181), (149, 149, 149),
]


@podglad("*.koa", "*.kla", nazwa="Koala Painter (C64)")
def koala(plik, p):
    dane = plik.read_bytes()
    if len(dane) < 10003:
        return False                                   # za krótki – to nie Koala
    bitmapa = dane[2:8002]
    ekran = dane[8002:9002]
    kolory = dane[9002:10002]
    tlo = dane[10002] & 15

    szer, wys = 320, 200
    piksele = [0] * (szer * wys)                       # numery kolorów z palety
    for pole in range(1000):                           # 40 × 25 pól
        px, py = (pole % 40) * 8, (pole // 40) * 8
        mozliwe = [tlo, ekran[pole] >> 4, ekran[pole] & 15, kolory[pole] & 15]
        for linia in range(8):
            bajt = bitmapa[pole * 8 + linia]
            for para in range(4):                      # 4 piksele po 2 bity, od lewej
                bity = (bajt >> (6 - 2 * para)) & 3
                kolor = mozliwe[bity]
                x, y = px + para * 2, py + linia
                piksele[y * szer + x] = kolor          # piksel jest podwójnej szerokości
                piksele[y * szer + x + 1] = kolor
    p.piksele(szer, wys, piksele, PALETA_C64)
    adres = dane[0] | dane[1] << 8
    p.pasek(f"Koala Painter · 160×200 multicolor · adres ładowania ${adres:04X} · tło: kolor {tlo}")
