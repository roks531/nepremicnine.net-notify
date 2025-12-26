import asyncio
import os
import random
import smtplib
from datetime import datetime
from email.message import EmailMessage
from urllib.parse import urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from playwright.async_api import TimeoutError, async_playwright

# Nastavitve iz .env datoteke
load_dotenv()


def bool_from_env(key: str, default: bool = False) -> bool:
    """Pretvori vrednost iz .env v bool (sprejemamo true/1/yes/on)."""
    value = os.getenv(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# Globalne nastavitve
SEARCH_URLS = [
    url.strip()
    for url in os.getenv("SEARCH_URLS", "").replace("\n", ",").split(",")
    if url.strip()
]
LINKS_FILE = os.getenv("LINKS_FILE", "links.csv")
MAX_PAGES = int(os.getenv("MAX_PAGES", "10"))
DELAY_MIN = int(os.getenv("SCRAPE_DELAY_MIN", "3"))
DELAY_MAX = int(os.getenv("SCRAPE_DELAY_MAX", "6"))
SCRAPE_TIMEOUT_MS = int(os.getenv("SCRAPE_TIMEOUT_MS", "45000"))
SCRAPE_RETRIES = int(os.getenv("SCRAPE_RETRIES", "2"))

# Telegram nastavitve
TELEGRAM_ENABLED = bool_from_env("TELEGRAM_ENABLED", True)
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# E-pošta nastavitve
EMAIL_ENABLED = bool_from_env("EMAIL_ENABLED", False)
EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_USERNAME = os.getenv("EMAIL_USERNAME", "")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", EMAIL_USERNAME)
EMAIL_TO = [
    addr.strip()
    for addr in os.getenv("EMAIL_TO", "").replace("\n", ",").split(",")
    if addr.strip()
]

async def fetch_links_from_page(browser, target_url: str, base_url: str) -> list[str]:
    """Pridobi vse povezave z enega seznama oglasov (Playwright)."""
    page = await browser.new_page()
    page.set_default_navigation_timeout(SCRAPE_TIMEOUT_MS)
    try:
        await page.goto(target_url, timeout=SCRAPE_TIMEOUT_MS)
        await page.wait_for_load_state("networkidle", timeout=SCRAPE_TIMEOUT_MS)
        await asyncio.sleep(random.randint(DELAY_MIN, DELAY_MAX))
        soup = BeautifulSoup(await page.content(), "html.parser")
        anchors = soup.find_all("a", class_="url-title-d")
        links = []
        for anchor in anchors:
            href = anchor.get("href")
            if not href:
                continue
            links.append(href if href.startswith("http") else base_url + href)
        return links
    finally:
        await page.close()


async def scrape_search(browser, search_url: str) -> set[str]:
    """Pregleda paginirane strani za en iskalni URL (Playwright)."""
    parsed = urlparse(search_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    query = f"?{parsed.query}" if parsed.query else ""
    page_number = 1
    collected: set[str] = set()

    while page_number <= MAX_PAGES:
        target_url = (
            search_url
            if page_number == 1
            else f"{base_url}/oglasi/{page_number}/{query}"
        )
        print(f"Pridobivam stran {page_number} za {search_url} ...")

        links: list[str] = []
        for attempt in range(1, SCRAPE_RETRIES + 1):
            try:
                links = await fetch_links_from_page(browser, target_url, base_url)
                break
            except TimeoutError as exc:
                print(
                    f"Timeout ({SCRAPE_TIMEOUT_MS} ms) na {target_url} "
                    f"(poskus {attempt}/{SCRAPE_RETRIES}): {exc}"
                )
                if attempt == SCRAPE_RETRIES:
                    links = []
                else:
                    await asyncio.sleep(2)
            except Exception as exc:
                print(f"Napaka na {target_url}: {exc}")
                links = []
                break

        if not links:
            break
        collected.update(links)
        page_number += 1

    return collected


async def scrape_nepremicnine_links(search_urls: list[str]) -> set[str]:
    """Zbere povezave za več iskalnih URL-jev (Playwright)."""
    all_links: set[str] = set()
    if not search_urls:
        print("Nastavi SEARCH_URLS v .env (seznam URL-jev, ločenih z vejico).")
        return all_links

    async with async_playwright() as p:
        browser = await p.firefox.launch(headless=True)
        for search_url in search_urls:
            try:
                links = await scrape_search(browser, search_url)
                all_links.update(links)
            except Exception as exc:
                print(f"Napaka pri branju {search_url}: {exc}")
        await browser.close()

    return all_links


def load_previous_links() -> set[str]:
    """Prebere lokalno datoteko s prejšnjimi povezavami."""
    if os.path.exists(LINKS_FILE):
        df = pd.read_csv(LINKS_FILE)
        return set(df["link"].tolist())
    return set()


def save_links(links: set[str]) -> None:
    """Shrani vse trenutno znane povezave v CSV."""
    pd.DataFrame(sorted(links), columns=["link"]).to_csv(LINKS_FILE, index=False)


def send_telegram_message(new_links: list[str]) -> None:
    """Pošlje obvestilo na Telegram, če so vklopljena."""
    if not TELEGRAM_ENABLED:
        print("Telegram obvestila so izklopljena.")
        return

    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Manjkajo TELEGRAM_TOKEN ali TELEGRAM_CHAT_ID.")
        return

    if not new_links:
        print("Ni novih povezav za pošiljanje na Telegram.")
        return

    api_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    message = (
        "<b>🏠 Novi oglasi na nepremicnine.net</b>\n"
        f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    )
    for i, link in enumerate(new_links, 1):
        message += f"{i}. <a href=\"{link}\">{link}</a>\n"

    response = requests.post(
        api_url,
        data={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=10,
    )

    if response.ok:
        print("Telegram obvestilo poslano.")
    else:
        print(f"Telegram obvestilo ni uspelo: {response.text}")


def send_email_notification(new_links: list[str]) -> None:
    """Pošlje obvestilo po e-pošti, če so vklopljena."""
    if not EMAIL_ENABLED:
        print("E-poštna obvestila so izklopljena.")
        return

    if not (EMAIL_USERNAME and EMAIL_PASSWORD and EMAIL_TO):
        print("Manjkajo EMAIL_USERNAME, EMAIL_PASSWORD ali EMAIL_TO.")
        return

    msg = EmailMessage()
    msg["Subject"] = "Novi oglasi na nepremicnine.net"
    msg["From"] = EMAIL_FROM
    msg["To"] = ", ".join(EMAIL_TO)
    body = [
        "Novi oglasi:",
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "",
    ]
    for i, link in enumerate(new_links, 1):
        body.append(f"{i}. {link}")
    msg.set_content("\n".join(body))

    try:
        with smtplib.SMTP(EMAIL_HOST, EMAIL_PORT) as server:
            server.starttls()
            server.login(EMAIL_USERNAME, EMAIL_PASSWORD)
            server.send_message(msg)
        print("E-poštno obvestilo poslano.")
    except Exception as exc:
        print(f"E-poštno obvestilo ni uspelo: {exc}")


def send_notifications(new_links: list[str]) -> None:
    """Upravljanje vseh obvestil."""
    send_telegram_message(new_links)
    send_email_notification(new_links)


async def main():
    """Glavni tok: prebere nove oglase in pošlje obvestila."""
    current_links = await scrape_nepremicnine_links(SEARCH_URLS)
    old_links = load_previous_links()
    new_links = sorted(current_links - old_links)

    if new_links:
        print(f"Najdenih {len(new_links)} novih oglasov.")
        send_notifications(new_links)
        save_links(current_links)
    else:
        print("Ni novih oglasov.")


if __name__ == "__main__":
    asyncio.run(main())
