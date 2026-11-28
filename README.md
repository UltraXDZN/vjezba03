# Raspodijeljeni sustavi — Vježba 3

Jednostavan Python `aiohttp` klijent za konkurentni dohvat očitanja kamera. Implementirani su sekvencijalni i konkurentni dohvat, ponavljanje zahtjeva, eksponencijalni backoff i obrada HTTP 429 odgovora.

## Pokretanje

Python 3.10 ili noviji:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python client.py
```

Na upit unesite vlastiti UNIPU email i lozinku dobivenu registracijom u Swaggeru. Lozinka se ne prikazuje pri unosu. Lozinka i JWT nisu spremljeni u repozitoriju.

Potreban je pristup nastavnikovoj lokalnoj mreži/eduroamu. Adresa poslužitelja u `BASE_URL` je `http://10.111.1.161:8000`, a Swagger je na `/docs`. Ako nastavnik promijeni adresu, promijenite `BASE_URL`.

**Napomena:** svako pokretanje izvodi i pokus sa 160 konkurentnih zahtjeva. Pokrećite ga samo u okviru dogovorene vježbe. Kod HTTP 429 program čeka prema zaglavlju `Retry-After`; čekanje nije zastoj programa.

## Zadatak 0 — pristup i autentifikacija

Dostupne aplikacijske rute:

| Metoda | Ruta | Namjena |
|---|---|---|
| GET | `/health` | Dostupnost poslužitelja |
| POST | `/auth/register` | Registracija UNIPU emailom i izdavanje lozinke |
| POST | `/auth/login` | Prijava i izdavanje JWT-a |
| GET | `/kamere` | Popis kamera |
| GET | `/kamere/{kamera_id}/ocitanje` | Očitanje kamere |

Swagger dokumentacija dostupna je preko `GET /docs`. Registracija se obavlja ručno u Swaggeru. Klijent se prijavljuje preko `/auth/login`, zatim šalje JWT u zaglavlju `Authorization: Bearer ...`.

Primjeri curl naredbi koriste isključivo zamjenske vrijednosti — nemojte spremati stvarne pristupne podatke u repozitorij:

```bash
curl -X POST 'http://10.111.1.161:8000/auth/login' \
  -H 'Content-Type: application/json' \
  -d '{"unipu_email":"IME.PREZIME@unipu.hr","lozinka":"VASA_LOZINKA"}'

curl 'http://10.111.1.161:8000/kamere' \
  -H 'Authorization: Bearer VAS_JWT'
```

Kamere: PU-01 (Pula, sjever), PU-02 (Pula, jug), RO-01 (Rovinj, sjever), RO-02 (Rovinj, jug), PO-01 (Poreč, sjever), PO-02 (Poreč, jug).

## Zadatak 1 — izmjerena trajanja

Sva mjerenja koriste `interval=jutro` i zajedničku HTTP sesiju. Vrijeme se mjeri pomoću `perf_counter()`, bez prijave i dohvata popisa kamera. Konkurentni dohvat koristi `asyncio.gather()` i `asyncio.Semaphore`.

Rezultati posljednjeg zabilježenog izvođenja na nastavnikovom poslužitelju:

| Način dohvata | Izmjereno trajanje (s) | Broj uspješnih očitanja |
|---|---:|---:|
| Sekvencijalno | 2.248 | 6 |
| Konkurentno, najviše 2 aktivna zahtjeva | 1.128 | 6 |
| Konkurentno, najviše 6 aktivnih zahtjeva | 0.368 | 6 |

Konkurentni dohvat traje kraće jer se čekanje odgovora više zahtjeva preklapa, dok sekvencijalni dohvat čeka završetak svakog zahtjeva prije slanja sljedećeg.

Broj vozila nasumično se generira pa se očitanja razlikuju između izvođenja.

## Zadatak 2 — retry, backoff i HTTP 429

### Ručno testiranje u Swaggeru

| Kamera | Scenarij | Pokušaj | Zabilježeni HTTP status |
|---|---|---:|---:|
| PU-02 | normalno | 1 | 200 |
| PU-02 | poteskoce | 1 | 503 |
| PU-02 | poteskoce | 2 | 200 |

### Automatsko ponavljanje i backoff

Korutina `dohvati_s_ponavljanjem()` dopušta najviše tri pokušaja. Ponavlja zahtjev nakon 503 ili timeouta i povećava parametar `pokusaj`. Nakon uspjeha odmah vraća rezultat. Prije drugog pokušaja čeka 0.5 s, a prije trećeg 1 s koristeći `asyncio.sleep()`.

Zabilježeni rezultati:

- **PU-02 / poteskoce:** prvi pokušaj HTTP 503; čekanje 0.5 s; drugi pokušaj HTTP 200.
- **RO-02 / poteskoce:** sva tri pokušaja završila su timeoutom uz ograničenje od 1 s po zahtjevu, s čekanjima 0.5 i 1 s. To je očekivano jer kamera u ovom scenariju odgovara nakon približno 3 s. Nakon trećeg pokušaja funkcija vraća `None`.

### 160 konkurentnih zahtjeva

Korišten je `aiohttp.TCPConnector(limit=160)`, bez semafora, uz `asyncio.gather()`, kameru PU-01 i `scenarij=normalno`.

| Pokus | Prvi pokušaj HTTP 200 | Prvi pokušaj HTTP 429 | Retry-After | Naknadno uspjeli nakon 429 |
|---|---:|---:|---|---:|
| Bez retryja (prethodno izvođenje) | 147 | 13 | 30 s | Nije ponavljano |
| S retryjem (posljednje izvođenje) | 138 | 22 | 30 s | 22 |

U prvom pokusu nije bilo drugih odgovora ni grešaka. U drugom pokusu konačno je uspješno svih 160 očitanja, bez neuspjelih zahtjeva. Prvotni broj odgovora 200/429 razlikuje se između neovisnih pokusa.

`test_160_s_ponavljanjem()` čita zaglavlje `Retry-After`, čeka navedeni broj sekundi i ponavlja samo odbijeni zahtjev ako je ostao još koji od najviše tri pokušaja. Uspješni zahtjevi ne ponavljaju se.

**Trenutna verzija koda pokreće pokus s retryjem.** Pokus bez retryja izveden je ranije; njegovi stvarni rezultati sačuvani su u tablici.

### Primjer završnog izvještaja

```text
Prvi pokusaj HTTP 200: 138
Prvi pokusaj HTTP 429: 22
Naknadno uspjeli nakon 429: 22
Ukupno uspjesnih: 160
Ukupno neuspjesnih: 0
```

## Zadatak 3 — status

**Nije još odrađeno.** Potreban je zajednički pokus s drugim studentima. Svaki student treba vlastitim JWT-om istodobno poslati po jedan zahtjev za RO-02 sa `scenarij=poteskoce` i timeoutom od 5 s. Broj sudionika povećava se dok netko ne dobije HTTP 429.

Broj istodobno podržanih različitih studenata nije izmjeren i ne može se zaključiti iz pokusa jednog korisnika sa 160 zahtjeva. Trenutni klijent ne uključuje zaseban način za ovaj pokus.
