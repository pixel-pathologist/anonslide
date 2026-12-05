from abc import ABC, abstractmethod, abstractproperty

#TODO: Implement the factory method to route the instantiation to the correct slide manager

class SlideManager(ABC):

    slide_format:str
    """
    Class property that should return the format that the manager class handles
    This format string ideally should match the corresponding openslide.
    """


    @abstractmethod
    def __init__(self, **info) -> None: 
        """
        **info typically will expect two base arguments:
        path: string to the file path
        format: format of the file
        """
        ...

    @abstractmethod
    def slide_info(self) -> None: ...

    @abstractmethod
    def anonymize(self, new_slide_name:str, label_info: dict[str, str]) -> None:
        """
        Takes in a dictionary of [str, str] pairs.
        This dictionary will be used to construct the slide label.
        The order of key, value pairs in the dictionary is reflected top-down in the created 
        label. 
        It is probably best to limit the amount of information provided in this dictionary to a maximum of four items.
        An example dict may look like this:
        {
            "case"  : "Case_1"
            "block" : "A1"
            "stain" : "H&E"
        }

        Capitalisation will be handled automatically.
        If you pass in a blank dictionary, the output label patched into the slide will also be blank.



        """
        ...
