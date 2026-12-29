"""Tables that are made of files: Delta, Iceberg and Lance. Any other file is read by the engine itself."""

from abc import ABC, abstractmethod
from typing import Any, Literal

import polars as pl

from datenstrecke.connections.base import BaseConnection, Entry, given
from datenstrecke.connections.place import Place
from datenstrecke.errors import DefinitionError


class BaseLake(BaseConnection, ABC):
    """A folder or a bucket with such tables."""

    @abstractmethod
    def base(self) -> str:
        """The URL or directory that paths are relative to."""

    def storage(self) -> dict[str, str] | None:
        """The credentials under the names that Polars has for them. None looks for the ones of the machine."""
        return None

    def locate(self, place: Place) -> str:
        return f"{self.base().rstrip('/')}/{place.path}"

    def scan(self, place: Place) -> pl.LazyFrame:
        if place.format not in ("delta", "iceberg", "lance"):
            raise DefinitionError(f"{place.format} files are read by the engine itself", field="format")
        return getattr(pl, f"scan_{place.format}")(self.locate(place), storage_options=self.storage(), **place.options)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        path, options = self.locate(place), {"storage_options": self.storage()}
        if place.mode == "merge" and self.version(place) is not None:
            matched = " AND ".join(f"source.{key} = target.{key}" for key in place.keys)
            merge = {"predicate": matched, "source_alias": "source", "target_alias": "target"}
            merger: Any = frame.sink_delta(path, mode="merge", delta_merge_options=merge, **options)
            merger.when_matched_update_all().when_not_matched_insert_all().execute()
        else:
            mode = "overwrite" if place.mode == "replace" else "append"
            frame.sink_delta(path, mode=mode, **options, **place.options)

    def version(self, place: Place) -> int | None:
        """The version of a Delta table. None when there is no table yet."""
        from deltalake import DeltaTable
        from deltalake.exceptions import TableNotFoundError

        try:
            return DeltaTable(self.locate(place), storage_options=self.storage()).version()
        except TableNotFoundError:
            return None

    def state(self, place: Place) -> str:
        return f"version {self.version(place)}"

    def browse(self, prefix: str = "") -> list[Entry]:
        raise DefinitionError("Files are listed by the engine itself")


class Local(BaseLake):
    type: Literal["local"] = "local"
    root: str

    def base(self) -> str:
        return self.root


class S3(BaseLake):
    type: Literal["s3"] = "s3"
    bucket: str
    region: str = ""
    endpoint_url: str = ""
    access_key_id: str = ""
    secret_access_key: str = ""

    def base(self) -> str:
        return f"s3://{self.bucket}"

    def storage(self) -> dict[str, str] | None:
        found = given(
            aws_access_key_id=self.access_key_id,
            aws_secret_access_key=self.secret_access_key,
            aws_region=self.region,
            aws_endpoint_url=self.endpoint_url,
            aws_allow_http="true" if self.endpoint_url.startswith("http://") else "",
        )
        return found or None


class Gcs(BaseLake):
    type: Literal["gcs"] = "gcs"
    bucket: str
    service_account_key: str = ""

    def base(self) -> str:
        return f"gs://{self.bucket}"

    def storage(self) -> dict[str, str] | None:
        return given(google_service_account_key=self.service_account_key) or None


class Azure(BaseLake):
    type: Literal["azure"] = "azure"
    container: str
    account_name: str
    account_key: str = ""

    def base(self) -> str:
        return f"az://{self.container}"

    def storage(self) -> dict[str, str] | None:
        return given(account_name=self.account_name, account_key=self.account_key)
