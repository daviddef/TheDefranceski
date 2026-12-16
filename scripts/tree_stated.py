# -*- coding: utf-8 -*-
"""What the archive's own rows SAY about a death and about a year, for the tree page (scripts/build-tree-page.py).

The roster has no field for a place of death: it holds one place (usually where the person was born or lived) and, for some, a route.
Until December 2026 the tree page printed that place, or the last stop of the route, as the place of death. It does not any more
(family-tree-page skill, 1.7.2 to 1.7.4): a place of death is drawn only where the row says the person died there.

DEATH is that list, read by hand from the rows. Each entry quotes the row's own words (from `note` or `deathSource`, Markdown marks
removed). The builder checks the quote is still in the row: if the research rewrites it, the place stops being drawn and the build
report lists the id, so the entry is re-read rather than trusted.

WHAT DOES NOT COUNT: a burial, a grave, a headstone or a cemetery; a residence or the end of a route; a house number in a register
column with no word that the person died there; the book an entry stands in, by itself; anything «probably», or resting on an
inferred identification of the entry (`inf`); two sources of the row's that name two different places.

To add one: add the pid, the place as site/src/data/atlas.json names it (or None with the row's own words for a place the map cannot
show), and the quote. A row written «born X; died Y» in its `place` field needs no entry.
"""
import re

