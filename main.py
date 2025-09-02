import json
import re

# ---------- CONFIG ----------
INPUT_FILE = r"C:\Users\franc\Downloads\openfoodfacts-products.jsonl\openfoodfacts-products.jsonl"   # Path to the huge input file
OUTPUT_FILE = "openfoodfacts-cleaned.jsonl"   # Path to your smaller cleaned output
MIN_NAME_LENGTH = 3                           # Minimum length for a valid product name
# ----------------------------

# Helper: Normalize country tags
def clean_countries(country_tags):
    countries = []
    for c in country_tags:
        if ":" in c:
            c = c.split(":", 1)[1]
        countries.append(c.strip().title())
    return countries

# Helper: Choose the best calorie value
def get_calories(nutriments):
    if "energy-kcal_100g" in nutriments and nutriments["energy-kcal_100g"]:
        return nutriments["energy-kcal_100g"]
    if "energy-kcal_value_computed" in nutriments and nutriments["energy-kcal_value_computed"]:
        return nutriments["energy-kcal_value_computed"]
    if "energy_100g" in nutriments and nutriments["energy_100g"]:  # in kJ
        return nutriments["energy_100g"] / 4.184
    return None

# Helper: Simplify nutrient extraction (per 100g)
def extract_nutrients(nutriments):
    def val(key):
        return float(nutriments.get(key, 0)) if nutriments.get(key) not in (None, "") else 0.0

    return {
        "energy_kcal": get_calories(nutriments),
        "protein_g": val("proteins_100g"),
        "fat_g": val("fat_100g"),
        "carbs_g": val("carbohydrates_100g"),
        "saturated_fat_g": val("saturated-fat_100g"),
        "sugar_g": val("sugars_100g"),
        "sodium_g": val("sodium_100g"),
        "salt_g": val("salt_100g"),
        "fiber_g": val("fiber_100g")
    }

# Helper: Map allergens_tags to readable names
def clean_allergens(tags):
    allergens = []
    for t in tags:
        if ":" in t:
            t = t.split(":", 1)[1]
        allergens.append(t.strip().lower())
    return list(set(allergens))

# Helper: Validate product name
def valid_name(name):
    if not name or len(name.strip()) < MIN_NAME_LENGTH:
        return False
    if re.match(r"^[0-9\W_]+$", name.strip()):
        return False
    return True

# Nutri-Score computation (simplified placeholder — can replace with official formula)
def compute_nutriscore(nutrients):
    # Very simplified scoring
    calories = nutrients.get("energy_kcal", 0) or 0
    sugar = nutrients.get("sugar_g", 0) or 0
    sat_fat = nutrients.get("saturated_fat_g", 0) or 0
    sodium = nutrients.get("sodium_g", 0) or 0
    protein = nutrients.get("protein_g", 0) or 0
    fiber = nutrients.get("fiber_g", 0) or 0

    score = 0
    score -= (calories > 400) * 2
    score -= (sugar > 15) * 2
    score -= (sat_fat > 5) * 2
    score -= (sodium > 0.5) * 2
    score += (protein > 5) * 1
    score += (fiber > 3) * 1

    if score >= 4:
        return "a"
    elif score >= 2:
        return "b"
    elif score >= 0:
        return "c"
    elif score >= -2:
        return "d"
    else:
        return "e"

# ---------- STREAM CLEANER ----------
count_in, count_out = 0, 0

with open(INPUT_FILE, "r", encoding="utf-8") as fin, \
     open(OUTPUT_FILE, "w", encoding="utf-8") as fout:

    for line in fin:
        count_in += 1
        try:
            product = json.loads(line)
        except json.JSONDecodeError:
            continue

        name = product.get("product_name", "").strip()
        if not valid_name(name):
            continue

        nutriments = product.get("nutriments", {})
        nutrients = extract_nutrients(nutriments)
        if not nutrients["energy_kcal"]:
            continue  # skip if no calorie info

        countries = clean_countries(product.get("countries_tags", []))
        allergens = clean_allergens(product.get("allergens_tags", []))

        nutriscore = product.get("nutriscore_grade")
        if not nutriscore or nutriscore.lower() == "unknown":
            nutriscore = compute_nutriscore(nutrients)

        cleaned = {
            "product_name": name,
            "countries": countries,
            "ingredients_text": product.get("ingredients_text", "").strip(),
            "allergens": allergens,
            "nutrients_per_100g": nutrients,
            "nutriscore_grade": nutriscore,
            "nova_group": product.get("nova_group"),
            "categories_tags": product.get("categories_tags", [])
        }

        fout.write(json.dumps(cleaned) + "\n")
        count_out += 1

print(f"Processed: {count_in:,} lines")
print(f"Kept: {count_out:,} products")
print(f"Saved cleaned data to {OUTPUT_FILE}")
