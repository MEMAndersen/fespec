"""Reading and writing specs as JSON."""

from fespec.io.codec import (
    FORMAT_VERSION,
    load_spec,
    save_spec,
    spec_from_dict,
    spec_to_dict,
)

__all__ = ["FORMAT_VERSION", "load_spec", "save_spec", "spec_from_dict", "spec_to_dict"]