# pid: (place on the archive's map, words in the row)
DEATH = {
    "alfred-defranceschi-1914": ("Torrington", "death 11 Aug 1999 at Torrington"),
    "amelia-defranceschi-gologorica": ("Gologorica", "She died of gastric and malignant fever at house 17"),
    "anka-nera-defranceski-orescanin-1915": ("Belgrade", "died at Belgrade in 1944"),
    "anna-maria-francisca-defranceschi-1860": ("Trieste", "died at Trieste 22 June 1941"),
    "anton-defranceschi-1874": ("Pula", "dead at Pola in 1874"),
    "anton-defranceski-of-gologorica-1909-1944-1909": ("Dachau", "he died at Dachau"),
    "antonius-de-franceschi-1680": ("Provincia autonoma di Trento", "Death 25 agosto 1750 at Trento"),
    "antonius-de-franceschi-1872": ("Vodnjan", "records the death at Vodnjan"),
    "antonius-defranceschi-1893": ("Pula", "Died 25 March 1893 at Pula"),
    "bonetta-vellico-de-franceschi-1773": ("Vodnjan", "died 11 September 1830 at house 325"),
    "catharina-buic-b-1902-pomer-1902": ("Pomer", "died 6 March 1902 (buried the 8th), at Pomer"),
    "catharina-defranceschi-d1786": ("Gologorica", "she died at house 36"),
    "catharina-defranceschi-widow-of-bakar-d-1819-1734": ("Bakar", "died 7 April 1819 at house 121 of Buccari"),
    "catharina-lazaro-1884": ("Pula", "died at Pula on 3 July 1954"),
    "clementina-maria-defranceschi-1822": ("Gologorica", "She died at house 7"),
    "domenica-palin-d1831": ("Vodnjan", "Died 6 January 1831 at house 24"),
    "eugen-josef-defranceschi-1876": ("Pula", "dead at Pola in 1890"),
    "euphemia-radesic-wife-of-antonius-defranceschi-pomer-1886-pomer": ("Pula", "Died at Pula on 1 May 1890"),
    "faustina-de-franceschi-1863": ("Trieste", "she died at Trieste"),
    "francisca-antonia-defranceschi-1878": ("Pula", "dead at Pola in 1882"),
    "francisca-defranceschi-1872": ("Pula", "Died at Pula on 17 September 1877"),
    "franciscus-carolus-natalis-defranceschi-1874": ("Trieste", "died at Trieste, 17 February 1942"),
    "franciscus-defranceschi-tailor-of-kastelir-1818-1892-1818": ("Kaštelir", "aged seventy-three years and five months, at house 23 of Castellier"),
    "franciscus-liberatus-defranceschi-1840": ("Pula", "Died at Pula on 20 November 1875"),
    "fusca-kirac-d1896": ("Medulin", "Died at Medulin on 30 September 1896"),
    "giuseppe-de-franceschi-1758": ("Vodnjan", "died 14 February 1830 at house 324"),
    "hedviga-blazevic-defranceski-1926": ("Johannesburg", "died at Johannesburg, 30 October 2001"),
    "ivan-defranceski-1908": ("Pula", "dead of scarlet fever at Pola in December 1915"),
    "ivan-defranceski-1912": ("Pula", "dead at Pola in the war"),
    "ivan-defranceski-1925": ("Senj", "settled and died at Senj"),
    "joannes-aloysius-de-franceschi-kastelir-1858-1858": ("Kaštelir", "Died 18 November 1858 at house 23 of Castellier"),
    "joannes-defranceschi-b-1890-pula-d-1890-1890": ("Pula", "died at the Civic Hospital on 25 April 1890"),
    "joannes-mathias-franceschi-gologorica": ("Gologorica", "He died at Gologorica on 29 March 1797"),
    "josephus-defranceschi-d1789": ("Gologorica", "He died at house 36"),
    "josephus-defranceschi-kastelir-1870-1862": ("Kaštelir", "Died 19 March 1870 at house 23 of Castellier"),
    "josephus-lambertus-defranceschi-1808": ("Gologorica", "He died at house 7"),
    "josip-petar-pepo-defranceski-1911": ("Crikvenica", "Born and died at Crikvenica"),
    "josipa-kovacina-1897": ("Crikvenica", "Died at Crikvenica on 10 September 1898"),
    "justina-defranceschi-1879": ("Ližnjan", "died at Ližnjan 18 May 1952"),
    "lucia-de-franceschi-1760": ("Vodnjan", "died 13 July 1830 at house 501"),
    "maddalena-de-franceschi-d1810": ("Mione di Ovaro", "Born at Mione, died there in 1810"),
    "magdalena-joanna-buic-ii-b-1894-pomer-1894": ("Pula", "A marginal note records her death at Pula in 1973"),
    "maria-de-franceschi-d1829": ("Vodnjan", "died 11 March 1829 at house 325, Vodnjan"),
    "maria-kovacina-widow-1877": ("Crikvenica", "Died at Crikvenica on 10 February 1877"),
    "maria-micheli-de-franceschi-wife-of-carlo-1828-1880-1828": ("Poreč", "died at Parenzo in 1880"),
    "mariana-defranceschi-d1786": ("Gologorica", "She died at house 31, not 36"),
    "marija-franceschi-1898": ("Split", "The blog says she died at Split on 7 Sep 1968"),
    "matteo-defranceschi-father-of-antonio-and-probably-gregorio-liznjan-liznjan": ("Ližnjan", "Died 20 December 1839, aged 40 as read, at house 17"),
    "matthea-defranceschi-1772": ("Gologorica", "SHE DIES IN THE DEPRATO HOUSE"),
    "milka-cvitkovic-senj-1903": ("Senj", "Died at Senj on 20 February 1903"),
    "paolo-vincenzo-martino-de-franceschi-1882": ("Laterza", "death 22 Mar 1882 at Laterza"),
    "paula-pietra-defranceschi-1851": ("Pula", "married at Pola 16 January 1871, died there 27 February 1883"),
    "petar-kovacina-finance-guard-1849": ("Crikvenica", "Died at Crikvenica on 3 November 1904"),
    "petrus-de-franceschi-1790": ("Rovinj", "Died at Rovinj on 12 June 1864"),
    "pietro-de-franceschi-d1829": ("Vodnjan", "died 23 July 1829 at house 48, Vodnjan"),
    "pietro-de-franceschi-d1830": ("Vodnjan", "Died 15 December 1830 aged eleven, of scarlatina, at house 456"),
    "pietro-de-franceschi-magistrato-1854-1884-1854": ("Gologorica", "died at Moncalvo in 1884"),
    "sancta-defranceschi-d1792": ("Gologorica", "She died of a putrid fever at house 36"),
    "sebastiano-de-franceschi-d1810": ("Mione di Ovaro", "Died at Mione in 1810"),
    "silvia-de-franceschi-fu-francesco-wife-of-camillo-1872-1938-1872": ("Pula", "She died at Pola in 1938"),
    "slavka-cvitkovic-senj-1907": ("Senj", "Died at Senj on 2 May 1907"),
    "stella-appolonia-defranceschi-1841": ("Fažana-Fasana", "Died 11 and buried 12 February 1841 at Fasana"),
    "stephanus-kirac-1876": ("Pula", "he died at Pula"),
    "tommaso-defranceschi-pomer": ("Pomer", "He died at house 33"),
    "ursula-kovacina-defranceschi-1895": ("Belgrade", "So she died at Belgrade on 3 November 1975"),
    "virginia-de-franceschi-1858": ("Poreč", "Born at Fiume, died at Parenzo"),
    "virginia-defranceschi-1873": ("Gologorica", "buried on the 14th — at Gologorica, house 6"),
    "zdravko-frank-defranceski-1921": ("Horsham, Victoria", "Died at Horsham, Victoria, 22 December 1979"),
}

