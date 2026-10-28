import re
import time
import random
import hashlib
import tempfile
import pandas as pd
from pathlib import Path
from curl_cffi import requests
from urllib.parse import urlencode
from bs4 import BeautifulSoup, Tag
from typing import Iterator, Dict, Any
from pc_price_pipeline.scrapers.scraper import Scraper

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-CA,en-US;q=0.9,en;q=0.8",
    "Upgrade-Insecure-Requests": "1",
}
RETRY_STATUSES = {429, 500, 502, 503, 504}
# Newegg's listing grid; "Page 1/7" is rendered by .plp-pagination-count
ITEM_SELECTOR = ".goods-container[data-itemnumber]"
PAGE_SIZE = 96
PAGE_COUNT_PATTERN = re.compile(r"(\d+)\s*/\s*(\d+)")


class NeweggBlockedError(RuntimeError):
    """Newegg answered with a bot challenge instead of the listing."""


class NeweggCurlScraper(Scraper):
    retailer = "newegg"

    def __init__(
        self,
        page_delay: tuple[float, float] = (20.0, 40.0),
        max_retries: int = 3,
        backoff_base: float = 30.0,
    ):
        """page_delay is the (min, max) seconds to wait before requesting each further page."""
        self.page_delay = page_delay
        self.max_retries = max_retries
        self.backoff_base = backoff_base

    def fetch_response(self, category: str, url: str) -> Iterator[Dict[str, Any]]:
        # one session per listing keeps cookies and the TLS fingerprint consistent across pages
        # every listing url already carries a query string, so extra params can be appended with "&"
        url = f"{url}&{urlencode({'PageSize': PAGE_SIZE})}"
        with requests.Session(impersonate="chrome", headers=HEADERS, timeout=30) as session:
            soup = self._get_soup(session, url)
            if soup.select_one(ITEM_SELECTOR) is None:
                raise NeweggBlockedError(self._describe_unexpected_page(url, soup))
            total_pages = self._total_pages(soup)

            for page_number in range(1, total_pages + 1):
                if page_number > 1:
                    time.sleep(random.uniform(*self.page_delay))
                    soup = self._get_soup(session, f"{url}&page={page_number}", referer=url)

                items = soup.select(ITEM_SELECTOR)
                if not items:
                    break

                for item in items:
                    row = self._parse_item(item)
                    if row is not None:
                        yield {**row, "store": "Newegg", "category": category, "scraped_at": pd.Timestamp.now(tz="UTC")}

    def _get_soup(self, session: requests.Session, url: str, referer: str | None = None) -> BeautifulSoup:
        headers = {"Referer": referer} if referer else None
        for attempt in range(self.max_retries + 1):
            response = session.get(url, headers=headers)
            if self._is_challenge(response):
                raise NeweggBlockedError(f"Blocked by Cloudflare bot check (HTTP {response.status_code}) at {url}")
            if response.status_code not in RETRY_STATUSES:
                break
            if attempt < self.max_retries:
                time.sleep(self.backoff_base * 2 ** attempt + random.uniform(0, 5))

        if response.status_code != 200:
            raise RuntimeError(f"Failed to fetch {url}: HTTP {response.status_code}")
        self._last_response = response
        return BeautifulSoup(response.text, "html.parser")

    def _describe_unexpected_page(self, url: str, soup: BeautifulSoup) -> str:
        """Summarise a 200 page with no listings, and keep the raw HTML for inspection."""
        response = self._last_response
        title = soup.title.get_text().strip() if soup.title else "(no title)"
        body = " ".join(soup.get_text().split())[:300]
        dump = Path(tempfile.gettempdir()) / f"newegg_unexpected_page_{hashlib.sha1(url.encode()).hexdigest()[:8]}.html"
        dump.write_text(response.text, encoding="utf-8")
        return (
            f"Page at {url} has no listings. HTTP {response.status_code}, final url {response.url}, "
            f"title {title!r}, {len(response.text)} bytes, text starts {body!r}. Full HTML saved to {dump}"
        )

    @staticmethod
    def _is_challenge(response: requests.Response) -> bool:
        return response.status_code in (403, 503) and (
            "Just a moment" in response.text or "cf-chl" in response.text
        )

    @staticmethod
    def _total_pages(soup: BeautifulSoup) -> int:
        # pagination text reads like "Page 1/7"; listings with a single page have no pagination bar
        page_info = soup.select_one(".plp-pagination-count")
        match = PAGE_COUNT_PATTERN.search(page_info.get_text()) if page_info else None
        return int(match.group(2)) if match else 1

    def _parse_item(self, item: Tag) -> Dict[str, Any] | None:
        title = item.select_one("a.goods-title")
        if title is None:
            return None
        return {
            "raw_name": title.get_text().strip(),
            "raw_price": self._parse_price(item),
            "source_url": title.get("href"),
        }

    @staticmethod
    def _parse_price(item: Tag) -> float:
        price = item.select_one(".goods-price-current")
        if price is None or price.strong is None:
            return 0.0
        dollars = price.strong.get_text().replace(",", "")
        cents = price.sup.get_text() if price.sup else ""
        try:
            return float(dollars + cents)
        except ValueError:
            return 0.0
