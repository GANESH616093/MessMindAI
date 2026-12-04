"""Dish / ingredient catalogue for the university's real timetable.

Dish NAMES come from the photographed timetable (data/menu_timetable.csv). Serving sizes, take-up rates and recipes are
ESTIMATES built from recipe archetypes - they are placeholders until the mess enters its real recipes under Menu -> Dishes.
"""
INGREDIENTS = [  # name, unit, cost per unit (INR, estimate), reorder level
    ("Rice", "kg", 55, 30), ("Dal", "kg", 120, 15), ("Rajma", "kg", 130, 8), ("Chole", "kg", 110, 8), ("Potato", "kg", 28, 30),
    ("Mixed Vegetables", "kg", 40, 40), ("Paneer", "kg", 320, 6), ("Wheat Flour", "kg", 38, 40), ("Refined Flour", "kg", 45, 8),
    ("Oil", "L", 140, 15), ("Spices", "kg", 450, 3), ("Milk", "L", 56, 40), ("Curd", "kg", 70, 15), ("Sugar", "kg", 46, 10),
    ("Tea Leaves", "kg", 400, 2), ("Coffee Powder", "kg", 900, 1), ("Semolina", "kg", 52, 6), ("Besan", "kg", 85, 6),
    ("Onion-Tomato", "kg", 35, 25), ("Bread", "kg", 50, 8), ("Soya Chunks", "kg", 130, 4), ("Tamarind", "kg", 150, 2),
    ("Coconut", "kg", 90, 3), ("Peanuts", "kg", 120, 3), ("Ketchup", "kg", 110, 4), ("Jam", "kg", 130, 3), ("Vermicelli", "kg", 70, 4),
    ("Macaroni", "kg", 90, 3), ("Noodles", "kg", 100, 3), ("Cornflakes", "kg", 220, 4), ("Sprouting Legumes", "kg", 90, 4),
    ("Fruit", "kg", 60, 10), ("Lemon", "kg", 80, 2)]

