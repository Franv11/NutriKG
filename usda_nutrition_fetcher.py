import requests
import json
import time
from typing import Dict, List, Optional
import os

# ---------- CONFIG ----------
USDA_API_KEY = "2mYwwjwPYt2wDbSvUeJPHJY7w6F2U7P8eRxBGtB2"
BASE_URL = "https://api.nal.usda.gov/fdc/v1"
OUTPUT_FILE = "usda_ingredients.jsonl"
RATE_LIMIT_DELAY = 4  # 4 seconds between requests (safe for 1000/hour limit)
# ----------------------------

class USDANutritionFetcher:
    def __init__(self, api_key: str = USDA_API_KEY):
        self.api_key = api_key
        self.session = requests.Session()
        self.nutrients_cache = {}
        
    def search_food(self, query: str, page_size: int = 20) -> List[Dict]:
        """Search for foods matching query"""
        url = f"{BASE_URL}/foods/search"
        params = {
            "query": query,
            "pageSize": page_size,
            "api_key": self.api_key,
            "dataType": ["Foundation", "SR Legacy"],  # Focus on basic ingredients
            "sortBy": "dataType.keyword",
            "sortOrder": "asc"
        }
        
        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            data = response.json()
            return data.get("foods", [])
        except requests.exceptions.RequestException as e:
            print(f"Error searching for '{query}': {e}")
            return []
    
    def get_food_details(self, fdc_id: str) -> Optional[Dict]:
        """Get detailed nutrition info for a specific food"""
        url = f"{BASE_URL}/food/{fdc_id}"
        params = {"api_key": self.api_key}
        
        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching details for FDC ID {fdc_id}: {e}")
            return None
    
    def extract_nutrients(self, food_data: Dict) -> Dict:
        """Extract key nutrients from USDA food data - FIXED MAPPING"""
        nutrients = {}
        
        # CORRECTED nutrient ID mapping based on current USDA API
        nutrient_map = {
            "1008": "energy_kcal",      # Energy (kcal) - was 208
            "2047": "energy_kcal",      # Energy (Atwater General Factor) - alternative
            "1003": "protein_g",        # Protein - was 203
            "1004": "fat_g",           # Total lipid (fat) - was 204
            "1005": "carbs_g",         # Carbohydrate, by difference - was 205
            "1012": "saturated_fat_g",  # Saturated fatty acids - was 606
            "1063": "sugar_g",         # Sugars, total - was 269
            "1093": "sodium_mg",       # Sodium - was 307
            "1079": "fiber_g",         # Fiber, total dietary - was 291
            "1087": "calcium_mg",      # Calcium - was 301
            "1089": "iron_mg",         # Iron - was 303
            "1162": "vitamin_c_mg",    # Vitamin C - was 401
            "1092": "potassium_mg",    # Potassium - was 306
            "1106": "vitamin_a_iu",    # Vitamin A, IU - bonus
            "1114": "vitamin_d_iu",    # Vitamin D - bonus
            "1109": "folate_mcg"       # Folate - bonus
        }
        
        food_nutrients = food_data.get("foodNutrients", [])
        
        for nutrient_data in food_nutrients:
            nutrient_id = str(nutrient_data.get("nutrient", {}).get("id", ""))
            
            if nutrient_id in nutrient_map:
                nutrient_name = nutrient_map[nutrient_id]
                amount = nutrient_data.get("amount", 0)
                
                if amount and amount != "N/A":
                    # Convert to float and handle unit conversions if needed
                    try:
                        amount_float = float(amount)
                        
                        # Convert grams to milligrams where appropriate
                        if nutrient_name in ["sodium_mg", "calcium_mg", "iron_mg", "potassium_mg", "vitamin_c_mg"]:
                            # If the value is very small (< 1), it might be in grams, convert to mg
                            if nutrient_name in ["sodium_mg", "calcium_mg", "iron_mg"] and amount_float < 1:
                                amount_float *= 1000
                        
                        nutrients[nutrient_name] = amount_float
                        
                    except (ValueError, TypeError):
                        pass  # Skip invalid amounts
        
        return nutrients
    
    def process_ingredient(self, ingredient_name: str) -> Optional[Dict]:
        """Get nutrition data for a single ingredient"""
        print(f"Processing: {ingredient_name}")
        
        # Search for the ingredient
        foods = self.search_food(ingredient_name)
        if not foods:
            print(f"  No results found for '{ingredient_name}'")
            return None
        
        # Get the first (most relevant) result
        best_food = foods[0]
        fdc_id = best_food.get("fdcId")
        
        if not fdc_id:
            return None
        
        # Rate limiting
        time.sleep(RATE_LIMIT_DELAY)
        
        # Get detailed nutrition info
        detailed_data = self.get_food_details(fdc_id)
        if not detailed_data:
            return None
        
        # Extract and structure data
        nutrients = self.extract_nutrients(detailed_data)
        
        ingredient_data = {
            "ingredient_name": ingredient_name,
            "fdc_id": fdc_id,
            "description": detailed_data.get("description", ""),
            "data_type": detailed_data.get("dataType", ""),
            "nutrients_per_100g": nutrients,
            "food_category": detailed_data.get("foodCategory", {}).get("description", ""),
            "scientific_name": detailed_data.get("scientificName", ""),
            "usda_source": True
        }
        
        # Show key nutrients for feedback
        if nutrients:
            calories = nutrients.get("energy_kcal", 0)
            protein = nutrients.get("protein_g", 0) 
            fat = nutrients.get("fat_g", 0)
            print(f"  ✓ Found nutrition data for '{ingredient_name}' - {len(nutrients)} nutrients")
            print(f"    📊 {calories} kcal, {protein}g protein, {fat}g fat")
        else:
            print(f"  ⚠️  Found '{ingredient_name}' but no extractable nutrition data")
        return ingredient_data

