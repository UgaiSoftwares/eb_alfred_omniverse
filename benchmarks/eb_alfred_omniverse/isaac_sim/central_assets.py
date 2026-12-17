"""Pinned SimReady and ProjectSim USD models (CC BY 4.0)."""

from pathlib import Path


DATASET = "nvidia/simready-assets"
REVISION = "c87614185fef57102b9c9dc1d44b5fa7a2a5d844"
MODELS = {
    "Ladle": "utensil_ladle_stainlessSteel_c01",
    "SinkBasin": "fixture_sink_basin_b01",
    "Faucet": "fixture_faucet_stainless_a01",
    "Microwave": "appliance_microwave_a01",
    "Fridge": "appliance_refrigerator_a01",
    "DeskLamp": "desk_lamp",
    "Book": "decor_book_b02",
    "Mug": "dishware_mug_coffee_a01",
    "Shelf": "storage_shelf_basic_a01",
    "Apple": "food_produce_apple_b01",
    "Bread": "food_prepared_bread_multigrain_a01",
    "Tomato": "food_produce_tomato_a01",
    "Knife": "kitchenware_knife_a01",
    "Fork": "dishware_cutlery_fork_a01",
    "Box": "box_cardboard_a01",
    "Pen": "stationery_pen_regular_a01",
    "Candle": "decor_candle_a01",
    "Vase": "decor_vase_a01",
    "Potato": "food_produce_potato_a01",
    "CoffeeTable": "furniture_coffeeTable_a01",
    "Sofa": "sofa_visitor_a01",
    "HandTowel": "cleaning_towel_hanged_f01",
    "Toilet": "sanitary_toilet_wallMounted_a01",
    "SprayBottle": "cleaning_windowSpray_a01",
    "ButterKnife": "dishware_cutlery_knife_a01",
    "Cup": "kitchenware_cup_a01",
    "KeyChain": "misc_keyBunch_modern_a01",
    "GarbageCan": "trashCan_office_beige_a03",
    "ToiletPaper": "consumable_paperTowel_roll_a01",
    "ToiletPaperHanger": "fixture_toiletPaperHolder_double_a01",
    "SoapBar": "cleaning_barSoap_a01",
    "SoapBottle": "cleaning_soapDispenser_a01",
    "Cart": "equipment_mechanic_work_tray_cart_i01",
    "DishSponge": "cleaning_sponge_b01",
    "Cloth": "cleaning_cloth_crumpled_a01",
    "Pencil": "stationery_pencil_watercolor_yellow_a01",
    "Pan": "cookware_saucePan_aged_a01",
    "Pot": "cookware_pot_copper_c01",
    "StoveBurner": "appliance_gasStove_table_a01",
}


def model_source(name):
    if name == "desk_lamp":
        return "projectsim/simready-articulated-objects-sample", "09db7dcf6b0df573ce46b301245324fbdc326314"
    return DATASET, REVISION


def model_path(name):
    if name == "desk_lamp":
        return Path("assets", name, f"{name}.usd")
    binary_categories = (
        "Fridge", "Toilet", "SprayBottle", "Sofa", "Mug", "Shelf", "Apple", "Bread",
        "Tomato", "Knife", "Cup", "GarbageCan", "ToiletPaper", "ToiletPaperHanger",
        "SoapBar", "SoapBottle", "Cart", "DishSponge", "Pencil", "Box", "Candle", "Potato",
    )
    suffix = "usd" if name in {MODELS[key] for key in binary_categories} else "usda"
    return Path(name, "simready_usd", f"sm_{name}_01.{suffix}")