# archetype: (category, serving_g, take = share of students who take the item, estimated recipe per serving in ingredient units)
ARCH = {
    "rice": ("rice", 200, .75, {"Rice": .07}),
    "flavrice": ("rice", 220, .70, {"Rice": .08, "Mixed Vegetables": .03, "Onion-Tomato": .02, "Oil": .01, "Spices": .003}),
    "biryani": ("rice", 240, .70, {"Rice": .09, "Mixed Vegetables": .05, "Curd": .01, "Oil": .012, "Spices": .004}),
    "soyabiryani": ("rice", 240, .70, {"Rice": .09, "Soya Chunks": .025, "Mixed Vegetables": .03, "Curd": .01, "Oil": .012, "Spices": .004}),
    "dal": ("dal", 150, .80, {"Dal": .04, "Onion-Tomato": .02, "Oil": .008, "Spices": .003}),
    "rasam": ("dal", 120, .60, {"Dal": .012, "Tamarind": .006, "Onion-Tomato": .03, "Spices": .003}),
    "sambhar": ("dal", 150, .60, {"Dal": .03, "Mixed Vegetables": .04, "Tamarind": .005, "Spices": .004}),
    "rajma": ("curry", 150, .70, {"Rajma": .05, "Onion-Tomato": .04, "Oil": .01, "Spices": .004}),
    "chana": ("curry", 150, .70, {"Chole": .05, "Onion-Tomato": .04, "Oil": .01, "Spices": .004}),
    "vegcurry": ("curry", 130, .60, {"Mixed Vegetables": .09, "Onion-Tomato": .02, "Oil": .01, "Spices": .003}),
    "potato": ("curry", 130, .60, {"Potato": .08, "Onion-Tomato": .02, "Oil": .01, "Spices": .003}),
    "paneer": ("curry", 120, .55, {"Paneer": .05, "Onion-Tomato": .05, "Oil": .012, "Spices": .004}),
    "soya": ("curry", 120, .50, {"Soya Chunks": .03, "Onion-Tomato": .05, "Oil": .01, "Spices": .004}),
    "gravysouth": ("curry", 130, .50, {"Mixed Vegetables": .06, "Tamarind": .006, "Dal": .01, "Oil": .008, "Spices": .003}),
    "curdgravy": ("curry", 150, .50, {"Curd": .07, "Besan": .015, "Oil": .008, "Spices": .003}),
    "kadhipakoda": ("curry", 160, .55, {"Curd": .07, "Besan": .04, "Oil": .02, "Spices": .003}),
    "raita": ("side", 100, .50, {"Curd": .08, "Mixed Vegetables": .02}),
    "curd": ("side", 100, .50, {"Curd": .10}),
    "salad": ("side", 60, .40, {"Mixed Vegetables": .06}),
    "pickle": ("side", 15, .30, {"Spices": .004, "Oil": .003}),
    "fryums": ("side", 20, .55, {"Refined Flour": .012, "Oil": .01}),
    "roti": ("bread", 80, .95, {"Wheat Flour": .06, "Oil": .002}),
    "paratha": ("bread", 150, .80, {"Wheat Flour": .07, "Potato": .05, "Oil": .015, "Spices": .002}),
    "plainparatha": ("bread", 100, .80, {"Wheat Flour": .07, "Oil": .012}),
    "poori": ("bread", 120, .80, {"Wheat Flour": .07, "Oil": .03}),
    "kulcha": ("bread", 100, .60, {"Refined Flour": .07, "Oil": .01}),
    "tiffin": ("tiffin", 180, .50, {"Rice": .04, "Dal": .015, "Oil": .008}),
    "upma": ("tiffin", 150, .45, {"Semolina": .05, "Mixed Vegetables": .02, "Oil": .008, "Spices": .002}),
    "vermicelli": ("tiffin", 150, .45, {"Vermicelli": .05, "Mixed Vegetables": .02, "Oil": .008}),
    "macaroni": ("tiffin", 160, .45, {"Macaroni": .06, "Mixed Vegetables": .03, "Onion-Tomato": .02, "Oil": .01}),
    "fried": ("snack", 100, .50, {"Refined Flour": .03, "Potato": .04, "Oil": .025, "Spices": .002}),
    "namkeen": ("snack", 30, .50, {"Besan": .02, "Oil": .01}),
    "dahibhalla": ("snack", 150, .60, {"Besan": .03, "Curd": .08, "Oil": .015}),
    "sandwich": ("snack", 120, .50, {"Bread": .08, "Mixed Vegetables": .03, "Oil": .005}),
    "noodles": ("snack", 180, .50, {"Noodles": .07, "Mixed Vegetables": .04, "Oil": .012}),
    "momos": ("snack", 120, .50, {"Refined Flour": .04, "Mixed Vegetables": .04, "Oil": .005}),
    "chutney": ("chutney", 30, .45, {"Coconut": .015, "Peanuts": .01, "Spices": .001}),
    "ketchup": ("chutney", 20, .50, {"Ketchup": .02}),
    "jam": ("chutney", 20, .40, {"Jam": .02}),
    "sweet": ("sweet", 100, .80, {"Milk": .06, "Sugar": .03, "Refined Flour": .02, "Oil": .015}),
    "kheer": ("sweet", 120, .80, {"Milk": .12, "Rice": .01, "Sugar": .02}),
    "halwa": ("sweet", 100, .70, {"Semolina": .04, "Sugar": .03, "Oil": .02}),
    "tea": ("beverage", 150, .60, {"Milk": .08, "Sugar": .012, "Tea Leaves": .002}),
    "coffee": ("beverage", 150, .35, {"Milk": .09, "Sugar": .012, "Coffee Powder": .003}),
    "milk": ("beverage", 200, .35, {"Milk": .20}),
    "coldrink": ("beverage", 200, .40, {"Sugar": .03, "Lemon": .01}),
    "sprouts": ("side", 80, .35, {"Sprouting Legumes": .04, "Spices": .001}),
    "bread": ("bread", 60, .50, {"Bread": .06}),
    "cereal": ("tiffin", 40, .35, {"Cornflakes": .03}),
    "fruit": ("fruit", 100, .40, {"Fruit": .10}),
    "unknown": ("other", 30, .30, {}),     # unclear item (e.g. "One Sachet"): no recipe is invented
}

