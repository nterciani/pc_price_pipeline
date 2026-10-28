import google.auth
import pandas as pd
from pandas_gbq import read_gbq
from google.cloud import bigquery
from dagster import ConfigurableResource


class BigQueryResource(ConfigurableResource):
    """
    Connection details for the star-schema dataset. Credentials are resolved when a
    method is called, not at import time, so importing the package never needs GCP.
    """
    project_id: str
    dataset: str = "pc_part_prices_star"

    def table(self, name: str) -> str:
        """Fully qualified id for a table in the star dataset."""
        return f"{self.dataset}.{name}"

    def client(self) -> bigquery.Client:
        return bigquery.Client(project=self.project_id)

    def credentials(self):
        credentials, _ = google.auth.default()
        return credentials

    def read(self, query: str) -> pd.DataFrame:
        return read_gbq(query, project_id=self.project_id, credentials=self.credentials())
