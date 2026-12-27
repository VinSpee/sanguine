"""Writes the .DS_Store that tells Finder how to draw the disk image's window.

Usage: layout.py <folder where the disk image is mounted> <the volume's name>
"""

import os
import sys

from ds_store import DSStore
from mac_alias import Alias

PICTURE = ".background.tiff"

# In points. background.svg is drawn for exactly this picture size and these icon centers.
PICTURE_SIZE = (660, 500)
# Finder counts the title bar in the window's height and draws the picture below it.
TITLE_BAR = 28
ICON = 96
LABEL = 12
PLACES = {
    "Sanguine.app": (120, 142),
    "Applications": (540, 142),
    "Unblock Sanguine.command": (104, 384),
}


def picture_alias(folder, volume):
    alias = Alias.for_file(os.path.join(folder, PICTURE))
    # The record would otherwise keep the folder the image was built in.
    alias.volume.posix_path = "/Volumes/" + volume
    alias.target.folder_name = volume
    return alias.to_bytes()


def main(folder, volume):
    missing = [name for name in list(PLACES) + [PICTURE] if not os.path.lexists(os.path.join(folder, name))]
    if missing:
        sys.exit("layout.py places files that are not in %s: %s" % (folder, ", ".join(missing)))

    with DSStore.open(os.path.join(folder, ".DS_Store"), "w+") as store:
        store["."]["vSrn"] = ("long", 1)
        store["."]["icvl"] = (b"type", b"icnv")
        store["."]["bwsp"] = {
            "WindowBounds": "{{200, 120}, {%d, %d}}" % (PICTURE_SIZE[0], PICTURE_SIZE[1] + TITLE_BAR),
            "ShowSidebar": False,
            "ContainerShowSidebar": False,
            "ShowToolbar": False,
            "ShowTabView": False,
            "ShowPathbar": False,
            "ShowStatusBar": False,
            "PreviewPaneVisibility": False,
            "SidebarWidth": 180,
        }
        store["."]["icvp"] = {
            "viewOptionsVersion": 1,
            "backgroundType": 2,
            "backgroundImageAlias": picture_alias(folder, volume),
            "backgroundColorRed": 1.0,
            "backgroundColorGreen": 1.0,
            "backgroundColorBlue": 1.0,
            "arrangeBy": "none",
            "gridOffsetX": 0.0,
            "gridOffsetY": 0.0,
            "gridSpacing": 100.0,
            "iconSize": float(ICON),
            "textSize": float(LABEL),
            "labelOnBottom": True,
            "showIconPreview": False,
            "showItemInfo": False,
            "scrollPositionX": 0.0,
            "scrollPositionY": 0.0,
        }
        for name, place in PLACES.items():
            store[name]["Iloc"] = place


if __name__ == "__main__":
    main(*sys.argv[1:3])
