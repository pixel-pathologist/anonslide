
from inspect import getmembers, isabstract, isclass

from .slide_manager import SlideManager

import anonslide.formats.mirax as slide_managers

class SlideManagerFactory:

    implementations = {}

    def __init__(self) -> None:
        self.load_implementations()
        print(self.implementations)

    def load_implementations(self) -> None:
        members = getmembers(slide_managers, lambda m: isclass(m) and not isabstract(m))
        
        for _name, _type in members:
            print(f"{_name}, {_type}")
            if isclass(_type) and issubclass(_type, SlideManager) and not isabstract(_type):
                self.implementations[_type.slide_format] = _type
                print(f"{self.implementations[_type.slide_format]} for format {_type.slide_format}")

    def create_manager(self, **info) -> SlideManager:
        if "format" in info:
            slide_format = info["format"]
            if slide_format in self.implementations:
                return self.implementations[slide_format](**info)
            else: 
                raise ValueError(f"The {slide_format} format is not currently supported by anonslide")
        else:
            raise ValueError("No format information provided to initialise manager")
