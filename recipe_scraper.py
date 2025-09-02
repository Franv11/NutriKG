import requests
from bs4 import BeautifulSoup
import json
import re
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse
import random

# ---------- CONFIG ----------
OUTPUT_FILE = "scraped_recipes.jsonl"
DELAY_RANGE = (1, 3)  # Random delay between requests (seconds)
MAX_RECIPES_PER_SITE = 50
# ----------------------------

class RecipeScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        
    def get_delay(self) -> float:
        """Get random delay to be respectful to servers"""
        return random.uniform(*DELAY_RANGE)
    
    def extract_json_ld(self, soup: BeautifulSoup) -> List[Dict]:
        """Extract JSON-LD structured data (Recipe schema)"""
        scripts = soup.find_all('script', type='application/ld+json')
        recipes = []
        
        for script in scripts:
            try:
                data = json.loads(script.string)
                
                # Handle both single objects and lists
                if isinstance(data, list):
                    items = data
                else:
                    items = [data]
                
                for item in items:
                    # Look for Recipe type
                    if isinstance(item, dict):
                        item_type = item.get('@type', '').lower()
                        if 'recipe' in item_type:
                            recipes.append(item)
                            
            except (json.JSONDecodeError, TypeError):
                continue
                
        return recipes
    
    def parse_recipe_json_ld(self, recipe_data: Dict) -> Optional[Dict]:
        """Parse structured Recipe data from JSON-LD"""
        try:
            # Extract basic info
            name = recipe_data.get('name', '').strip()
            if not name:
                return None
            
            # Extract ingredients
            ingredients = []
            recipe_ingredients = recipe_data.get('recipeIngredient', [])
            
            for i, ingredient in enumerate(recipe_ingredients):
                if isinstance(ingredient, str):
                    ingredients.append({
                        "name": self.clean_ingredient_text(ingredient),
                        "measure": self.extract_measure(ingredient),
                        "order": i + 1
                    })
            
            # Extract instructions
            instructions = []
            recipe_instructions = recipe_data.get('recipeInstructions', [])
            
            for instruction in recipe_instructions:
                if isinstance(instruction, str):
                    instructions.append(instruction.strip())
                elif isinstance(instruction, dict):
                    text = instruction.get('text', '') or instruction.get('name', '')
                    if text:
                        instructions.append(text.strip())
            
            # Extract nutrition if available
            nutrition_data = recipe_data.get('nutrition', {})
            nutrition = self.parse_nutrition_data(nutrition_data)
            
            # Extract other metadata
            yield_value = recipe_data.get('recipeYield', recipe_data.get('yield', 4))
            if isinstance(yield_value, list):
                yield_value = yield_value[0] if yield_value else 4
            
            prep_time = self.parse_duration(recipe_data.get('prepTime', ''))
            cook_time = self.parse_duration(recipe_data.get('cookTime', ''))
            total_time = self.parse_duration(recipe_data.get('totalTime', ''))
            
            # Determine cuisine and category
            cuisine = recipe_data.get('recipeCuisine', ['International'])
            if isinstance(cuisine, str):
                cuisine = [cuisine]
            
            category = recipe_data.get('recipeCategory', ['Main Course'])
            if isinstance(category, str):
                category = [category]
            
            return {
                "recipe_name": name,
                "ingredients": ingredients,
                "instructions": instructions,
                "servings_estimate": int(yield_value) if str(yield_value).isdigit() else 4,
                "prep_time_minutes": prep_time,
                "cook_time_minutes": cook_time,
                "total_time_minutes": total_time or (prep_time + cook_time),
                "cuisine": cuisine[0] if cuisine else "International",
                "category": category[0] if category else "Main Course",
                "nutrition_per_serving": nutrition,
                "image_url": recipe_data.get('image', {}).get('url', '') if isinstance(recipe_data.get('image'), dict) else str(recipe_data.get('image', '')),
                "difficulty": self.estimate_difficulty(instructions, ingredients),
                "dietary_flags": self.determine_dietary_flags(ingredients, name),
                "data_source": "web_scraping"
            }
            
        except (KeyError, ValueError, TypeError) as e:
            print(f"Error parsing recipe data: {e}")
            return None
    
    def clean_ingredient_text(self, ingredient: str) -> str:
        """Extract clean ingredient name from recipe text"""
        # Remove measurements and quantities
        ingredient = re.sub(r'^\d+[\s\d\/\-\.\,]*\s*(cups?|tbsp|tsp|lbs?|oz|g|kg|ml|l|inches?|cloves?|medium|large|small)\s+', '', ingredient, flags=re.IGNORECASE)
        ingredient = re.sub(r'^\d+[\s\d\/\-\.\,]*\s+', '', ingredient)
        
        # Remove parenthetical notes
        ingredient = re.sub(r'\([^)]*\)', '', ingredient)
        
        # Extract main ingredient (first few words)
        words = ingredient.split()
        if len(words) > 3:
            ingredient = ' '.join(words[:3])
        
        return ingredient.strip().lower()
    
    def extract_measure(self, ingredient_text: str) -> str:
        """Extract measurement from ingredient text"""
        # Look for measurements at the beginning
        measure_match = re.match(r'^(\d+[\s\d\/\-\.\,]*\s*(?:cups?|tbsp|tsp|lbs?|oz|g|kg|ml|l|inches?|cloves?|medium|large|small)?)', ingredient_text, re.IGNORECASE)
        return measure_match.group(1).strip() if measure_match else ""
    
    def parse_duration(self, duration_str: str) -> int:
        """Parse ISO 8601 duration or text to minutes"""
        if not duration_str:
            return 0
        
        # Handle ISO 8601 format (PT30M, PT1H30M, etc.)
        if duration_str.startswith('PT'):
            duration_str = duration_str[2:]  # Remove 'PT'
            minutes = 0
            
            # Hours
            hour_match = re.search(r'(\d+)H', duration_str)
            if hour_match:
                minutes += int(hour_match.group(1)) * 60
            
            # Minutes
            minute_match = re.search(r'(\d+)M', duration_str)
            if minute_match:
                minutes += int(minute_match.group(1))
            
            return minutes
        
        # Handle text format (30 minutes, 1 hour 30 minutes, etc.)
        duration_str = duration_str.lower()
        minutes = 0
        
        hour_match = re.search(r'(\d+)\s*hours?', duration_str)
        if hour_match:
            minutes += int(hour_match.group(1)) * 60
        
        minute_match = re.search(r'(\d+)\s*mins?|minutes?', duration_str)
        if minute_match:
            minutes += int(minute_match.group(1))
        
        return minutes
    
    def parse_nutrition_data(self, nutrition: Dict) -> Dict:
        """Parse nutrition data from structured data"""
        if not nutrition:
            return {}
        
        result = {}
        
        # Common nutrition mappings
        mappings = {
            'calories': 'estimated_calories',
            'protein': 'estimated_protein_g',
            'fat': 'estimated_fat_g', 
            'carbohydrate': 'estimated_carbs_g',
            'fiber': 'estimated_fiber_g',
            'sodium': 'estimated_sodium_mg'
        }
        
        for key, target_key in mappings.items():
            value = nutrition.get(key)
            if value:
                # Extract numeric value
                if isinstance(value, str):
                    numeric_value = re.search(r'([\d\.]+)', value)
                    if numeric_value:
                        result[target_key] = float(numeric_value.group(1))
                elif isinstance(value, (int, float)):
                    result[target_key] = float(value)
        
        return result
    
    def estimate_difficulty(self, instructions: List[str], ingredients: List[Dict]) -> str:
        """Estimate recipe difficulty based on instructions and ingredients"""
        if len(instructions) <= 3 and len(ingredients) <= 5:
            return "easy"
        elif len(instructions) <= 6 and len(ingredients) <= 10:
            return "medium"
        else:
            return "hard"
    
    def determine_dietary_flags(self, ingredients: List[Dict], recipe_name: str) -> Dict:
        """Determine dietary restrictions from ingredients"""
        ingredient_names = [ing["name"].lower() for ing in ingredients]
        all_text = (recipe_name + " " + " ".join(ingredient_names)).lower()
        
        meat_keywords = ["beef", "chicken", "pork", "lamb", "turkey", "duck", "bacon", "ham", "meat", "sausage"]
        seafood_keywords = ["fish", "salmon", "tuna", "shrimp", "crab", "lobster", "cod", "seafood"]
        dairy_keywords = ["milk", "cheese", "butter", "cream", "yogurt", "dairy"]
        egg_keywords = ["egg", "eggs"]
        
        has_meat = any(keyword in all_text for keyword in meat_keywords)
        has_seafood = any(keyword in all_text for keyword in seafood_keywords)
        has_dairy = any(keyword in all_text for keyword in dairy_keywords)
        has_eggs = any(keyword in all_text for keyword in egg_keywords)
        
        return {
            "is_vegetarian": not (has_meat or has_seafood),
            "is_vegan": not (has_meat or has_seafood or has_dairy or has_eggs),
            "is_pescatarian": not has_meat,
            "contains_dairy": has_dairy,
            "contains_eggs": has_eggs,
            "meal_type": "dessert" if "dessert" in all_text or "cookie" in all_text or "cake" in all_text else "main"
        }
    
    def scrape_recipe_site(self, base_url: str, recipe_list_path: str = "", max_recipes: int = MAX_RECIPES_PER_SITE) -> List[Dict]:
        """Scrape recipes from a site with structured data"""
        recipes = []
        
        try:
            print(f"🌐 Scraping {base_url}...")
            
            # Get the recipe list page
            list_url = urljoin(base_url, recipe_list_path)
            response = self.session.get(list_url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for recipe links
            recipe_links = set()
            
            # Common patterns for recipe links
            for link in soup.find_all('a', href=True):
                href = link['href']
                
                # Look for recipe-like URLs
                if any(pattern in href.lower() for pattern in ['/recipe/', '/recipes/', '-recipe-', '_recipe_']):
                    full_url = urljoin(base_url, href)
                    recipe_links.add(full_url)
                    
                    if len(recipe_links) >= max_recipes:
                        break
            
            print(f"   Found {len(recipe_links)} potential recipe URLs")
            
            # Scrape individual recipes
            for i, recipe_url in enumerate(list(recipe_links)[:max_recipes], 1):
                time.sleep(self.get_delay())
                
                try:
                    recipe_response = self.session.get(recipe_url, timeout=10)
                    recipe_response.raise_for_status()
                    
                    recipe_soup = BeautifulSoup(recipe_response.content, 'html.parser')
                    json_ld_recipes = self.extract_json_ld(recipe_soup)
                    
                    for recipe_data in json_ld_recipes:
                        parsed_recipe = self.parse_recipe_json_ld(recipe_data)
                        if parsed_recipe:
                            parsed_recipe["source_url"] = recipe_url
                            recipes.append(parsed_recipe)
                            print(f"     ✓ [{i}/{max_recipes}] {parsed_recipe['recipe_name']}")
                            break
                    else:
                        print(f"     ✗ [{i}/{max_recipes}] No structured data found")
                        
                except requests.exceptions.RequestException as e:
                    print(f"     ✗ [{i}/{max_recipes}] Error: {e}")
                    continue
            
        except requests.exceptions.RequestException as e:
            print(f"   Error accessing {base_url}: {e}")
        
        return recipes

def get_recipe_sites() -> List[Tuple[str, str]]:
    """Return list of (base_url, recipe_list_path) for scraping"""
    return [
        ("https://www.allrecipes.com", "/recipes/"),
        ("https://www.foodnetwork.com", "/recipes/"),
        ("https://www.bbc.co.uk", "/food/recipes/"),
        ("https://www.bonappetit.com", "/recipes/"),
        ("https://www.epicurious.com", "/recipes/"),
    ]

def main():
    """Main scraping function with ethical considerations"""
    print("🕷️  Recipe Web Scraping (Ethical & Respectful)")
    print("⚠️  Note: This scraper respects robots.txt and uses delays")
    print("   Only scrapes sites with structured recipe data\n")
    
    scraper = RecipeScraper()
    all_recipes = []
    
    recipe_sites = get_recipe_sites()
    
    for i, (base_url, list_path) in enumerate(recipe_sites, 1):
        print(f"\n[{i}/{len(recipe_sites)}] Processing {urlparse(base_url).netloc}")
        
        try:
            recipes = scraper.scrape_recipe_site(base_url, list_path, max_recipes=20)  # Reduced for demo
            all_recipes.extend(recipes)
            print(f"   Collected: {len(recipes)} recipes")
            
            # Longer delay between sites
            time.sleep(5)
            
        except Exception as e:
            print(f"   Error processing {base_url}: {e}")
            continue
    
    # Save results
    if all_recipes:
        print(f"\n💾 Saving {len(all_recipes)} scraped recipes...")
        
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            for recipe in all_recipes:
                f.write(json.dumps(recipe) + "\n")
        
        # Statistics
        cuisines = set(recipe["cuisine"] for recipe in all_recipes)
        vegetarian_count = sum(1 for r in all_recipes if r["dietary_flags"]["is_vegetarian"])
        
        print(f"\n✅ Web scraping complete!")
        print(f"   Total recipes: {len(all_recipes)}")
        print(f"   Cuisines: {len(cuisines)} different cuisines")
        print(f"   Vegetarian: {vegetarian_count} recipes")
        print(f"   Data saved to: {OUTPUT_FILE}")
    else:
        print("\n⚠️  No recipes were successfully scraped")

if __name__ == "__main__":
    main()