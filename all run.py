import subprocess
import sys

def run_script(script_name):
    print(f"==========================================")
    print(f"🚀 Starting: {script_name}")
    print(f"==========================================")
    
    try:
        # sys.executable ensures the script uses your active virtual environment
        result = subprocess.run([sys.executable, script_name], check=True)
        print(f"\n✅ [SUCCESS] {script_name} completed.\n")
        
    except subprocess.CalledProcessError as e:
        # If a script crashes, this catches the error and stops the pipeline
        print(f"\n❌ [ERROR] {script_name} failed with exit code {e.returncode}.")
        print("🛑 Halting the execution pipeline to prevent bad data.")
        sys.exit(1)
    except FileNotFoundError:
        print(f"\n❌ [ERROR] Could not find {script_name}. Make sure it is in the same folder.")
        sys.exit(1)

if __name__ == "__main__":
    # The exact order you want the scripts to run
    pipeline = [
        "orchestrator.py",
        "scraper.py",
        "profit_calculator.py"
    ]

    print("Starting the Full E-commerce Automation Pipeline...\n")
    
    for script in pipeline:
        run_script(script)
        
    print("🎉 All scripts executed successfully! Check your CSV files for the winners.")