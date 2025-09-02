from neo4j import GraphDatabase
import json
import hashlib
from typing import Dict, List, Optional, Any
import os

# ---------- CONFIG ----------
NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"  
NEO4J_PASSWORD = "password"  # Change this!

# Input files
OPENFOODFACTS_FILE = "openfoodfacts_enhanced.jsonl"
USDA_FILE = "usda_ingredients.jsonl"  
THEMEALDB_FILE = "themealdb_recipes.jsonl"
SCRAPED_RECIPES_FILE = "scraped_recipes.jsonl"

# Batch sizes for efficient imports
BATCH_SIZE = 1000
# ----------------------------

class Neo4jImporter:
    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        
    def close(self):
        self.driver.close()
    
    def create_constraints_and_indexes(self):
        """Create constraints and indexes for optimal performance"""
        constraints_queries = [
            # Unique constraints
            "CREATE CONSTRAINT IF NOT EXISTS FOR (u:User) REQUIRE u.user_id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (f:Food) REQUIRE f.food_id IS UNIQUE", 
            "CREATE CONSTRAINT IF NOT EXISTS FOR (r:Recipe) REQUIRE r.recipe_id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (i:Ingredient) REQUIRE i.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Allergen) REQUIRE a.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Cuisine) REQUIRE c.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Nutrient) REQUIRE n.name IS UNIQUE",
            
            # Indexes for performance
            "CREATE INDEX IF NOT EXISTS FOR (f:Food) ON f.nutriscore_grade",
            "CREATE INDEX IF NOT EXISTS FOR (f:Food) ON f.popularity_score",
            "CREATE INDEX IF NOT EXISTS FOR (r:Recipe) ON r.difficulty",
            "CREATE INDEX IF NOT EXISTS FOR (r:Recipe) ON r.total_time_minutes",
            "CREATE INDEX IF NOT EXISTS FOR (u:User) ON u.weight_goal",
        ]
        
        with self.driver.session() as session:
            for query in constraints_queries:
                try:
                    session.run(query)
                    print(f"✓ {query.split(' ')[1]} created")
                except Exception as e:
                    print(f"✗ Error creating constraint/index: {e}")
    
    def clear_database(self):
        """Clear existing data (use with caution!)"""
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            print("🗑️  Database cleared")
    
    def generate_food_id(self, name: str, source: str) -> str:
        """Generate unique food ID"""
        return hashlib.md5(f"{name}_{source}".encode()).hexdigest()[:12]
    
    def generate_recipe_id(self, name: str, source: str) -> str:
        """Generate unique recipe ID"""
        return hashlib.md5(f"{name}_{source}".encode()).hexdigest()[:12]
    
    def import_allergens(self):
        """Import standard allergen nodes"""
        allergens = [
            "gluten", "dairy", "eggs", "fish", "shellfish", 
            "nuts", "peanuts", "soy", "sesame", "sulfites",
            "lupin", "celery", "mustard", "molluscs"
        ]
        
        with self.driver.session() as session:
            session.run("""
                UNWIND $allergens AS allergen
                MERGE (a:Allergen {name: allergen})
                SET a.category = 'allergen'
            """, allergens=allergens)
        
        print(f"✓ Imported {len(allergens)} allergens")
    
    def import_nutrients(self):
        """Import standard nutrient nodes"""
        nutrients = [
            {"name": "calories", "unit": "kcal", "type": "energy"},
            {"name": "protein", "unit": "g", "type": "macronutrient"},
            {"name": "fat", "unit": "g", "type": "macronutrient"},
            {"name": "carbs", "unit": "g", "type": "macronutrient"},
            {"name": "fiber", "unit": "g", "type": "micronutrient"},
            {"name": "sugar", "unit": "g", "type": "micronutrient"},
            {"name": "sodium", "unit": "mg", "type": "micronutrient"},
            {"name": "calcium", "unit": "mg", "type": "micronutrient"},
            {"name": "iron", "unit": "mg", "type": "micronutrient"},
            {"name": "vitamin_c", "unit": "mg", "type": "vitamin"}
        ]
        
        with self.driver.session() as session:
            session.run("""
                UNWIND $nutrients AS nutrient
                MERGE (n:Nutrient {name: nutrient.name})
                SET n.unit = nutrient.unit,
                    n.type = nutrient.type
            """, nutrients=nutrients)
        
        print(f"✓ Imported {len(nutrients)} nutrients")
    
    def import_cuisines_and_categories(self):
        """Import cuisine and category nodes"""
        cuisines = [
            "Italian", "French", "Asian", "Mexican", "Mediterranean", 
            "Indian", "American", "Chinese", "Japanese", "Thai", "International"
        ]
        
        categories = [
            "Breakfast", "Lunch", "Dinner", "Snack", "Dessert",
            "Appetizer", "Main Course", "Side Dish", "Beverage"
        ]
        
        with self.driver.session() as session:
            session.run("""
                UNWIND $cuisines AS cuisine
                MERGE (c:Cuisine {name: cuisine})
            """, cuisines=cuisines)
            
            session.run("""
                UNWIND $categories AS category  
                MERGE (c:Category {name: category})
            """, categories=categories)
        
        print(f"✓ Imported {len(cuisines)} cuisines and {len(categories)} categories")
    
    def import_openfoodfacts_foods(self, batch_size: int = BATCH_SIZE):
        """Import OpenFoodFacts food products"""
        if not os.path.exists(OPENFOODFACTS_FILE):
            print(f"⚠️  {OPENFOODFACTS_FILE} not found, skipping...")
            return
        
        foods_batch = []
        count = 0
        
        print(f"📦 Importing OpenFoodFacts foods...")
        
        with open(OPENFOODFACTS_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    food = json.loads(line)
                    
                    # Prepare food node data
                    food_data = {
                        "food_id": self.generate_food_id(food["product_name"], "openfoodfacts"),
                        "name": food["product_name"],
                        "source": "openfoodfacts",
                        "brands": food.get("brands", []),
                        "countries": food.get("countries", []),
                        "nutriscore_grade": food.get("nutriscore_grade", "unknown"),
                        "nova_group": food.get("nova_group"),
                        "popularity_score": food.get("popularity_score", 0),
                        "completeness_score": food.get("completeness_score", 0),
                        "image_url": food.get("image_url", ""),
                        "ingredients_text": food.get("ingredients_text", ""),
                        
                        # Nutrition data
                        "nutrients": food.get("nutrients_per_100g", {}),
                        "allergens": food.get("allergens", []),
                        "ingredients": food.get("ingredients", [])[:10],  # Limit ingredients
                        "categories": food.get("categories", {})
                    }
                    
                    foods_batch.append(food_data)
                    count += 1
                    
                    # Process batch
                    if len(foods_batch) >= batch_size:
                        self._process_food_batch(foods_batch)
                        foods_batch = []
                        print(f"   Processed {count} foods...")
                        
                except (json.JSONDecodeError, KeyError) as e:
                    continue
        
        # Process remaining foods
        if foods_batch:
            self._process_food_batch(foods_batch)
        
        print(f"✓ Imported {count} OpenFoodFacts foods")
    
    def _process_food_batch(self, foods_batch: List[Dict]):
        """Process a batch of foods with relationships"""
        with self.driver.session() as session:
            # Create food nodes
            session.run("""
                UNWIND $foods AS food
                MERGE (f:Food {food_id: food.food_id})
                SET f += food
                REMOVE f.nutrients, f.allergens, f.ingredients, f.categories
            """, foods=foods_batch)
            
            # Create nutrition relationships
            session.run("""
                UNWIND $foods AS food
                MATCH (f:Food {food_id: food.food_id})
                UNWIND keys(food.nutrients) AS nutrient_key
                MATCH (n:Nutrient) 
                WHERE n.name = CASE nutrient_key
                    WHEN 'energy_kcal' THEN 'calories'
                    WHEN 'protein_g' THEN 'protein'
                    WHEN 'fat_g' THEN 'fat' 
                    WHEN 'carbs_g' THEN 'carbs'
                    WHEN 'fiber_g' THEN 'fiber'
                    WHEN 'sugar_g' THEN 'sugar'
                    WHEN 'sodium_g' THEN 'sodium'
                    ELSE null
                END
                WHERE food.nutrients[nutrient_key] IS NOT NULL
                MERGE (f)-[r:HAS_NUTRIENT]->(n)
                SET r.amount_per_100g = food.nutrients[nutrient_key],
                    r.unit = n.unit
            """, foods=foods_batch)
            
            # Create allergen relationships
            session.run("""
                UNWIND $foods AS food
                MATCH (f:Food {food_id: food.food_id})
                UNWIND food.allergens AS allergen_name
                MATCH (a:Allergen {name: allergen_name})
                MERGE (f)-[:CONTAINS_ALLERGEN]->(a)
            """, foods=foods_batch)
            
            # Create ingredient relationships
            session.run("""
                UNWIND $foods AS food
                MATCH (f:Food {food_id: food.food_id})
                UNWIND food.ingredients AS ingredient_name
                MERGE (i:Ingredient {name: ingredient_name})
                MERGE (f)-[:CONTAINS_INGREDIENT]->(i)
            """, foods=foods_batch)
    
    def import_usda_ingredients(self):
        """Import USDA ingredient nutrition data"""
        if not os.path.exists(USDA_FILE):
            print(f"⚠️  {USDA_FILE} not found, skipping...")
            return
        
        count = 0
        print(f"🥕 Importing USDA ingredients...")
        
        with open(USDA_FILE, 'r', encoding='utf-8') as f:
            ingredients_batch = []
            
            for line in f:
                try:
                    ingredient = json.loads(line)
                    
                    ingredient_data = {
                        "name": ingredient["ingredient_name"].lower(),
                        "fdc_id": ingredient["fdc_id"],
                        "description": ingredient.get("description", ""),
                        "food_category": ingredient.get("food_category", ""),
                        "scientific_name": ingredient.get("scientific_name", ""),
                        "source": "usda",
                        "nutrients": ingredient.get("nutrients_per_100g", {})
                    }
                    
                    ingredients_batch.append(ingredient_data)
                    count += 1
                    
                    if len(ingredients_batch) >= BATCH_SIZE:
                        self._process_ingredient_batch(ingredients_batch)
                        ingredients_batch = []
                        print(f"   Processed {count} ingredients...")
                        
                except (json.JSONDecodeError, KeyError):
                    continue
            
            # Process remaining
            if ingredients_batch:
                self._process_ingredient_batch(ingredients_batch)
        
        print(f"✓ Imported {count} USDA ingredients")
    
    def _process_ingredient_batch(self, ingredients_batch: List[Dict]):
        """Process batch of ingredients with nutrition relationships"""
        with self.driver.session() as session:
            # Create/update ingredient nodes
            session.run("""
                UNWIND $ingredients AS ingredient
                MERGE (i:Ingredient {name: ingredient.name})
                SET i.fdc_id = ingredient.fdc_id,
                    i.description = ingredient.description,
                    i.food_category = ingredient.food_category,
                    i.scientific_name = ingredient.scientific_name,
                    i.usda_verified = true
                REMOVE i.nutrients
            """, ingredients=ingredients_batch)
            
            # Create nutrition relationships for ingredients
            session.run("""
                UNWIND $ingredients AS ingredient
                MATCH (i:Ingredient {name: ingredient.name})
                UNWIND keys(ingredient.nutrients) AS nutrient_key
                MATCH (n:Nutrient)
                WHERE n.name = CASE nutrient_key
                    WHEN 'energy_kcal' THEN 'calories'
                    WHEN 'protein_g' THEN 'protein'
                    WHEN 'fat_g' THEN 'fat'
                    WHEN 'carbs_g' THEN 'carbs'
                    WHEN 'fiber_g' THEN 'fiber'
                    WHEN 'sugar_g' THEN 'sugar'
                    WHEN 'sodium_mg' THEN 'sodium'
                    WHEN 'calcium_mg' THEN 'calcium'
                    WHEN 'iron_mg' THEN 'iron'
                    WHEN 'vitamin_c_mg' THEN 'vitamin_c'
                    ELSE null
                END
                WHERE ingredient.nutrients[nutrient_key] IS NOT NULL AND ingredient.nutrients[nutrient_key] > 0
                MERGE (i)-[r:HAS_NUTRIENT]->(n)
                SET r.amount_per_100g = ingredient.nutrients[nutrient_key],
                    r.unit = n.unit,
                    r.verified = true
            """, ingredients=ingredients_batch)
    
    def import_recipes(self, recipe_file: str, source_name: str):
        """Import recipes from any source"""
        if not os.path.exists(recipe_file):
            print(f"⚠️  {recipe_file} not found, skipping...")
            return
        
        count = 0
        print(f"🍳 Importing {source_name} recipes...")
        
        with open(recipe_file, 'r', encoding='utf-8') as f:
            recipes_batch = []
            
            for line in f:
                try:
                    recipe = json.loads(line)
                    
                    recipe_data = {
                        "recipe_id": self.generate_recipe_id(recipe["recipe_name"], source_name),
                        "name": recipe["recipe_name"],
                        "source": source_name,
                        "servings": recipe.get("servings_estimate", 4),
                        "prep_time": recipe.get("prep_time_minutes", 0),
                        "cook_time": recipe.get("cook_time_minutes", 0),
                        "total_time": recipe.get("total_time_minutes", 0),
                        "difficulty": recipe.get("difficulty", "medium"),
                        "image_url": recipe.get("image_url", ""),
                        "source_url": recipe.get("source_url", ""),
                        "video_url": recipe.get("video_url", ""),
                        
                        # Data for relationships
                        "cuisine": recipe.get("cuisine", "International"),
                        "category": recipe.get("category", "Main Course"),
                        "ingredients": recipe.get("ingredients", []),
                        "instructions": recipe.get("instructions", []),
                        "nutrition": recipe.get("nutrition_per_serving", {}),
                        "dietary_flags": recipe.get("dietary_flags", {})
                    }
                    
                    recipes_batch.append(recipe_data)
                    count += 1
                    
                    if len(recipes_batch) >= BATCH_SIZE:
                        self._process_recipe_batch(recipes_batch)
                        recipes_batch = []
                        print(f"   Processed {count} recipes...")
                        
                except (json.JSONDecodeError, KeyError):
                    continue
            
            # Process remaining
            if recipes_batch:
                self._process_recipe_batch(recipes_batch)
        
        print(f"✓ Imported {count} {source_name} recipes")
    
    def _process_recipe_batch(self, recipes_batch: List[Dict]):
        """Process batch of recipes with all relationships"""
        with self.driver.session() as session:
            # Create recipe nodes
            session.run("""
                UNWIND $recipes AS recipe
                MERGE (r:Recipe {recipe_id: recipe.recipe_id})
                SET r += recipe
                REMOVE r.cuisine, r.category, r.ingredients, r.instructions, r.nutrition, r.dietary_flags
            """, recipes=recipes_batch)
            
            # Create cuisine relationships
            session.run("""
                UNWIND $recipes AS recipe
                MATCH (r:Recipe {recipe_id: recipe.recipe_id})
                MERGE (c:Cuisine {name: recipe.cuisine})
                MERGE (r)-[:BELONGS_TO_CUISINE]->(c)
            """, recipes=recipes_batch)
            
            # Create category relationships  
            session.run("""
                UNWIND $recipes AS recipe
                MATCH (r:Recipe {recipe_id: recipe.recipe_id})
                MERGE (cat:Category {name: recipe.category})
                MERGE (r)-[:IN_CATEGORY]->(cat)
            """, recipes=recipes_batch)
            
            # Create ingredient relationships
            session.run("""
                UNWIND $recipes AS recipe
                MATCH (r:Recipe {recipe_id: recipe.recipe_id})
                UNWIND recipe.ingredients AS ingredient_data
                MERGE (i:Ingredient {name: ingredient_data.name})
                MERGE (r)-[rel:REQUIRES]->(i)
                SET rel.measure = ingredient_data.measure,
                    rel.order = ingredient_data.order
            """, recipes=recipes_batch)
            
            # Add dietary flags as properties and relationships
            session.run("""
                UNWIND $recipes AS recipe
                MATCH (r:Recipe {recipe_id: recipe.recipe_id})
                SET r.is_vegetarian = recipe.dietary_flags.is_vegetarian,
                    r.is_vegan = recipe.dietary_flags.is_vegan,
                    r.is_pescatarian = recipe.dietary_flags.is_pescatarian,
                    r.contains_dairy = recipe.dietary_flags.contains_dairy,
                    r.contains_eggs = recipe.dietary_flags.contains_eggs,
                    r.meal_type = recipe.dietary_flags.meal_type
            """, recipes=recipes_batch)

def main():
    """Main import process"""
    print("🚀 Starting Neo4j import process...")
    
    # Initialize importer
    importer = Neo4jImporter(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    
    try:
        # Ask user about clearing database
        response = input("⚠️  Clear existing database? [y/N]: ").lower().strip()
        if response == 'y':
            importer.clear_database()
        
        print("\n📋 Setting up database schema...")
        importer.create_constraints_and_indexes()
        
        print("\n🏗️  Importing base data...")
        importer.import_allergens()
        importer.import_nutrients() 
        importer.import_cuisines_and_categories()
        
        print("\n📊 Importing data sources...")
        importer.import_openfoodfacts_foods()
        importer.import_usda_ingredients()
        
        # Import all recipe sources
        recipe_sources = [
            (THEMEALDB_FILE, "themealdb"),
            (SCRAPED_RECIPES_FILE, "web_scraping")
        ]
        
        for recipe_file, source_name in recipe_sources:
            importer.import_recipes(recipe_file, source_name)
        
        print("\n✅ Neo4j import complete!")
        print("   Your food recommendation knowledge graph is ready!")
        print("   Connect to Neo4j Browser to explore the data")
        
    except Exception as e:
        print(f"❌ Import failed: {e}")
    finally:
        importer.close()

if __name__ == "__main__":
    main()