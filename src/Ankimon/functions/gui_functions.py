from ..resources import type_icon_path_resources, addon_dir

def type_icon_path(type, mariomon: bool = False):
    type_key = str(type).lower()
    if mariomon:
        mariomon_path = type_icon_path_resources / "mariomon" / f"{type_key}.png"
        if mariomon_path.is_file():
            return mariomon_path
    png_file = f"{type}.png"
    icon_png_file_path = type_icon_path_resources / png_file
    return icon_png_file_path

def move_category_path(category, mariomon: bool = False):
    cat_key = str(category).lower()
    if mariomon:
        mariomon_path = (
            addon_dir / "addon_sprites" / "categories" / "mariomon" / f"{cat_key}_move.png"
        )
        if mariomon_path.is_file():
            return mariomon_path
    png_file = f"{category}_move.png"
    category_path = addon_dir / "addon_sprites" / png_file
    return category_path