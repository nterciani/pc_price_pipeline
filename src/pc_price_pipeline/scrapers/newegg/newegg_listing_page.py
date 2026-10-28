from typing import Generator, Dict, Any
from playwright.sync_api import Page, expect


class NeweggListingPage:
    def __init__(self, page: Page):
        self.page = page
        # .item-container is nested inside .item-cell, so matching both would read every product twice
        self.items_locator = page.locator(".item-cell")
        self.title_locator = ".item-title"
        self.price_locator = "li.price-current"
        # the pagination bar is rendered above and below the grid, so take the first of each
        self.page_info_locator = page.locator("span.list-tool-pagination-text strong").first
        # Newegg disables Next with an "is-disabled" class; it is an <a>, so is_enabled() is always true
        self.next_button_locator = page.locator(".list-tool-pagination a.btn[title='Next']:not(.is-disabled)").first

    def navigate(self, url: str) -> None:
        self.page.goto(url, wait_until="domcontentloaded")
        self.items_locator.first.wait_for()

    def _parse_price(self, item) -> float:
        price = item.locator(self.price_locator)
        if price.count() == 0:
            return 0.0
        dollars = price.locator("strong").first.inner_text().replace(",", "")
        cents = price.locator("sup").first.inner_text() if price.locator("sup").count() else ""
        try:
            return float(dollars + cents)
        except ValueError:
            return 0.0

    def extract_current_page_attributes(self) -> Generator[Dict[str, Any], None, None]:
        for item in self.items_locator.all():
            title = item.locator(self.title_locator).first
            yield {
                "raw_name": title.inner_text().strip(),
                "raw_price": self._parse_price(item),
                "source_url": title.get_attribute("href"),
            }

    def has_next_page(self) -> bool:
        return self.next_button_locator.count() > 0

    def go_to_next_page(self) -> None:
        # Wait on the "1/5" pagination text changing so we never read old items.
        before = self.page_info_locator.inner_text()
        self.next_button_locator.click()
        expect(self.page_info_locator).not_to_have_text(before)
        self.items_locator.first.wait_for()
