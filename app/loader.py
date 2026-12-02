import importlib


def load_class(path: str):
    """Load 'package.module:ClassName' so the team can plug in their own class via env var."""
    module_name, _, cls_name = path.partition(":")
    if not cls_name:
        raise ValueError(f"Expected 'module:Class', got '{path}'")
    return getattr(importlib.import_module(module_name), cls_name)
