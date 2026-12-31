"""What a dataset of files has read, so that the next build reads only what is different."""

from pydantic import BaseModel


class FileCount(BaseModel):
    """What a build did with the files at the place of a dataset."""

    read: int = 0
    kept: int = 0
    """The rows of these files come from the snapshot before."""
    gone: int = 0
    """Files that were there before. Their rows are left out."""


class Reading(BaseModel):
    way: str
    """The hash of how the files were read. Rows that were read in another way are of no use."""
    files: dict[str, str]
    """Each file as its path in the connection, with its size and its time or ETag."""
    count: FileCount = FileCount()
