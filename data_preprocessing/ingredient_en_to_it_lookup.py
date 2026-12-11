import json
import requests
import pandas as pd

URL = "https://static.openfoodfacts.org/data/taxonomies/ingredients.json"
HEADERS = {"User-Agent": "MenuGenerator/1.0 (your_email@example.com)"}

data = requests.get(URL, headers=HEADERS, timeout=120).json()

# Build an English -> Italian lookup (including English synonyms)
en_to_it = {}
for tag, entry in data.items():
    names = entry.get("name", {})
    it = names.get("it")
    if not it:
        continue
    if "en" in names:
        en_to_it[names["en"].lower()] = it
    for syn in entry.get("synonyms", {}).get("en", []):
        en_to_it.setdefault(syn.lower(), it)

df = pd.DataFrame(list(en_to_it.items()), columns=["english", "italian"])
df.to_csv("ingredient_en_to_it_lookup.csv", index=False)

