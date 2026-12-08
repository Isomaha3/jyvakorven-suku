#!/usr/bin/env python3
"""Tarkistaa, että HisKi-lähdeviitteet vastaavat sivun tietoja.

Hakee jokaisen index.html:ssä viitatun HisKi-tietueen (kastetut, vihityt,
haudatut) ja katsoo, löytyykö tietueesta sama päivämäärä kuin sivulla.
Ei muuta mitään. Tulokset tallentuvat kansioon (oletus hiski_tulokset/):
  raportti.md   yhteenveto ja jokainen poikkeama
  tulokset.csv  rivi per viite
  sivut/        jokaisen tietueen teksti, jotta tulkinnan voi tarkistaa

Yöajon verkko ei pääse HisKiin, joten tämä ajetaan GitHub Actionsissa käsin
(työnkulku "HisKi-viitteiden tarkistus"). Ajo kestää noin 10 minuuttia,
koska HisKiä kuormitetaan vain yhdellä haulla sekunnissa.

Käyttö:  python3 tarkista_hiski.py [kohdekansio] [--max N]
"""
import csv
import html as htmlmod
import json
import os
import re
import sys
import time

TIEDOSTO = "index.html"
TAPAHTUMA_KENTTA = {"kastetut": "birth", "haudatut": "death", "vihityt": "marr"}
PVM = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(1[5-9]\d\d)\b")
VUOSI = re.compile(r"\b(1[5-9]\d\d)\b")


def lue_data(polku=TIEDOSTO):
    teksti = open(polku, encoding="utf-8").read()
    alku = teksti.index("const DATA = ") + len("const DATA = ")
    data, _ = json.JSONDecoder().raw_decode(teksti[alku:])
    return data


def pvm_avain(teksti):
    """'13.12.1849' -> (13, 12, 1849); pelkkä vuosi -> (None, None, 1849)."""
    if not teksti:
        return None
    m = PVM.search(str(teksti))
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    m = VUOSI.search(str(teksti))
    return (None, None, int(m.group(1))) if m else None


def viitteet(data):
    """Jokainen HisKi-tietueviite: (id, nimi, tyyppi, odotettu pvm, url)."""
    tulos = []
    for ryhma in ("people", "families"):
        for tunnus, o in data.get(ryhma, {}).items():
            for s in o.get("src", []) or []:
                url = s.get("url", "")
                osat = url.split("?", 1)[-1].split("+")
                if "hiski.genealogia.fi" not in url or len(osat) < 4:
                    continue
                tyyppi = osat[2]
                if tyyppi not in TAPAHTUMA_KENTTA:
                    continue
                # Lähteen oma päiväys on tarkin; muuten tapahtuman kenttä.
                odotettu = pvm_avain(s.get("label"))
                if not odotettu or odotettu[0] is None:
                    kentta = pvm_avain(o.get(TAPAHTUMA_KENTTA[tyyppi]))
                    if kentta:
                        odotettu = kentta
                if ryhma == "people":
                    nimi = f"{o.get('given', '')} {o.get('surname', '')}".strip()
                else:
                    nimi = f"perhe {tunnus}"
                tulos.append((tunnus, nimi, tyyppi, odotettu, url))
    return tulos


def sivun_teksti(raaka):
    teksti = re.sub(r"(?is)<(script|style).*?</\1>", " ", raaka)
    teksti = re.sub(r"<[^>]+>", " ", teksti)
    return re.sub(r"\s+", " ", htmlmod.unescape(teksti)).strip()


def vertaa(odotettu, teksti):
    """Palauttaa (tila, löydetyt päivämäärät)."""
    loydetyt = {(int(d), int(m), int(y)) for d, m, y in PVM.findall(teksti)}
    vuodet = {int(y) for y in VUOSI.findall(teksti)}
    if not loydetyt and not vuodet:
        return "tyhjä", loydetyt
    if not odotettu:
        return "ei vertailtavaa", loydetyt
    d, m, y = odotettu
    if d is not None and (d, m, y) in loydetyt:
        return "täsmää", loydetyt
    if d is None and y in vuodet:
        return "vuosi täsmää", loydetyt
    if y in vuodet:
        return "vuosi täsmää, päivä ei", loydetyt
    return "EI TÄSMÄÄ", loydetyt


def hae(url, istunto):
    r = istunto.get(url, timeout=30)
    r.raise_for_status()
    if not r.encoding or r.encoding.lower() == "iso-8859-1":
        r.encoding = r.apparent_encoding or "iso-8859-1"
    return r.text


def fmt(p):
    if not p:
        return ""
    d, m, y = p
    return f"{d}.{m}.{y}" if d is not None else str(y)


def main(argv=None, hakija=None, tauko=1.0):
    argv = list(sys.argv[1:] if argv is None else argv)
    maks = None
    if "--max" in argv:
        i = argv.index("--max")
        maks = int(argv[i + 1])
        del argv[i:i + 2]
    kohde = argv[0] if argv else "hiski_tulokset"
    os.makedirs(os.path.join(kohde, "sivut"), exist_ok=True)

    if hakija is None:
        import requests
        istunto = requests.Session()
        istunto.headers["User-Agent"] = "jyvakorven-suku lahdetarkistus (GitHub Actions)"
        hakija = lambda url: hae(url, istunto)  # noqa: E731

    lista = viitteet(lue_data())
    if maks:
        lista = lista[:maks]
    rivit, valimuisti, virheet = [], {}, {}
    for n, (tunnus, nimi, tyyppi, odotettu, url) in enumerate(lista):
        if url not in valimuisti:
            try:
                valimuisti[url] = sivun_teksti(hakija(url))
            except Exception as e:  # yksittäinen virhe ei kaada ajoa
                valimuisti[url] = None
                virheet[url] = str(e)
            if tauko:
                time.sleep(tauko)
        teksti = valimuisti[url]
        if teksti is None:
            tila, loydetyt = f"hakuvirhe: {virheet[url][:80]}", set()
        else:
            tila, loydetyt = vertaa(odotettu, teksti)
            nimi_tied = re.sub(r"[^0-9A-Za-z]+", "_", url.split("?", 1)[-1])
            with open(os.path.join(kohde, "sivut", nimi_tied + ".txt"), "w", encoding="utf-8") as f:
                f.write(url + "\n\n" + teksti)
        rivit.append([tunnus, nimi, tyyppi, fmt(odotettu), tila,
                      " ".join(sorted(fmt(p) for p in loydetyt)), url])

    with open(os.path.join(kohde, "tulokset.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "nimi", "tyyppi", "sivulla", "tila", "hiskissa", "url"])
        w.writerows(rivit)

    laskuri = {}
    for r in rivit:
        avain = "hakuvirhe" if r[4].startswith("hakuvirhe") else r[4]
        laskuri[avain] = laskuri.get(avain, 0) + 1
    raportti = ["# HisKi-viitteiden tarkistus", "",
                f"Viitteitä {len(rivit)}, eri tietueita {len(valimuisti)}.", ""]
    raportti += [f"- {k}: {v}" for k, v in sorted(laskuri.items(), key=lambda x: -x[1])]
    poikkeamat = [r for r in rivit if r[4] not in ("täsmää", "vuosi täsmää")]
    raportti += ["", "## Tarkistettavat", "",
                 "| Henkilö | Tyyppi | Sivulla | Tila | HisKissä | Linkki |",
                 "|---|---|---|---|---|---|"]
    raportti += [f"| {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} |" for r in poikkeamat]
    with open(os.path.join(kohde, "raportti.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(raportti) + "\n")
    print("\n".join(raportti))
    return 0


if __name__ == "__main__":
    sys.exit(main())
