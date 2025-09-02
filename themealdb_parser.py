import requests
import json
import re
from typing import Dict, List, Optional, Tuple

# ---------- CONFIG ----------
BASE_URL = "https://www.themealdb.com/api/json/v1/1"
OUTPUT_FILE = "themealdb_recipes.jsonl"
# ----------------------------

class TheMealDBParser:
    def __init__(self):
        self.session = requests.Session()
        
    def get_all_categories(self) -> List[Dict]:
        """Get all available meal categories"""
        try:
            response = self.session.get(f"{BASE_URL}/categories.php")
            response.raise_for_status()
            data = response.json()
            return data.get("categories", [])
        except requests.exceptions.RequestException as e:
            print(f"Error fetching categories: {e}")
            return []
    
    def get_meals_by_category(self, category: str) -> List[Dict]:
        """Get meals for a specific category"""
        try:
            response = self.session.get(f"{BASE_URL}/filter.php?c={category}")
            response.raise_for_status()
            data = response.json()
            return data.get("meals", []) or []
        except requests.exceptions.RequestException as e:
            print(f"Error fetching meals for category '{category}': {e}")
            return []
    
    def get_meal_details(self, meal_id: str) -> Optional[Dict]:
        """Get detailed recipe information"""
        try:
            response = self.session.get(f"{BASE_URL}/lookup.php?i={meal_id}")
            response.raise_for_status()
            data = response.json()
            meals = data.get("meals", [])
            return meals[0] if meals else None
        except requests.exceptions.RequestException as e:
            print(f"Error fetching meal details for ID {meal_id}: {e}")
            return None
    
    def get_random_meals(self, count: int = 50) -> List[Dict]:
        """Get random meals for diversity"""
        meals = []
        print(f"Fetching {count} random meals...")
        
        for i in range(count):
            try:
                response = self.session.get(f"{BASE_URL}/random.php")
                response.raise_for_status()
                data = response.json()
                meal = data.get("meals", [{}])[0]
                if meal:
                    meals.append(meal)
                    
                if (i + 1) % 10 == 0:
                    print(f"  Fetched {i + 1}/{count} random meals")
                    
            except requests.exceptions.RequestException as e:
                print(f"Error fetching random meal {i+1}: {e}")
                continue
        
        return meals
    
    def parse_ingredients(self, meal: Dict) -> List[Dict]:
        """Extract ingredients with measurements from meal data"""
        ingredients = []
        
        for i in range(1, 21):  # TheMealDB has up to 20 ingredients
            ingredient_key = f"strIngredient{i}"
            measure_key = f"strMeasure{i}"
            
            ingredient = meal.get(ingredient_key, "")
            measure = meal.get(measure_key, "")
            
            if ingredient and ingredient.strip():
                ingredients.append({
                    "name": ingredient.strip().lower(),
                    "measure": measure.strip() if measure else "",
                    "order": i
                })
        
        return ingredients
    
    def parse_instructions(self, instructions: str) -> List[str]:
        """Parse cooking instructions into steps"""
        if not instructions:
            return []
        
        # Split by common step indicators
        steps = re.split(r'(?:\d+\.|\n\n|\r\n\r\n)', instructions)
        
        # Clean and filter steps
        cleaned_steps = []
        for step in steps:
            step = step.strip()
            if len(step) > 10:  # Filter out very short steps
                cleaned_steps.append(step)
        
        return cleaned_steps
    
    def extract_nutrition_estimates(self, ingredients: List[Dict], category: str) -> Dict:
        """Estimate basic nutrition based on ingredients and category"""
        # Very rough estimation based on meal type
        base_calories = {
            "beef": 400, "chicken": 350, "pork": 380, "lamb": 420,
            "seafood": 300, "vegetarian": 250, "vegan": 220,
            "pasta": 350, "dessert": 450, "breakfast": 300,
            "side": 150, "starter": 200, "miscellaneous": 300
        }
        
        category_lower = category.lower()
        estimated_calories = base_calories.get(category_lower, 300)
        
        # Adjust based on ingredient count (more ingredients ≈ more calories)
        ingredient_multiplier = min(len(ingredients) / 8, 1.5)
        estimated_calories = int(estimated_calories * ingredient_multiplier)
        
        # Rough macro distribution based on category
        if "dessert" in category_lower:
            return {
                "estimated_calories": estimated_calories,
                "estimated_protein_g": estimated_calories * 0.05 / 4,  # 5% protein
                "estimated_fat_g": estimated_calories * 0.30 / 9,      # 30% fat  
                "estimated_carbs_g": estimated_calories * 0.65 / 4     # 65% carbs
            }
        elif any(meat in category_lower for meat in ["beef", "chicken", "pork", "lamb", "seafood"]):
            return {
                "estimated_calories": estimated_calories,
                "estimated_protein_g": estimated_calories * 0.35 / 4,  # 35% protein
                "estimated_fat_g": estimated_calories * 0.30 / 9,      # 30% fat
                "estimated_carbs_g": estimated_calories * 0.35 / 4     # 35% carbs
            }
        else:  # Vegetarian/balanced meals
            return {
                "estimated_calories": estimated_calories,
                "estimated_protein_g": estimated_calories * 0.20 / 4,  # 20% protein
                "estimated_fat_g": estimated_calories * 0.25 / 9,      # 25% fat
                "estimated_carbs_g": estimated_calories * 0.55 / 4     # 55% carbs
            }
    
    def determine_dietary_flags(self, ingredients: List[Dict], category: str, meal_name: str) -> Dict:
        """Determine dietary restrictions and flags"""
        ingredient_names = [ing["name"].lower() for ing in ingredients]
        meal_text = (meal_name + " " + category).lower()
        
        # Check for meat/animal products
        meat_ingredients = ["beef", "chicken", "pork", "lamb", "turkey", "duck", "bacon", "ham", "sausage"]
        seafood_ingredients = ["fish", "salmon", "tuna", "shrimp", "crab", "lobster", "cod", "mackerel"]
        dairy_ingredients = ["milk", "cheese", "butter", "cream", "yogurt", "ghee"]
        egg_indicators = ["egg", "eggs"]
        
        has_meat = any(meat in " ".join(ingredient_names) for meat in meat_ingredients)
        has_seafood = any(seafood in " ".join(ingredient_names) for seafood in seafood_ingredients)
        has_dairy = any(dairy in " ".join(ingredient_names) for dairy in dairy_ingredients)  
        has_eggs = any(egg in " ".join(ingredient_names) for egg in egg_indicators)
        
        return {
            "is_vegetarian": not (has_meat or has_seafood),
            "is_vegan": not (has_meat or has_seafood or has_dairy or has_eggs),
            "is_pescatarian": not has_meat,
            "contains_dairy": has_dairy,
            "contains_eggs": has_eggs,
            "meal_type": "breakfast" if "breakfast" in meal_text else
                        "dessert" if "dessert" in meal_text else
                        "side" if "side" in meal_text else "main"
        }
    
    def process_meal(self, meal: Dict, category: str = "") -> Dict:
        """Process a single meal into standardized format"""
        ingredients = self.parse_ingredients(meal)
        instructions = self.parse_instructions(meal.get("strInstructions", ""))
        nutrition = self.extract_nutrition_estimates(ingredients, category)
        dietary_flags = self.determine_dietary_flags(ingredients, category, meal.get("strMeal", ""))
        
        return {
            "id": meal.get("idMeal", ""),
            "recipe_name": meal.get("strMeal", "").strip(),
            "category": category,
            "cuisine": meal.get("strArea", "International"),
            "ingredients": ingredients,
            "instructions": instructions,
            "prep_time_estimate": len(instructions) * 5,  # Rough estimate: 5 min per step
            "servings_estimate": 4,  # Most recipes serve 4
            "difficulty": "medium",  # Default difficulty
            
            # Media
            "image_url": meal.get("strMealThumb", ""),
            "video_url": meal.get("strYoutube", ""),
            "source_url": meal.get("strSource", ""),
            
            # Nutrition & Dietary
            "nutrition_per_serving": nutrition,
            "dietary_flags": dietary_flags,
            
            # Tags for Neo4j relationships
            "tags": [
                category.lower(),
                meal.get("strArea", "").lower(),
                dietary_flags["meal_type"]
            ],
            
            # Source
            "data_source": "themealdb"
        }

