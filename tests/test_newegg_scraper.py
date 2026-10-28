import pytest
import pandas as pd
from pathlib import Path
from unittest.mock import patch
from bs4 import BeautifulSoup
from pc_price_pipeline.scrapers.newegg.newegg_scraper_curl import (
    NeweggBlockedError,
    NeweggCurlScraper,
)

SCRAPER_MODULE = "pc_price_pipeline.scrapers.newegg.newegg_scraper_curl"
SSD_HTML = (Path(__file__).parent / "test_assets" / "newegg_internal_ssds.html").read_text(encoding="utf-8")
LISTING_URL = "https://www.newegg.ca/p/pl?N=100011700%204814%208000"


def soup(html=SSD_HTML):
    return BeautifulSoup(html, "html.parser")


# ---- Parsing: a saved listing page, no network ----

def test_reads_each_product_once():
    items = soup().select_one("body").select(".goods-container[data-itemnumber]")

    assert len(items) == 4


def test_extracts_name_price_and_url():
    scraper = NeweggCurlScraper()
    first = scraper._parse_item(soup().select_one(".goods-container"))

    assert first["raw_name"].startswith("Kingston NV3 M.2 2280 1TB")
    assert first["raw_price"] == 199.97
    assert first["source_url"].startswith("https://www.newegg.ca/kingston-1tb-snv3s")


def test_prices_are_all_positive():
    scraper = NeweggCurlScraper()
    rows = [scraper._parse_item(item) for item in soup().select(".goods-container")]

    assert all(row["raw_price"] > 0 for row in rows)


def test_item_without_a_title_is_skipped():
    item = soup('<div class="goods-container"><div class="goods-price-current">$1</div></div>').div

    assert NeweggCurlScraper()._parse_item(item) is None


def test_item_without_a_price_defaults_to_zero():
    html = '<div class="goods-container"><a class="goods-title" href="/p"> Thing </a></div>'
    row = NeweggCurlScraper()._parse_item(soup(html).div)

    assert row == {"raw_name": "Thing", "raw_price": 0.0, "source_url": "/p"}


def test_price_with_thousands_separator():
    html = (
        '<div class="goods-container"><a class="goods-title" href="/p">Thing</a>'
        '<div class="goods-price-current"><strong>1,129</strong><sup>.99</sup></div></div>'
    )

    assert NeweggCurlScraper()._parse_item(soup(html).div)["raw_price"] == 1129.99


def test_total_pages_comes_from_the_pagination_count():
    assert NeweggCurlScraper._total_pages(soup()) == 7


def test_total_pages_is_one_without_a_pagination_bar():
    assert NeweggCurlScraper._total_pages(soup("<html><body>No bar</body></html>")) == 1


# ---- fetch_response: pagination, delays, retries and block handling, with a fake session ----

class FakeResponse:
    def __init__(self, text=SSD_HTML, status_code=200, url=LISTING_URL):
        self.text = text
        self.status_code = status_code
        self.url = url


class FakeSession:
    """Stands in for curl_cffi's Session; serves queued responses and records each request."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, url, headers=None):
        self.requests.append((url, headers))
        return self.responses.pop(0)


def page_html(page, pages):
    marker = "<strong>1<!-- -->/<!-- -->7</strong>"
    assert marker in SSD_HTML, "fixture pagination markup changed"
    return SSD_HTML.replace(marker, f"<strong>{page}<!-- -->/<!-- -->{pages}</strong>")


@pytest.fixture
def scraper():
    return NeweggCurlScraper(page_delay=(0, 0), backoff_base=0)


@pytest.fixture
def run(scraper):
    """Runs fetch_response against queued responses; returns (rows, session, sleep mock)."""

    def _run(responses, scraper=scraper):
        session = FakeSession(responses)
        with patch(f"{SCRAPER_MODULE}.requests.Session", return_value=session), \
             patch(f"{SCRAPER_MODULE}.time.sleep") as sleep:
            rows = list(scraper.fetch_response("SSD", LISTING_URL))
        return rows, session, sleep

    return _run


def test_fetch_response_follows_pagination_and_tags_rows(run):
    rows, session, _ = run([FakeResponse(page_html(1, 2)), FakeResponse(page_html(2, 2))])

    assert len(rows) == 8
    assert len(session.requests) == 2
    for row in rows:
        assert row["store"] == "Newegg"
        assert row["category"] == "SSD"
        assert row["scraped_at"].tzinfo is not None
        assert isinstance(row["scraped_at"], pd.Timestamp)


def test_fetch_response_requests_a_large_page_size_and_numbers_pages(run):
    _, session, _ = run([FakeResponse(page_html(1, 2)), FakeResponse(page_html(2, 2))])
    first, second = (url for url, _ in session.requests)

    assert first == f"{LISTING_URL}&PageSize=96"
    assert second == f"{LISTING_URL}&PageSize=96&page=2"


def test_fetch_response_sends_the_first_url_as_referer_on_later_pages(run):
    _, session, _ = run([FakeResponse(page_html(1, 2)), FakeResponse(page_html(2, 2))])

    assert session.requests[0][1] is None
    assert session.requests[1][1] == {"Referer": f"{LISTING_URL}&PageSize=96"}


def test_fetch_response_waits_between_pages_but_not_before_the_first(run):
    _, _, sleep = run([FakeResponse(page_html(i, 3)) for i in (1, 2, 3)])

    assert sleep.call_count == 2


def test_page_delay_is_configurable(run):
    _, _, sleep = run([FakeResponse(page_html(1, 2)), FakeResponse(page_html(2, 2))],
                      scraper=NeweggCurlScraper(page_delay=(5, 5)))

    sleep.assert_called_once_with(5)


def test_fetch_response_stops_when_a_later_page_has_no_listings(run):
    rows, _, _ = run([FakeResponse(page_html(1, 3)), FakeResponse("<html><body>empty</body></html>")])

    assert len(rows) == 4


def test_fetch_response_raises_with_a_summary_when_the_first_page_has_no_listings(run, tmp_path):
    with patch(f"{SCRAPER_MODULE}.tempfile.gettempdir", return_value=str(tmp_path)):
        with pytest.raises(NeweggBlockedError, match="no listings") as error:
            run([FakeResponse("<html><head><title>Oops</title></head><body>nothing</body></html>")])

    assert "'Oops'" in str(error.value)
    assert len(list(tmp_path.glob("newegg_unexpected_page_*.html"))) == 1


def test_fetch_response_raises_on_a_cloudflare_challenge(run):
    challenge = FakeResponse("<title>Just a moment...</title>", status_code=403)

    with pytest.raises(NeweggBlockedError, match="Cloudflare"):
        run([challenge])


def test_fetch_response_retries_transient_errors_with_backoff(run):
    rows, session, sleep = run([FakeResponse("", status_code=503), FakeResponse("", status_code=429),
                                FakeResponse(page_html(1, 1))],
                               scraper=NeweggCurlScraper(page_delay=(0, 0), backoff_base=1))

    assert len(rows) == 4
    assert len(session.requests) == 3
    assert sleep.call_count == 2


def test_fetch_response_gives_up_after_max_retries(run):
    scraper = NeweggCurlScraper(max_retries=2, backoff_base=0)

    with pytest.raises(RuntimeError, match="HTTP 500"):
        run([FakeResponse("", status_code=500) for _ in range(3)], scraper=scraper)


def test_fetch_response_does_not_retry_client_errors(run):
    with pytest.raises(RuntimeError, match="HTTP 404"):
        run([FakeResponse("", status_code=404)])
