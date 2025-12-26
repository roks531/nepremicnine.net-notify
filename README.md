# Nepremicnine.net obvestila

Skripta pobira nove oglase na [nepremicnine.net](https://www.nepremicnine.net) za več iskalnih URL-jev in pošilja obvestila prek Telegrama ali e-pošte (npr. Gmail).

## Zahteve
- Python 3.10+
- [uv](https://github.com/astral-sh/uv) za upravljanje odvisnosti (ali `pip`)
- Nameščen Firefox za Playwright (`uv run playwright install firefox`)

## Namestitev
1) Po želji: `cp .env.example .env` in izpolni podatke.

2) Namesti odvisnosti:
   - z `uv`: `uv sync`
   - ali s `pip`: `pip install -r requirements.txt` (ali `pip install .`)
   
3) Namesti Playwright brskalnik:
   - z `uv`: `uv run playwright install firefox`
   - ali s `pip`: `python -m playwright install firefox`
   - Ubuntu paketi (če manjkajo knjižnice):  
     `sudo apt-get install -y libnss3 libxss1 libasound2 libatk1.0-0 libatk-bridge2.0-0 libdrm2 libxkbcommon0 libx11-xcb1 libxcb-dri3-0 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 libgtk-3-0`

## Konfiguracija (.env)
- `SEARCH_URLS` – več URL-jev loči z vejico ali novo vrstico (npr. iskanje po krajih).
- `LINKS_FILE` – pot do CSV za sledljenje videnim oglasom (privzeto `links.csv`).
- `MAX_PAGES` – koliko strani se pregleda na posamezen URL.
- `SCRAPE_DELAY_MIN` / `SCRAPE_DELAY_MAX` – naključni zamik med zahtevki (sekunde).
- `SCRAPE_TIMEOUT_MS` – timeout za nalaganje strani v Playwright (privzeto 45000 ms).
- `SCRAPE_RETRIES` – koliko ponovitev na stran ob timeout-u (privzeto 2).
- `TELEGRAM_ENABLED` – `true/false`, ali pošiljamo na Telegram.
- `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID` – podatki Telegram bota.
- `EMAIL_ENABLED` – `true/false`, ali pošiljamo e-pošto.
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USERNAME`, `EMAIL_PASSWORD`, `EMAIL_FROM`, `EMAIL_TO` – SMTP nastavitve; pri Gmailu uporabi “App password”.
  - Za Gmail je obvezna dvofaktorska avtentikacija in “App password”: v Google računu odpri https://myaccount.google.com/apppasswords, ustvari geslo in ga vpiši kot `EMAIL_PASSWORD`.

## Zagon
```bash
uv run python nepremicnine_parse.py
```
Skripta:
- pridobi povezave za vse `SEARCH_URLS`,
- primerja s `LINKS_FILE`,
- pošlje obvestila za nove oglase (Telegram/e-pošta) ter posodobi CSV.

## Opombe
- `links.csv` naj bo v `.gitignore`, ker vsebuje osebne podatke o tem, kaj si že videl.
- Za redno preverjanje uporabi cron/systemd (npr. vsakih 30 minut).

## Samodejni zagon
- Linux (cron primer, vsako polno uro):
  ```
  0 * * * * cd /home/uporabnik && /usr/bin/python3 /home/uporabnik/nepremicnine_parse.py >> /home/uporabnik/cron.log 2>&1
  ```
  Po potrebi popravi poti in uporabi `uv run python ...` ali virtualno okolje.
- Windows (Task Scheduler):
  1. Odpri Task Scheduler → Create Basic Task.
  2. Trigger: Daily/Hourly po želji.
  3. Action: Start a program → `python.exe` ali `uv.exe`.
  4. Argumenti: `C:\\pot\\do\\nepremicnine_parse.py`
  5. Start in (opcijsko): mapa projekta.
