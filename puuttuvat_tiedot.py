#!/usr/bin/env python3
"""Puuttuvien sukutietojen työlista.

Lukee index.html:n DATA-objektin ja listaa kuolleet henkilöt, joilta puuttuu
syntymävuosi. Jokaiselle lasketaan sukulaisten vuosista arvioitu syntymävuosien
väli, jotta tiedetään, mistä vuosista kirkonkirjoja (esim. HisKi) kannattaa hakea.
Lisäksi listataan henkilöt, joilta puuttuu lähde tai syntymäpaikka.

Ei muuta mitään. Eläviä henkilöitä ei käsitellä eikä tulosteta.

Käyttö:  python3 puuttuvat_tiedot.py [index.html]
"""
import json
import sys

TIEDOSTO = sys.argv[1] if len(sys.argv) > 1 else "index.html"

# Samat rajat kuin tarkista_tiedot.py:n vanhemman iän tarkistuksessa.
ISA_IKA = (15, 75)
AITI_IKA = (14, 50)
MAKS_ELINIKA = 105


def lue_data(polku):
    html = open(polku, encoding="utf-8").read()
    alku = html.index("const DATA = ") + len("const DATA = ")
    data, _ = json.JSONDecoder().raw_decode(html[alku:])
    return data


def arvio(pid, P, F):
    """Palauttaa (alaraja, yläraja, perusteet) tai None, jos mitään ei voi päätellä."""
    p = P[pid]
    ala, yla, perusteet = None, None, []

    def rajaa(a, y, peruste):
        nonlocal ala, yla
        ala = a if ala is None else max(ala, a)
        yla = y if yla is None else min(yla, y)
        perusteet.append(peruste)

    kv = p.get("deathYear")
    if kv:
        rajaa(kv - MAKS_ELINIKA, kv, f"k. {kv}")

    # Omat lapset: vanhempi syntyi lapsen syntymävuosi - ikäraja.
    a_min, a_max = ISA_IKA if p.get("sex") == "M" else AITI_IKA
    for fid in p.get("fams", []):
        for c in F.get(fid, {}).get("children", []):
            cv = P.get(c, {}).get("birthYear")
            if cv:
                rajaa(cv - a_max, cv - a_min, f"lapsi s. {cv}")

    # Omat vanhemmat: henkilö syntyi vanhemman syntymävuosi + ikäraja.
    for fid in p.get("famc", []):
        f = F.get(fid, {})
        for rooli, (v_min, v_max) in (("husb", ISA_IKA), ("wife", AITI_IKA)):
            v = P.get(f.get(rooli) or "", {})
            vv, vk = v.get("birthYear"), v.get("deathYear")
            if vv:
                rajaa(vv + v_min, vv + v_max, f"{'isä' if rooli == 'husb' else 'äiti'} s. {vv}")
            if vk:
                # Lapsi voi syntyä isän kuoleman jälkeen enintään vuoden sisällä.
                rajaa(-10**4, vk + (1 if rooli == "husb" else 0),
                      f"{'isä' if rooli == 'husb' else 'äiti'} k. {vk}")

    if ala is None and yla is None:
        return None
    if ala is not None and yla is not None and ala > yla:
        perusteet.append("RISTIRIITA: sukulaisten vuodet eivät sovi yhteen")
    return ala, yla, perusteet


def main():
    d = lue_data(TIEDOSTO)
    P, F = d["people"], d["families"]
    nimi = lambda i: f"{P[i]['given']} {P[i]['surname']}".strip() + f" ({i})"
    kuolleet = [i for i, p in P.items() if not p.get("living")]

    ilman_vuotta = [i for i in kuolleet if not P[i].get("birthYear")]
    arvioidut, ei_arviota, ristiriidat = [], [], []
    for pid in ilman_vuotta:
        a = arvio(pid, P, F)
        if a is None:
            ei_arviota.append(pid)
            continue
        ala, yla, per = a
        if ala is not None and ala < -1000:
            ala = None
        if ala is not None and yla is not None and ala > yla:
            ristiriidat.append((pid, ala, yla, per))
        else:
            arvioidut.append((pid, ala, yla, per))

    # Kapein väli ensin: niistä haku on helpointa.
    def leveys(r):
        _, ala, yla, _ = r
        return (yla - ala) if ala is not None and yla is not None else 10**4
    arvioidut.sort(key=leveys)

    print(f"Henkilöitä {len(P)}, joista kuolleita tai merkitsemättömiä {len(kuolleet)}")
    print(f"Syntymävuosi puuttuu: {len(ilman_vuotta)}")
    print(f"  arvioitavissa sukulaisista: {len(arvioidut)}")
    for pid, ala, yla, per in arvioidut:
        vali = f"{ala if ala is not None else '?'}–{yla if yla is not None else '?'}"
        print(f"    {nimi(pid)}: s. {vali}  ({', '.join(per)})")
    print(f"  ristiriitaiset arviot: {len(ristiriidat)}")
    for pid, ala, yla, per in ristiriidat:
        print(f"    {nimi(pid)}: {ala} > {yla}  ({', '.join(per)})")
    print(f"  ei arvioitavissa: {len(ei_arviota)}")
    for pid in ei_arviota:
        print(f"    {nimi(pid)}")

    ilman_lahdetta = [i for i in kuolleet if not P[i].get("src")]
    ilman_paikkaa = [i for i in kuolleet if P[i].get("birthYear") and not P[i].get("birthPlace")]
    print(f"Lähde puuttuu: {len(ilman_lahdetta)}")
    print(f"Syntymävuosi on, mutta syntymäpaikka puuttuu: {len(ilman_paikkaa)}")
    for pid in ilman_paikkaa:
        print(f"    {nimi(pid)} s. {P[pid]['birthYear']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
