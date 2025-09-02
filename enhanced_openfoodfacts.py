import json
import re
from typing import Dict, List, Optional, Set

# ---------- CONFIG ----------
INPUT_FILE = r"C:\Users\franc\Downloads\openfoodfacts-products.jsonl\openfoodfacts-products.jsonl"
OUTPUT_FILE = "openfoodfacts_enhanced.jsonl"
MIN_NAME_LENGTH = 3
MIN_RATING_COUNT = 5  # Minimum ratings for collaborative filtering
# ----------------------------

def clean_countries(country_tags: List[str]) -> List[str]:
    """Normalize country tags for geographic analysis"""
    countries = []
    for c in country_tags:
        if ":" in c:
            c = c.split(":", 1)[1]
        countries.append(c.strip().title())
    return countries

def get_calories(nutriments: Dict) -> Optional[float]:
    """Extract best available calorie value"""
    if "energy-kcal_100g" in nutriments and nutriments["energy-kcal_100g"]:
        return float(nutriments["energy-kcal_100g"])
    if "energy-kcal_value_computed" in nutriments and nutriments["energy-kcal_value_computed"]:
        return float(nutriments["energy-kcal_value_computed"])
    if "energy_100g" in nutriments and nutriments["energy_100g"]:
        return float(nutriments["energy_100g"]) / 4.184  # Convert kJ to kcal
    return None

def extract_nutrients(nutriments: Dict) -> Dict:
    """Extract comprehensive nutrition data for Neo4j relationships"""
    def val(key: str) -> float:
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
        "fiber_g": val("fiber_100g"),
        # Additional nutrients for better recommendations
        "calcium_mg": val("calcium_100g") * 1000,  # Convert g to mg
        "iron_mg": val("iron_100g") * 1000,
        "vitamin_c_mg": val("vitamin-c_100g") * 1000,
        "potassium_mg": val("potassium_100g") * 1000
    }

def clean_allergens(tags: List[str]) -> List[str]:
    """Process allergen tags for user profile matching"""
    allergens = set()
    allergen_mapping = {
        "gluten": "gluten",
        "milk": "dairy", "dairy": "dairy",
        "eggs": "eggs", "egg": "eggs", 
        "fish": "fish",
        "shellfish": "shellfish", "crustaceans": "shellfish",
        "tree-nuts": "nuts", "nuts": "nuts",
        "peanuts": "peanuts",
        "soy": "soy", "soybeans": "soy",
        "sesame": "sesame",
        "sulfites": "sulfites",
        "lupin": "lupin",
        "celery": "celery",
        "mustard": "mustard",
        "molluscs": "molluscs"
    }
    
    for tag in tags:
        if ":" in tag:
            tag = tag.split(":", 1)[1]
        tag = tag.strip().lower()
        
        # Map to standard allergen names
        for key, standard in allergen_mapping.items():
            if key in tag:
                allergens.add(standard)
                break
    
    return list(allergens)

def extract_ingredients(ingredients_text: str) -> List[str]:
    """Extract individual ingredients for ingredient-based recommendations"""
    if not ingredients_text:
        return []
    
    # Basic ingredient extraction
    ingredients = re.split(r'[,;]', ingredients_text.lower())
    processed = []
    
    for ingredient in ingredients:
        # Clean ingredient text
        ingredient = re.sub(r'\([^)]*\)', '', ingredient)  # Remove parentheses
        ingredient = re.sub(r'[0-9]+%?', '', ingredient)   # Remove percentages
        ingredient = ingredient.strip()
        
        if len(ingredient) > 2:
            processed.append(ingredient)
    
    return processed[:10]  # Limit to first 10 ingredients

def extract_categories(categories_tags: List[str]) -> Dict:
    """Extract food categories for content-based filtering"""
    categories = {"main": [], "dietary": [], "cuisine": []}
    
    for tag in categories_tags:
        if ":" in tag:
            tag = tag.split(":", 1)[1]
        tag = tag.lower().strip()
        
        # Dietary categories
        if any(diet in tag for diet in ["vegan", "vegetarian", "organic", "gluten-free", "sugar-free"]):
            categories["dietary"].append(tag)
        # Cuisine categories  
        elif any(cuisine in tag for cuisine in ["italian", "french", "asian", "mexican", "mediterranean"]):
            categories["cuisine"].append(tag)
        # Main food categories
        elif any(main in tag for main in ["beverages", "dairy", "meat", "fish", "cereals", "fruits", "vegetables"]):
            categories["main"].append(tag)
    
    return categories