# pid: (the place as the person's card prints it, words in the row). The archive's map has no such place, so none is drawn.
DEATH_OFF_MAP = {
    "bozica-miolin-cvitkovic-senj-1894": ("Kaštel Sućurac", "died at Kaštel Sućurac on 21 July 1974"),
    "egidio-de-franceschi-killed-november-1944-d1944": ("the Carnian valleys", "Killed as a civilian in the Carnian valleys"),
    "gaetano-paolo-de-franceschi-1879": ("Taranto, Puglia, Italy", "Death 01 Dec 1888 at Taranto, Puglia, Italy"),
    "ilda-maria-de-franceschi-1897": ("Noale", "died 18 Apr 1919 at Noale"),
    "ivan-zane-franceschi-1895": ("aboard the ship Lošinj", "died suddenly aboard the ship Lošinj"),
    "julius-de-franceschi-1914": ("Alexandria, Fairfax County, Virginia", "died 1 May 1965 at Alexandria, Fairfax County, Virginia"),
    "petar-vid-pero-defranceski-1913": ("Germany", "Born at Crikvenica, died in Germany"),
    "turno-franceschini-1894": ("Jaguariúna", "died 26 Jan 1985 at Jaguariúna"),
    "valentino-de-franceschi-1821": ("Italy", "Death 25 marzo 1890 at Italy"),
}

