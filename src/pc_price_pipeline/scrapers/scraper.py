from abc import ABC, abstractmethod
from typing import ClassVar, Iterator, Any


class Scraper(ABC):
    # key into Category.listings: which of a category's urls this scraper handles
    retailer: ClassVar[str]

    @abstractmethod
    def fetch_response(self, category: str, url: str) -> Iterator[dict[str, Any]]:
        """Yields one dict per listing on url (following pagination), in the raw prices schema."""