def extract_collaborative_data(product: Dict) -> Dict:
    """Extract data for collaborative filtering"""
    # Popularity indicators
    popularity_score = 0
    
    # Check for user engagement data
    if product.get("popularity_tags"):
        popularity_score += len(product["popularity_tags"])
    
    # Check for completeness (proxy for user contribution)
    completeness = sum([
        bool(product.get("ingredients_text")),
        bool(product.get("nutriments", {}).get("energy-kcal_100g")),
        bool(product.get("categories_tags")),
        bool(product.get("brands")),
        len(product.get("countries_tags", [])) > 0
    ])
    
    return {
        "popularity_score": popularity_score,
        "completeness_score": completeness,
        "brands": product.get("brands", "").split(",") if product.get("brands") else [],
        "stores": product.get("stores", "").split(",") if product.get("stores") else []
    }

def valid_name(name: str) -> bool:
    """Validate product names"""
    if not name or len(name.strip()) < MIN_NAME_LENGTH:
        return False
    if re.match(r"^[0-9\W_]+$", name.strip()):
        return False
    return True

def compute_nutriscore(nutrients: Dict) -> str:
    """Compute Nutri-Score for recommendation weighting"""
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

    if score >= 4: return "a"
    elif score >= 2: return "b"  
    elif score >= 0: return "c"
    elif score >= -2: return "d"
    else: return "e"

def process_products():
    """Enhanced processing for Neo4j knowledge graph"""
    count_in, count_out = 0, 0
    
    with open(INPUT_FILE, "r", encoding="utf-8") as fin, \
         open(OUTPUT_FILE, "w", encoding="utf-8") as fout:
        
        for line in fin:
            count_in += 1
            
            if count_in % 100000 == 0:
                print(f"Processed {count_in:,} lines, kept {count_out:,} products")
            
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
                continue

            # Enhanced data extraction
            countries = clean_countries(product.get("countries_tags", []))
            allergens = clean_allergens(product.get("allergens_tags", []))
            ingredients = extract_ingredients(product.get("ingredients_text", ""))
            categories = extract_categories(product.get("categories_tags", []))
            collaborative_data = extract_collaborative_data(product)

            nutriscore = product.get("nutriscore_grade")
            if not nutriscore or nutriscore.lower() == "unknown":
                nutriscore = compute_nutriscore(nutrients)

            # Enhanced product data structure for Neo4j
            enhanced_product = {
                # Core identification
                "id": product.get("id", ""),
                "code": product.get("code", ""),
                "product_name": name,
                "brands": collaborative_data["brands"][:3],  # Top 3 brands
                
                # Geographic
                "countries": countries[:5],  # Top 5 countries
                
                # Nutritional (core for recommendations)
                "nutrients_per_100g": nutrients,
                "nutriscore_grade": nutriscore,
                "nova_group": product.get("nova_group"),
                
                # Ingredients & Allergens (critical for dietary restrictions)
                "ingredients": ingredients,
                "allergens": allergens,
                
                # Categories (content-based filtering)
                "categories": categories,
                
                # Collaborative filtering data
                "popularity_score": collaborative_data["popularity_score"],
                "completeness_score": collaborative_data["completeness_score"],
                "stores": collaborative_data["stores"][:3],  # Top 3 stores
                
                # Additional metadata
                "ingredients_text": product.get("ingredients_text", "")[:500],  # Truncate
                "image_url": product.get("image_url", ""),
                "url": product.get("url", "")
            }
            
            fout.write(json.dumps(enhanced_product) + "\n")
            count_out += 1

    print(f"\n=== PROCESSING COMPLETE ===")
    print(f"Total processed: {count_in:,} lines")
    print(f"Products kept: {count_out:,}")
    print(f"Success rate: {(count_out/count_in)*100:.2f}%")
    print(f"Enhanced data saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    process_products()