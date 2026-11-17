from pathlib import Path
from slide_managers import MiraxSlideManager
from openslide import OpenSlide

def anonymize_slide(slide_path:Path, new_slide_name:str, label_info:dict[str,str])->None:
    slide_manager: MiraxSlideManager = MiraxSlideManager(path=slide_path, format="mrxs")
    
    print(f"The loaded slide's current name is {slide_manager.model.slide_name}")
    slide_manager.anonymize(new_slide_name=new_slide_name, label_info=label_info)

    print(f"The slide has been anonymized and is now called {slide_manager.model.slide_name}")

def main():
    slide_path = Path("/home/nikhil/Projects/anonslide/WSI/1 (Copy 2)/UK_1_A1.mrxs")
    new_name = "UK_2_A1"
    label_info: dict[str,str] = {
        "Case": "UK_2",
        "Block": "A1",
        "Stain": "H&E"
    }
    anonymize_slide(slide_path, new_slide_name=new_name, label_info=label_info)
    print(f"{slide_path.with_stem(new_name)}")

    slide: OpenSlide = OpenSlide(slide_path.with_stem(new_name))
    print(f"Openslide detected slide properties are: {slide.properties}")



if __name__ == "__main__":
    main()
