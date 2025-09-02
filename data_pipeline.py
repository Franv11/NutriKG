import os
import subprocess
import sys
from datetime import datetime
import argparse

# ---------- CONFIG ----------
PIPELINE_STEPS = [
    {
        "name": "Enhanced OpenFoodFacts Processing",
        "script": "enhanced_openfoodfacts.py",
        "description": "Process OpenFoodFacts data with enhanced features for collaborative filtering",
        "optional": False,
        "estimated_time": "60-120 minutes (depending on dataset size)"
    },
    {
        "name": "USDA Ingredient Nutrition Fetching", 
        "script": "usda_nutrition_fetcher.py",
        "description": "Fetch detailed nutrition data for common ingredients from USDA API",
        "optional": True,
        "estimated_time": "15-20 minutes"
    },
    {
        "name": "TheMealDB Recipe Collection",
        "script": "themealdb_parser.py", 
        "description": "Collect recipes from TheMealDB with ingredient relationships",
        "optional": False,
        "estimated_time": "5-10 minutes"
    },
    {
        "name": "Web Recipe Scraping",
        "script": "recipe_scraper.py",
        "description": "Ethically scrape additional recipes from structured data sites",
        "optional": True,
        "estimated_time": "10-30 minutes"
    },
    {
        "name": "Neo4j Knowledge Graph Import",
        "script": "neo4j_importer.py",
        "description": "Import all processed data into Neo4j knowledge graph",
        "optional": False,
        "estimated_time": "10-30 minutes"
    }
]

# Output files to check
EXPECTED_FILES = [
    "openfoodfacts_enhanced.jsonl",
    "usda_ingredients.jsonl", 
    "themealdb_recipes.jsonl",
    "scraped_recipes.jsonl"
]
# ----------------------------

