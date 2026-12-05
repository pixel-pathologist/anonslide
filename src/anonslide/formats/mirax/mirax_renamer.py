from pathlib import Path

from pydantic import FilePath

from .mirax_slide_model import MiraxSlideModel

# Handles renaming the .mrxs file and associated files of a MIRAX WSI
# Typically this should take place after the slide label has been anonymised

def rename_mrxs_files(slide:MiraxSlideModel, new_name:str) -> MiraxSlideModel | None:
    """Renames the core components of the MIRAX slide:
        - .mrxs file
        - subdirectory containing .dat files and slidedat.ini file
        - .xml file if present

    Args:
        slide:The slide model containing file info for this mirax slide
        new_name: The new file name stem for the slide. 
                  Do not pass in a file extension.
                  Example: "anonymised_case_HE"

    Returns:
        A new MiraxSlideModel object which contains the same slide but with the new name (renamed)

    Take in a miraxslide, rename the associated files and return a new MiraxSlideModel
    """

    #Check that the new files don't already exist
    if already_exists_files(slide.parent_dir_path, new_name, slide.xml_exists):
        print("One or more of the files already exist with the new name provided")
    else:
        new_mrxs_filename = rename_files(slide, new_name)
        return MiraxSlideModel(file_path=new_mrxs_filename, vendor="MIRAX")

def rename_files(slide:MiraxSlideModel, new_name:str) -> Path:
    new_mrxs_filename = slide.file_path.with_stem(new_name)
    new_subdir_filename = slide.sub_dir_path.with_stem(new_name)

    if slide.xml_exists:
        new_xml_filename = slide.xml_file_path.with_stem(new_name)
        slide.xml_file_path.rename(new_xml_filename)

    slide.sub_dir_path.rename(new_subdir_filename)
    slide.file_path.rename(new_mrxs_filename)
    return new_mrxs_filename



def already_exists_files(parent_dir_path:FilePath, name_to_check:str, xml_exists:bool)->bool:
    """
    Takes in a directory and checks if a .mrxs, .xml or subfolder already exist with this name_to_check
    """
    subdir_path = parent_dir_path / f"{name_to_check}"
    mrxs_path = subdir_path.with_suffix(".mrxs")

    if xml_exists:
        xml_path = subdir_path.with_suffix(".xml")
        return subdir_path.exists() & mrxs_path.exists() & xml_path.exists()
    else:
        return subdir_path.exists() & mrxs_path.exists()



def test_rename_file(file_path:str, new_name:str) -> None:
    
    try: 
        file = Path(file_path)
    except:
        print("Not a file path possibly")
        return

    if file.exists():
        if file.match("*.mrxs"):
            prev_file_name = file.name
            new_file = file.with_stem(new_name)
            file.replace(new_file)
            print(f"Renamed {prev_file_name} to {new_file.name}")
        else:
            print("Not a Mirax file")
            return
    else:
        print("Provided file path does not exist")
        return

def main():
    test_file = Path("/home/nikhil/Projects/anonslide/WSI/1 (Copy 2)/UK_2_A1.mrxs")
    slide = MiraxSlideModel(file_path=test_file, vendor="MIRAX")
    slide = rename_mrxs_files(slide, "UK_3_A1")

    print(slide.model_dump_json(indent=2))

if __name__ == "__main__":
    main()


#TODO: write tests
