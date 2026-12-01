import shutil
from pathlib import Path


def archive_photos(src, dest):
    """Move every .jpg from src into dest, keeping file names. Return how many were moved."""
    dest = Path(dest)
    moved = 0
    for photo in Path(src).glob("*.jpg"):
        shutil.copy(photo, dest / photo.name)
        photo.unlink()
        moved += 1
    return moved
