"""module_records - the app's door to the module records (R1787).

Everything this app knows about an Atech module is written once, in
agent_kit/modules/<name>.toml, and read by agent_kit/atech_records.py. The
agent kit is a folder of plain modules (the agent's ./check imports them by
name), not a package, so the app reaches it by putting that folder on
sys.path, as product.kit() and build._kit_on_path() do.

    catalog()                 the atech_records module
    column(path, names=None)  {module: value} of every record with that key
    get(name, path, default)  one fact of one module

Plain Python, no Qt, no FreeCAD.
"""
import os
import sys

KIT_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "agent_kit")


def catalog():
    """agent_kit/atech_records (appended to sys.path, never prepended: the
    kit shadows nothing)."""
    if KIT_DIR not in sys.path:
        sys.path.append(KIT_DIR)
    import atech_records
    return atech_records


def column(path, names=None):
    return catalog().column(path, names)


def get(name, path, default=None):
    return catalog().get(name, path, default)