# A birth or death YEAR the row itself writes as approximate (about, c., before, after, or counted back from an age).
ABOUT_BIRTH = {
    "aloysia-defranceschi-1875-svetvincenat": "so born about October 1875",
    "antonio-defranceschi-1839": "the age fits b. about 1839",
    "antonius-defranceschi-1742": "implies about 1742",
    "bianca-birattan-1804": "Dated about 1804",
    "catharina-bellinich-defranceschi-1813": "so born about 1813",
    "catharina-defranceschi-widow-of-bakar-d-1819-1734": "Born about 1734",
    "charles-francisque-1605": "born about 1605",
    "ellena-defranceschi-1720": "so born about 1720",
    "flora-de-franceschi-1907": "born about 1907",
    "franciscus-defranceschi-tailor-of-kastelir-1818-1892-1818": "puts his birth at about August 1818",
    "gisanna-defranceschi-1684": "about ninety, so born about 1684",
    "giovanni-domenico-defranceschi-1828-svetvincenat": "so born about October 1828",
    "giuseppe-defrancheski-1876": "Born about 1876",
    "guiseppe-josephus-josip-defranceschi-1723": "is a birth about 1723",
    "ivan-defranceski-1908": "born at Ližnjan about 1908",
    "ivan-defranceski-1912": "born at Medulin about spring 1912",
    "joanna-defranceschi-1895": "about April 1895",
    "joannes-aloysius-de-franceschi-kastelir-1858-1858": "so born about March 1858",
    "joannes-baptista-defranceschi-1752": "held him as born about October 1752",
    "joannes-defranceschi-b-1890-pula-d-1890-1890": "Born at Pula about 23 April 1890",
    "johan-antonius-defranceschi-1858": "b. c. 4 Nov 1858",
    "johanna-giovanna-cleva-defranceschi-1840": "b. c. 1840",
    "john-defranceschi-1895": "born in Italy about 1895",
    "josephus-defranceschi-kastelir-1870-1862": "Born about 1862",
    "josephus-defranceski-1896": "so born about April 1895",
    "jules-felix-vincent-josephe-de-franceschi-1808": "born about 1808",
    "julie-de-franceschi-1800": "born about 1800",
    "laura-defranceschi-1848": "Born about 1848",
    "leonardus-defranceschi-1697": "born about 1697",
    "lucia-birattan-1797": "Dated about 1797",
    "maddalena-defranceschi-1788": "so born about 1788",
    "madalena-percovich-wife-of-mattio-defranceschi-liznjan-liznjan": "Born about 1788",
    "maria-antonia-defranceschi-1791": "so born about January 1791",
    "maria-birattan-1800": "Dated about 1800",
    "maria-di-franceschi-wife-of-giuseppe-ilovar-1863": "Born about 1810",
    "mattheus-defranceschi-1793": "gives a birth about 1793",
    "mattheus-matheus-matteo-1810": "Born c.1810",
    "maximilianus-josephus-de-franceschi-1813": "so born about September 1813",
    "napoleon-charles-joseph-marie-de-franceschi-1806": "born about 1806",
    "osvalda-labinaz-1802": "a birth about 1802",
    "paula-pietra-defranceschi-1851": "Born at Pola about 1851",
    "pietro-defranceschi-1695": "puts his birth about March 1695",
    "rachel-defranceschi-1877-svetvincenat": "so born about April 1877",
    "vincent-eugene-joseph-auguste-de-franceschi-1811": "born about 1811",
}
ABOUT_DEATH = {
    "giuseppe-francesco-serafino-de-franceschi-1727": "died after 1789",
    "jozefa-kalin-1833": "about 1867",
    "mattio-de-franceschi-d1766": "Dead before 9 February 1766",
    "osvaldo-de-franceschi-the-elder-d1806": "Dead before September 1806",
}
# Burial-index rows whose birth year was an age counted back, and whose own baptism or birth entry has since been read.
BIRTH_READ_SINCE = {"antonio-de-franceschi-1753", "antonio-defranceschi-1846", "joannes-aloysius-defranceschi-1858",
                    "josephus-defranceschi-1862", "maria-defranceschi-1804"}

BARE_YEAR = re.compile(r"^\s*(\d{4})\s*$")


def from_burials(row, fsrec, burial):
    """For a roster row made from a burial index: (birth year is an age counted back, death year is a burial year).
    `fsrec` and `burial` map a FamilySearch id to the archive's own copy of the index record."""
    if row.get("src") != "burial":
        return False, False
    about_b = about_d = False
    b, d = row.get("b"), row.get("d")
    for ark in [str(a).split(":")[-1] for a in [row.get("ark")] + list(row.get("arks") or []) if a]:
        x, f = burial.get(ark), fsrec.get(ark)
        if b:
            m = BARE_YEAR.match(str((f or {}).get("birth") or ""))
            if x and BARE_YEAR.match(str(x.get("born") or "")) and int(x["born"]) == b and x.get("age") is not None:
                about_b = True
            elif m and int(m.group(1)) == b:
                about_b = True
        if d:
            if f and not f.get("death") and f.get("burial") and str(d) in f["burial"]:
                about_d = True
            elif not f and x and not x.get("died") and x.get("buried") and str(d) in x["buried"]:
                about_d = True
    return about_b and row.get("pid") not in BIRTH_READ_SINCE, about_d
