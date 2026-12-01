"""Read a web page the way a browser does and return clean markdown."""

from .fetch import Page, read

__all__ = ["Page", "read"]