# dish | archetype | preference prior (1.0 = average). Dish names exactly as printed on the timetable.
DISH_LIST = """
Masala Dosa|tiffin|1.1;Sambhar|sambhar|.9;Cold Sandwich|sandwich|.85;Tomato Ketchup|ketchup|1;Garlic Tomato Chutney|chutney|.8;Moth Bean Sprouts|sprouts|.6
White Bread|bread|.9;Jam|jam|.9;One Sachet|unknown|1;Cornflakes|cereal|.9;Masala Tea|tea|1.05;Coffee|coffee|.9;Plain Milk|milk|.7
Stuffed Mix Prantha|paratha|1;Packed Curd|curd|.8;Veg. Stuffed Toast|sandwich|.85;Idli with Sambhar|tiffin|.95;Coconut Chutney|chutney|.9
Sweet Dalia|halwa|.7;Brown Bread|bread|.7;Poori|poori|1.1;Aloo Curry|potato|1;Black Chana Masala|chana|.95;Mysore Bonda|fried|1
South Tomato Chutney|chutney|.8;Moong Sprouts|sprouts|.55;Banana|fruit|.9;Kulcha (Toasted)|kulcha|.9;Chana / Matar Gravy|chana|.9
Vermicelli Upma|vermicelli|.8;Mix Veg Utthapam|tiffin|.85;Vegetable Dalia|upma|.7;Plain Prantha|plainparatha|.9;Aloo Bhujia|namkeen|.9
Vegetable Macaroni|macaroni|.95;Minapa Punugulu|fried|.9;Peanut Chutney|chutney|.8;Black Chana Sprouts|sprouts|.55;Seasonal Fruit|fruit|.85
Stuffed Mooli/Onion Prantha|paratha|.8;Aloo Bonda|fried|1.05;Vegetable Rawa Upma|upma|.8;Tomato Gojju|chutney|.7;Mix Dal Sprouts|sprouts|.55
Soya Paneer Prantha|paratha|1;Pickle|pickle|.7;Mede Vada with Sambhar|fried|1;Mixed Cut Fruits|fruit|.85
Kara Kuzhambu|gravysouth|.8;Cabbage Poriyal|vegcurry|.7;Puliyodharai|flavrice|.85;Pindi Chhole|chana|1.05;Aloo Pyaz Masaledar|potato|.85
Plain Rice|rice|1;Boondi Raita|raita|.85;Roti|roti|1.1;Pickled Salad|salad|.6;Mudha Pappu|dal|.8;Tomato Meal Maker|soya|.75;Dal Milijuli|dal|.9
Bhindi Masala|vegcurry|.95;Veg Pulao|flavrice|1;Plain Curd|curd|.8;Fryums|fryums|.9;Vankaya Curry|vegcurry|.8;Mor Kuzhambu|curdgravy|.7
Lemon Rice|flavrice|.9;Rajma|rajma|1.1;Mix Veg|vegcurry|.8;Mix-Veg Raita|raita|.75;Green Salad|salad|.6;Tomato Pappu|dal|.8
Veg 65 / Mirchi Bajji|fried|1.1;Bisi Belle Bath|flavrice|.9;Yellow Dal Fry|dal|.95;Louki / Tori Lababdar|vegcurry|.7;Jeera Onion Pulao|flavrice|.9
Lauki Mint Raita|raita|.7;Pachi Pulusu|gravysouth|.6;Mix Veg Poriyal|vegcurry|.7;Punjabi Kadhi Pakoda|kadhipakoda|.95;Aloo Mutter Gravy|potato|.95
Majjiga Pulusu|curdgravy|.7;Bagara Baingan|vegcurry|.85;Black Channa|chana|.95;Mix Veg Kofta|vegcurry|1;Fruit Raita|raita|.85
Senaga Pappu|dal|.8;Paruppu Urundai Kulambu|gravysouth|.75;Khuska|flavrice|.9;Matar Paneer / Matar Mushroom|paneer|1.25
Arbi Ajwaini Masala|potato|.75;Dahi Bhalla|dahibhalla|1.1;Green Salad and (cut off - confirm)|salad|.6
Kulcha|kulcha|.9;Nutri Gravy|soya|.8;Tea|tea|1;Momos (3 pc.)|momos|1.15;Garlic Chutney|chutney|.85;Lemon Water|coldrink|.8;Vada Pav|fried|1.2
Bombay Sandwich|sandwich|1;Rooh Afza|coldrink|.9;Hakka Noodles|noodles|1.15;Bread Pakoda|fried|1;Aam Panna|coldrink|.85;Samosa|fried|1.2
Mysore Sambhar|sambhar|.8;Zimikand Pulusu|gravysouth|.6;Moong Chhilka Dal|dal|.85;Gatta Curry|curdgravy|.85;Bhuna Onion Pulao|flavrice|.9
Gulab Jamun|sweet|1.35;Donda Kaya Fry|vegcurry|.65;Soya Biryani|soyabiryani|1;Palak Paneer / Kadai|paneer|1.15;Roti and Missi Roti|roti|1
Semiya Kheer|kheer|1.2;Beerakaya Pappu|dal|.7;Vada Curry|gravysouth|.8;Sabut Masoor Dal|dal|.85;Mushroom Matar / Methi|vegcurry|.8
Veg Dum Biryani|biryani|1.2;Besan Burfi|sweet|1.1;Tamarind Rasam|rasam|.7;Potato Peas Poriyal|potato|.85;Maah Ki Dal|dal|1.05
Aloo Bengan Chokha|potato|.7;Jeera Rice|flavrice|.95;Roti / Litti|roti|.9;Rasgulla|sweet|1.25;Kandhi Pappu|dal|.75;Meal Maker Curry|soya|.85
Dal Palak|dal|.85;Paneer Do Pyaza|paneer|1.2;Matar Pulao|flavrice|.95;Moong Halwa / Ice Cream|halwa|1.3;Tomato Rasam|rasam|.75
Bhindi Pulusu|gravysouth|.65;Tomato Rice|flavrice|.9;Arhar Dal|dal|.9;Roti and Ajwain Roti|roti|.95;Balushahi|sweet|1;Vengaya Sambhar (Onion)|sambhar|.8
Artikai Vepudu|vegcurry|.6;Soya & Matar Dum Biryani|soyabiryani|1.1;Aloo Shimla|potato|.7;Kheer|kheer|1.2
"""
CATALOG = {}
for _chunk in DISH_LIST.replace("\n", ";").split(";"):
    if _chunk.strip():
        _n, _a, _p = _chunk.split("|")
        CATALOG[_n.strip()] = (_a.strip(), float(_p))

# Names that were blurry, cut off or ambiguous in the photograph -> flagged for manual confirmation.
UNCLEAR = {"Cold Sandwich", "Garlic Tomato Chutney", "Moth Bean Sprouts", "Soya Paneer Prantha", "Pickle", "Mede Vada with Sambhar",
           "Mixed Cut Fruits", "One Sachet", "Green Salad and (cut off - confirm)", "Artikai Vepudu", "Aloo Shimla", "Khuska"}


def take_of(name):
    a = CATALOG.get(name)
    return ARCH[a[0]][2] if a else 0.6
