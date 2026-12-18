import pandas as pd
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from menu_generator.database.models import BaseModel
## run 0061_create_lang_table.sql and 0064_add_it_language_col_to_ingredients.sql first


languages = BaseModel("Languages")
languages.populate_from_csv("data/languages.csv")
lang = {'code': '00',
        'name': 'None'}
languages.insert(lang)

ingredients = BaseModel("Ingredients")
update = pd.read_csv("data/ingredients_with_italian_names.csv")
params = [(row.it, int(row.id)) for row in update.itertuples(index=False)]
ingredients.update_many_with_where('it', params)

d_sources = BaseModel("Data_sources")
source_id = d_sources.run_fetch("SELECT id FROM Data_sources WHERE name = %s", ("OpenFoodAPI",))
source_id = source_id[0]['id'] if source_id else None

with open("data/ingredient_en_to_it_lookup_extended.csv", newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
    ids = ingredients.insert_many(rows, fast=True)

    placeholders = ", ".join(["%s"] * len(ids))
    query = f"UPDATE Ingredients SET source_id = %s WHERE id IN ({placeholders})"
    ingredients.run_write(query, (source_id, *ids))