from os import path
from pathlib import Path
from slide_managers import MiraxSlideManager, SlideManagerFactory
from openslide import OpenSlide

def anonymize_slide(slide_path:Path, new_slide_name:str, label_info:dict[str,str])->None:
    factory: SlideManagerFactory = SlideManagerFactory()
    slide_manager = factory.create_manager(path=slide_path, format="mrxs")
    # slide_manager: MiraxSlideManager = MiraxSlideManager(path=slide_path, format="mrxs")
    
    print(f"The loaded slide's current name is {slide_manager.model.slide_name}")
    slide_manager.anonymize(new_slide_name=new_slide_name, label_info=label_info)

    print(f"The slide has been anonymized and is now called {slide_manager.model.slide_name}")

def main():
    slide_path = Path("/home/nikhil/Projects/anonslide/WSI/CMU-2/CMU-2.mrxs")
    new_name = "UK_4_A1"
    label_info: dict[str,str] = {
        "Case": "UK_4",
        "Block": "A1",
        "Stain": "H&E"
    }
    anonymize_slide(slide_path, new_slide_name=new_name, label_info=label_info)
    print(f"{slide_path.with_stem(new_name)}")

    slide: OpenSlide = OpenSlide(slide_path.with_stem(new_name))
    print(f"Openslide detected slide properties are: {slide.properties}")



if __name__ == "__main__":
    main()
