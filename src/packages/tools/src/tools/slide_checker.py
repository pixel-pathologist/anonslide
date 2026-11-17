from pathlib import Path

from openslide import OpenSlide
from pydantic import BaseModel


class SlideChecker:
    def __init__(self, path: str) -> None:
        """ """
        self.check_path(path)
        if self.path is not None:
            self.format = self.check_format()

        if self.format is not None:
            self.supported = self.check_format_supported()

    def check_path(self, path: str) -> None:
        if Path(path).exists():
            self.path = Path(path)
        else:
            raise ValueError(f"No file exists at {path}")

    def check_format(self) -> str | None:
        return OpenSlide.detect_format(self.path)

    def check_format_supported(self) -> bool:
        """
        Checks if the slide format is supported by anonslide from the initialised slide path
        Args:
            self (Any): Description of self.
        Returns:
            Bool: Description of return value.
        """

        ...

    def load_supported_formats(self) -> None: ...
