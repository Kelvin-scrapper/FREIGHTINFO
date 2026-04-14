"""
scraper.py — BTS Anchored Containership data fetcher
Dataset : FREIGHTINFO_MARAD
Source  : https://www.bts.gov/freight-indicators#anchored-offshore
"""

import logging
import os
import time

import pandas as pd

log = logging.getLogger(__name__)

PAGE_URL = "https://www.bts.gov/freight-indicators#anchored-offshore"

_STEALTH = """
    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
    Object.defineProperty(navigator, 'plugins',   {get: () => [1, 2, 3, 4, 5]});
    Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
    window.chrome = {runtime: {}};
"""


def fetch_data(downloads_dir: str = "downloads") -> pd.DataFrame:
    """
    Download the anchored-containership crosstab from BTS via headless Chrome.
    Raw file is saved to downloads_dir; returns a parsed DataFrame.

    Tableau iframe sequence (codegen-recorded):
      iframe[title="Embedded Media"] nth(5)
        → click "Number of Containerships"
        → click Visualization controls toolbar
        → click Download → Crosstab → Download Crosstab → Download
    """
    from playwright.sync_api import sync_playwright

    os.makedirs(downloads_dir, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx = browser.new_context(
            accept_downloads=True,
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1920, "height": 1080},
        )
        ctx.add_init_script(_STEALTH)
        page = ctx.new_page()

        log.info("[scraper] Loading page…")
        page.goto(PAGE_URL, wait_until="domcontentloaded", timeout=90_000)
        page.wait_for_selector(
            'iframe[title="Embedded Media"]', state="attached", timeout=60_000
        )
        time.sleep(5)  # allow all Tableau iframes to initialise

        f = page.frame_locator('iframe[title="Embedded Media"]').nth(5)

        f.get_by_text("Number of Containerships").click(timeout=15_000)
        time.sleep(1)

        f.get_by_role("toolbar", name="Visualization controls").click(timeout=10_000)
        time.sleep(1)

        f.get_by_role("button", name="Download").click(timeout=10_000)
        time.sleep(1)

        f.get_by_text("Crosstab").click(timeout=10_000)
        time.sleep(1)

        with page.expect_download(timeout=30_000) as dl_info:
            f.get_by_label("Download Crosstab").get_by_role(
                "button", name="Download"
            ).click(timeout=10_000)

        download = dl_info.value
        fname = download.suggested_filename or "bts_crosstab.csv"
        dest = os.path.join(downloads_dir, fname)
        download.save_as(dest)
        log.info("[scraper] Downloaded → %s", dest)

        browser.close()

    if dest.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(dest, header=None)
    return pd.read_csv(dest, header=None)