def main():
    """Main processing function"""
    parser = TheMealDBParser()
    
    print("🍳 Starting TheMealDB recipe collection...")
    
    # Get categories
    print("📋 Fetching categories...")
    categories = parser.get_all_categories()
    print(f"   Found {len(categories)} categories")
    
    all_recipes = []
    
    # Process each category
    for i, category_data in enumerate(categories, 1):
        category_name = category_data.get("strCategory", "")
        print(f"\n[{i}/{len(categories)}] Processing category: {category_name}")
        
        # Get meals in this category
        meals = parser.get_meals_by_category(category_name)
        print(f"   Found {len(meals)} meals")
        
        # Process each meal
        for j, meal_summary in enumerate(meals):
            meal_id = meal_summary.get("idMeal")
            if meal_id:
                # Get detailed meal info
                meal_details = parser.get_meal_details(meal_id)
                if meal_details:
                    recipe = parser.process_meal(meal_details, category_name)
                    all_recipes.append(recipe)
                    
                    if (j + 1) % 5 == 0:
                        print(f"     Processed {j + 1}/{len(meals)} meals")
    
    # Add some random meals for diversity
    print(f"\n🎲 Adding random meals for diversity...")
    random_meals = parser.get_random_meals(30)
    for meal in random_meals:
        recipe = parser.process_meal(meal, "miscellaneous")
        all_recipes.append(recipe)
    
    # Save all recipes
    print(f"\n💾 Saving recipes...")
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for recipe in all_recipes:
            f.write(json.dumps(recipe) + "\n")
    
    # Statistics
    cuisines = set(recipe["cuisine"] for recipe in all_recipes)
    vegetarian_count = sum(1 for r in all_recipes if r["dietary_flags"]["is_vegetarian"])
    vegan_count = sum(1 for r in all_recipes if r["dietary_flags"]["is_vegan"])
    
    print(f"\n✅ TheMealDB recipe collection complete!")
    print(f"   Total recipes: {len(all_recipes)}")
    print(f"   Cuisines: {len(cuisines)} ({', '.join(sorted(cuisines)[:5])}...)")
    print(f"   Vegetarian: {vegetarian_count} ({(vegetarian_count/len(all_recipes))*100:.1f}%)")
    print(f"   Vegan: {vegan_count} ({(vegan_count/len(all_recipes))*100:.1f}%)")
    print(f"   Data saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()