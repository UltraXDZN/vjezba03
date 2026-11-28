import aiohttp
import asyncio
from getpass import getpass
from time import perf_counter

BASE_URL = "http://10.111.1.161:8000"
INTERVAL = "jutro"

async def dohvati_ocitanje(session, kamera_id):
    params = {"interval": INTERVAL, "scenarij": "normalno"}
    url = f"{BASE_URL}/kamere/{kamera_id}/ocitanje"

    async with session.get(url, params=params) as response:
        if response.status == 200:
            return await response.json()
        print(f"Kamera {kamera_id}: HTTP {response.status}")
        return None


async def sekvencijalno(session, kamere):
    rezultati = []
    for kamera in kamere:
        rezultat = await dohvati_ocitanje(session, kamera["kamera_id"])
        rezultati.append(rezultat)
    return rezultati


async def konkurentno(session, kamere, limit):
    semafor = asyncio.Semaphore(limit)

    async def dohvati_ograniceno(kamera):
        async with semafor:
            return await dohvati_ocitanje(session, kamera["kamera_id"])

    return await asyncio.gather(*(dohvati_ograniceno(k) for k in kamere))


async def dohvati_s_ponavljanjem(session, kamera_id):
    url = f"{BASE_URL}/kamere/{kamera_id}/ocitanje"

    for pokusaj in range(1, 4):
        if pokusaj > 1:
            cekanje = 0.5 * (2 ** (pokusaj - 2))
            print(f"Cekanje {cekanje} s")
            await asyncio.sleep(cekanje)

        params = {
            "interval": INTERVAL,
            "scenarij": "poteskoce",
            "pokusaj": pokusaj,
        }

        print(f"{kamera_id}: pokusaj {pokusaj}")

        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=1)) as response:
                print(f"HTTP {response.status}")

                if response.status == 200:
                    return await response.json()

                if response.status != 503:
                    return None

        except asyncio.TimeoutError:
            print("Isteklo je vrijeme cekanja.")

    print("Nema uspjeha nakon 3 pokusaja.")
    return None

async def test_160_s_ponavljanjem(session):
    url = f"{BASE_URL}/kamere/PU-01/ocitanje"

    async def jedan_zahtjev():
        prvi_status = None

        for pokusaj in range(1, 4):
            params = {
                "interval": INTERVAL,
                "scenarij": "normalno",
                "pokusaj": pokusaj,
            }

            try:
                async with session.get(url, params=params) as response:
                    await response.read()
                    status = response.status
                    retry_after = response.headers.get("Retry-After")

                if prvi_status is None:
                    prvi_status = status

                if status != 429 or pokusaj == 3:
                    return prvi_status, status

                # Response is closed before waiting.
                cekanje = float(retry_after)
                print(f"HTTP 429 - cekanje {cekanje} s")
                await asyncio.sleep(cekanje)

            except asyncio.TimeoutError:
                return prvi_status, "timeout"
            except aiohttp.ClientError:
                return prvi_status, "network_error"
            except (TypeError, ValueError):
                return prvi_status, "invalid_retry_after"

    rezultati = await asyncio.gather(
        *(jedan_zahtjev() for _ in range(160))
    )

    prvi_200 = sum(prvi == 200 for prvi, zadnji in rezultati)
    prvi_429 = sum(prvi == 429 for prvi, zadnji in rezultati)
    oporavljeni = sum(
        prvi == 429 and zadnji == 200
        for prvi, zadnji in rezultati
    )
    ukupno_uspjesnih = sum(
        zadnji == 200 for prvi, zadnji in rezultati
    )

    print(f"Prvi pokusaj HTTP 200: {prvi_200}")
    print(f"Prvi pokusaj HTTP 429: {prvi_429}")
    print(f"Naknadno uspjeli nakon 429: {oporavljeni}")
    print(f"Ukupno uspjesnih: {ukupno_uspjesnih}")
    print(f"Ukupno neuspjesnih: {len(rezultati) - ukupno_uspjesnih}")

async def main():
    email = input("UNIPU email: ")
    lozinka = getpass("Lozinka: ")

    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=160), timeout=aiohttp.ClientTimeout(total=10)) as session:
        async with session.post(
            f"{BASE_URL}/auth/login",
            json={"unipu_email": email, "lozinka": lozinka},
        ) as response:
            response.raise_for_status()
            prijava = await response.json()

        session.headers["Authorization"] = f"Bearer {prijava['access_token']}"

        async with session.get(f"{BASE_URL}/kamere") as response:
            response.raise_for_status()
            kamere = await response.json()

        for kamera in kamere:
            print(f"{kamera['kamera_id']}: {kamera['grad']}, {kamera['ulaz']}")

        print(f"\nInterval: {INTERVAL}")
        print(f"{'Nacin dohvata':<25} {'Trajanje (s)':>12} {'Uspjesna ocitanja':>18}")

        for limit in (1, 2, 6):
            pocetak = perf_counter()
            rezultati = await sekvencijalno(session, kamere) if limit == 1 else await konkurentno(session, kamere, limit)
            trajanje = perf_counter() - pocetak
            uspjesna = sum(r is not None for r in rezultati)
            naziv = "Sekvencijalno" if limit == 1 else f"Konkurentno, najvise {limit}"
            print(f"{naziv:<25} {trajanje:>12.3f} {uspjesna:>18}")

        print("##############################################")
        print("\nZadatak 2 - automatski retry:")
        print("##############################################")
        print("\nPU-02 - timeout i backoff:")
        rezultat = await dohvati_s_ponavljanjem(session, "PU-02")
        print(rezultat)
        print("\nRO-02 - timeout i backoff:")
        rezultat = await dohvati_s_ponavljanjem(session, "RO-02")
        print(rezultat)
        print("\n160 konkurentnih zahtjeva - s retryjem:")
        await test_160_s_ponavljanjem(session)




if __name__ == "__main__":
    asyncio.run(main())