class DataPipelineOrchestrator:
    def __init__(self):
        self.start_time = datetime.now()
        self.completed_steps = []
        self.failed_steps = []
        
    def print_banner(self):
        """Print pipeline banner"""
        print("=" * 70)
        print("🍽️  NUTRIKG DATA PIPELINE ORCHESTRATOR")
        print("   Neo4j Food Recommendation System Data Collection")
        print("=" * 70)
        print(f"Started: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print()
    
    def check_prerequisites(self):
        """Check if required files and dependencies exist"""
        print("🔍 Checking prerequisites...")
        
        issues = []
        
        # Check Python packages
        required_packages = ["requests", "beautifulsoup4", "neo4j"]
        for package in required_packages:
            try:
                __import__(package)
                print(f"   ✓ {package} available")
            except ImportError:
                issues.append(f"Missing package: {package}")
                print(f"   ✗ {package} missing")
        
        # Check if OpenFoodFacts data exists
        openfoodfacts_path = r"C:\Users\franc\Downloads\openfoodfacts-products.jsonl\openfoodfacts-products.jsonl"
        if os.path.exists(openfoodfacts_path):
            size_gb = os.path.getsize(openfoodfacts_path) / (1024**3)
            print(f"   ✓ OpenFoodFacts data found ({size_gb:.1f} GB)")
        else:
            issues.append("OpenFoodFacts dataset not found")
            print(f"   ⚠️  OpenFoodFacts data not found at: {openfoodfacts_path}")
            print("      Download from: https://world.openfoodfacts.org/data")
        
        # Check Neo4j (optional, just warn)
        if not self.check_neo4j_connection():
            print("   ⚠️  Neo4j not accessible (will be needed for final import)")
        else:
            print("   ✓ Neo4j connection available")
        
        if issues:
            print(f"\n❌ {len(issues)} prerequisites not met:")
            for issue in issues:
                print(f"   • {issue}")
            print("\nInstall missing packages with:")
            print("   pip install requests beautifulsoup4 neo4j")
            return False
        
        print("✅ All prerequisites met")
        return True
    
    def check_neo4j_connection(self) -> bool:
        """Check if Neo4j is accessible"""
        try:
            from neo4j import GraphDatabase
            driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password"))
            with driver.session() as session:
                session.run("RETURN 1")
            driver.close()
            return True
        except:
            return False
    
    def show_pipeline_overview(self):
        """Show overview of pipeline steps"""
        print("\n📋 Pipeline Overview:")
        print("-" * 70)
        
        total_time_min = 0
        for i, step in enumerate(PIPELINE_STEPS, 1):
            status = "✅ Required" if not step["optional"] else "⚪ Optional"
            print(f"{i}. {step['name']} ({status})")
            print(f"   📄 {step['description']}")
            print(f"   ⏱️  Estimated time: {step['estimated_time']}")
            print()
            
            # Add to total (rough estimate)
            if "60-120" in step['estimated_time']:
                total_time_min += 90
            elif "15-20" in step['estimated_time']:
                total_time_min += 17
            elif "5-10" in step['estimated_time']:
                total_time_min += 7
            elif "10-30" in step['estimated_time']:
                total_time_min += 20
        
        print(f"📊 Total estimated time: {total_time_min//60}h {total_time_min%60}m")
    
    def run_step(self, step: dict, step_num: int, skip_optional: bool = False) -> bool:
        """Run a single pipeline step"""
        if step["optional"] and skip_optional:
            print(f"⏭️  [{step_num}/{len(PIPELINE_STEPS)}] Skipping optional: {step['name']}")
            return True
        
        print(f"🚀 [{step_num}/{len(PIPELINE_STEPS)}] Starting: {step['name']}")
        print(f"   📝 {step['description']}")
        
        script_path = step["script"]
        if not os.path.exists(script_path):
            print(f"   ❌ Script not found: {script_path}")
            return False
        
        try:
            # Run the script
            print(f"   ⚡ Executing: python {script_path}")
            result = subprocess.run(
                [sys.executable, script_path], 
                capture_output=False,  # Show output in real-time
                text=True,
                timeout=7200  # 2 hour timeout
            )
            
            if result.returncode == 0:
                print(f"   ✅ {step['name']} completed successfully")
                self.completed_steps.append(step['name'])
                return True
            else:
                print(f"   ❌ {step['name']} failed with exit code {result.returncode}")
                self.failed_steps.append(step['name'])
                return False
                
        except subprocess.TimeoutExpired:
            print(f"   ⏰ {step['name']} timed out (2+ hours)")
            self.failed_steps.append(step['name'])
            return False
        except Exception as e:
            print(f"   ❌ {step['name']} failed with error: {e}")
            self.failed_steps.append(step['name'])
            return False
    
    def check_outputs(self):
        """Check if expected output files were created"""
        print("\n📁 Checking output files...")
        
        for file_path in EXPECTED_FILES:
            if os.path.exists(file_path):
                size_mb = os.path.getsize(file_path) / (1024**2)
                print(f"   ✅ {file_path} ({size_mb:.1f} MB)")
            else:
                print(f"   ❌ {file_path} missing")
    
    def show_summary(self):
        """Show pipeline execution summary"""
        end_time = datetime.now()
        duration = end_time - self.start_time
        
        print("\n" + "=" * 70)
        print("📊 PIPELINE EXECUTION SUMMARY")
        print("=" * 70)
        print(f"Started:   {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Completed: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Duration:  {duration}")
        print()
        
        if self.completed_steps:
            print("✅ Completed steps:")
            for step in self.completed_steps:
                print(f"   • {step}")
            print()
        
        if self.failed_steps:
            print("❌ Failed steps:")
            for step in self.failed_steps:
                print(f"   • {step}")
            print()
        
        success_rate = len(self.completed_steps) / len(PIPELINE_STEPS) * 100
        print(f"📈 Success rate: {success_rate:.1f}% ({len(self.completed_steps)}/{len(PIPELINE_STEPS)})")
        
        if success_rate == 100:
            print("\n🎉 Pipeline completed successfully!")
            print("   Your NutriKG knowledge graph is ready for Neo4j!")
        elif success_rate >= 60:
            print("\n⚠️  Pipeline mostly successful with some issues")
            print("   Check failed steps and retry if needed")
        else:
            print("\n❌ Pipeline had significant failures")
            print("   Review errors and fix issues before proceeding")
    
    def run_full_pipeline(self, skip_optional: bool = False):
        """Run the complete data pipeline"""
        self.print_banner()
        
        # Prerequisites check
        if not self.check_prerequisites():
            print("\n❌ Prerequisites not met. Please fix issues and retry.")
            return False
        
        # Show overview
        self.show_pipeline_overview()
        
        # Confirm execution
        if not skip_optional:
            response = input("\n🤔 Run full pipeline including optional steps? [y/N]: ").lower().strip()
            skip_optional = response != 'y'
        
        print(f"\n🚀 Starting pipeline execution (skip_optional={skip_optional})...")
        print("-" * 70)
        
        # Run each step
        for i, step in enumerate(PIPELINE_STEPS, 1):
            success = self.run_step(step, i, skip_optional)
            
            if not success and not step["optional"]:
                print(f"\n❌ Critical step failed: {step['name']}")
                response = input("Continue with remaining steps? [y/N]: ").lower().strip()
                if response != 'y':
                    break
            
            print("-" * 70)
        
        # Check outputs
        self.check_outputs()
        
        # Show summary
        self.show_summary()
        
        return len(self.failed_steps) == 0

def main():
    """Main function with command line interface"""
    parser = argparse.ArgumentParser(description="NutriKG Data Pipeline Orchestrator")
    parser.add_argument("--skip-optional", action="store_true", help="Skip optional steps")
    parser.add_argument("--list-steps", action="store_true", help="List pipeline steps and exit")
    
    args = parser.parse_args()
    
    orchestrator = DataPipelineOrchestrator()
    
    if args.list_steps:
        orchestrator.show_pipeline_overview()
        return
    
    # Run the pipeline
    success = orchestrator.run_full_pipeline(skip_optional=args.skip_optional)
    
    if success:
        print("\n🎯 Next steps:")
        print("   1. Verify Neo4j is running")  
        print("   2. Connect to Neo4j Browser: http://localhost:7474")
        print("   3. Start building your recommendation algorithms!")
        sys.exit(0)
    else:
        print("\n🔧 Fix the issues above and rerun the pipeline")
        sys.exit(1)

if __name__ == "__main__":
    main()