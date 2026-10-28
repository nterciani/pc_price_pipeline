import time
import random
import pandas as pd
from typing import Iterator, Dict, Any
from playwright.sync_api import sync_playwright
from pc_price_pipeline.scrapers.scraper import Scraper
from pc_price_pipeline.scrapers.newegg.newegg_listing_page import NeweggListingPage


class NeweggScraper(Scraper):
    retailer = "newegg"

    def __init__(self, page_delay: tuple[float, float] = (60.0, 120.0)):
        """page_delay is the (min, max) seconds to wait before requesting each further page."""
        self.page_delay = page_delay

    def fetch_response(self, category: str, url: str) -> Iterator[Dict[str, Any]]:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                listing_page = NeweggListingPage(browser.new_page())
                listing_page.navigate(url)
                yield from self._get_listings_per_page(category, listing_page)
            finally:
                browser.close()

    def _get_listings_per_page(self, category: str, listing_page: NeweggListingPage) -> Iterator[Dict[str, Any]]:
        while True:
            for row in listing_page.extract_current_page_attributes():
                yield {**row, "store": "Newegg", "category": category, "scraped_at": pd.Timestamp.now(tz="UTC")}

            if not listing_page.has_next_page():
                break

            time.sleep(random.uniform(*self.page_delay))
            listing_page.go_to_next_page()
