from abc import ABC, abstractmethod


class SlideManager(ABC):
    @abstractmethod
    def __init__(self, **info) -> None: ...

    @abstractmethod
    def slide_info(self) -> None: ...

    @abstractmethod
    def anonymize(self, info: dict[str, str]) -> None: ...