def get_common_ingredients() -> List[str]:
    """Return list of common cooking ingredients to fetch"""
    return [
        # Proteins
        "chicken breast", "ground beef", "salmon", "eggs", "tofu",
        "black beans", "chickpeas", "lentils", "almonds", "peanut butter",
        
        # Grains & Starches  
        "brown rice", "quinoa", "oats", "whole wheat flour", "pasta",
        "sweet potato", "potato", "bread",
        
        # Vegetables
        "broccoli", "spinach", "carrots", "tomato", "onion",
        "bell pepper", "mushrooms", "avocado", "cucumber", "lettuce",
        
        # Fruits
        "banana", "apple", "orange", "strawberry", "blueberry",
        "grape", "lemon", "lime",
        
        # Dairy & Alternatives
        "milk", "greek yogurt", "cheese", "butter", "olive oil",
        "coconut oil", "almond milk",
        
        # Herbs & Spices (basic)
        "garlic", "ginger", "basil", "oregano", "black pepper",
        
        # Other Essentials
        "honey", "sugar", "salt", "vinegar", "soy sauce"
    ]

def main():
    """Main processing function"""
    print("🥗 USDA Nutrition Fetcher - FIXED VERSION")
    print("=" * 50)
    print("✅ Updated with corrected nutrient ID mappings")
    
    if USDA_API_KEY == "DEMO_KEY":
        print("⚠️  WARNING: Using DEMO_KEY (limited requests)")
        print("   Get your free API key at: https://fdc.nal.usda.gov/api-key-signup/")
        print("   Update USDA_API_KEY in the script\n")
    
    fetcher = USDANutritionFetcher()
    ingredients = get_common_ingredients()
    
    print(f"🥗 Starting USDA nutrition fetch for {len(ingredients)} ingredients...")
    print(f"   Rate limit: 1 request per {RATE_LIMIT_DELAY} seconds")
    print(f"   Estimated time: {(len(ingredients) * RATE_LIMIT_DELAY) / 60:.1f} minutes\n")
    
    processed_count = 0
    
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for i, ingredient in enumerate(ingredients, 1):
            print(f"[{i}/{len(ingredients)}] ", end="")
            
            ingredient_data = fetcher.process_ingredient(ingredient)
            
            if ingredient_data:
                f.write(json.dumps(ingredient_data) + "\n")
                processed_count += 1
            
            # Progress update
            if i % 10 == 0:
                print(f"\n📊 Progress: {i}/{len(ingredients)} ingredients, {processed_count} successful\n")
    
    print(f"\n✅ USDA nutrition fetch complete!")
    print(f"   Processed: {len(ingredients)} ingredients")
    print(f"   Successful: {processed_count}")
    print(f"   Success rate: {(processed_count/len(ingredients))*100:.1f}%")
    print(f"   Data saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()