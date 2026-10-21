from os import path
from pathlib import Path

from slide_managers.mrxs_slide_manager import MiraxSlideManager
from mirax import MiraxSlideModel

import time

def replace_label_for_slide(slide_path:Path, info:dict[str,str]) -> None:
    manager: MiraxSlideManager = MiraxSlideManager(path = slide_path, format = "mrxs")
    manager.anonymize(info=info)
    

def main():
    dir_path = "/run/media/nikhil/T7/TRAPCAT Slides (Renamed)"
    slide_paths = list(Path(dir_path).rglob("*.mrxs"))
    for path in slide_paths:
        path_items = path.stem.split("_")
        case = f"{path_items[0]}_{path_items[1]}"
        block = path_items[2]
        stain = path_items[3]
        print(path)
        print(path_items)
        info_dict = {
            "Case": case,
            "Block": block,
            "Stain": stain
        }
        print(info_dict)
        replace_label_for_slide(slide_path=path, info=info_dict)



if __name__ == "__main__":
    start = time.perf_counter()
    main()
    end = time.perf_counter()
    elapsed = end - start
    print(f"Time taken: {elapsed:.6f} seconds")
