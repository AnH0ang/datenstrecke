import json
from io import BytesIO
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.connections.drivers import BaseDriverConnection
from datenstrecke.engine.connections.fields import Multiline


class BigQuery(BaseDriverConnection):
    """Google BigQuery."""

    secrets: ClassVar[tuple[str, ...]] = ("service_account_key",)
    table_names: ClassVar[str] = r"([a-z][a-z0-9-]*\.)?\w+\.\w+"
    dialect: ClassVar[str] = "bigquery"
    module: ClassVar[str] = "google.cloud.bigquery.dbapi"
    package: ClassVar[str] = "google-cloud-bigquery[bqstorage]"
    type: Literal["bigquery"] = "bigquery"
    project: str = Field(description="Runs and pays for the queries, and holds the tables that name no other project")
    location: str = Field(default="", description="Such as EU. Empty takes the one of the tables that are read")
    service_account_key: Multiline = Field(default="", description="The JSON key. Empty uses the machine's credentials")

    def identity(self) -> str:
        return f"bigquery://{self.project}"

    def client(self) -> Any:
        self.driver()
        from google.cloud.bigquery import Client

        place = {"project": self.project, "location": self.location or None}
        if not self.service_account_key:
            return Client(**place)
        return Client.from_service_account_info(json.loads(self.service_account_key), **place)

    def connect(self) -> Any:
        return self.driver().connect(client=self.client())

    def tables(self) -> list[str]:
        client = self.client()
        return [
            f"{table.dataset_id}.{table.table_id}"
            for item in client.list_datasets()
            for table in client.list_tables(item.reference)
        ]

    def write(self, frame: pl.DataFrame, table: str, mode: str) -> None:
        """A load job costs nothing, and the table changes only when all rows are there."""
        client = self.client()
        from google.cloud.bigquery import LoadJobConfig, ParquetOptions

        parquet = ParquetOptions()
        parquet.enable_list_inference = True
        config = LoadJobConfig(
            source_format="PARQUET",
            write_disposition="WRITE_TRUNCATE" if mode == "replace" else "WRITE_APPEND",
            decimal_target_types=["NUMERIC", "BIGNUMERIC"],
            parquet_options=parquet,
        )
        file = BytesIO()
        frame.write_parquet(file)
        client.load_table_from_file(file, table, rewind=True, job_config=config).result()
