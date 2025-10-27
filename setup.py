#!/usr/bin/env python3
"""
Initial setup script for Legal Document Crawler
Prepares environment and validates configuration
"""

import os
import sys
import json
import platform
import subprocess
from pathlib import Path

def print_header():
    """Print welcome header"""
    print("\n" + "=" * 60)
    print(" LEGAL DOCUMENT CRAWLER - SETUP ".center(60))
    print("=" * 60)
    print()

def check_python():
    """Check Python version"""
    print("🐍 Checking Python version...")
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        print(f"  ❌ Python {version.major}.{version.minor} detected")
        print("  ⚠️  Python 3.8+ is required")
        return False
    print(f"  ✅ Python {version.major}.{version.minor}.{version.micro} detected")
    return True

def create_directories():
    """Create necessary directories"""
    print("\n📁 Creating directory structure...")
    directories = [
        "data/raw",
        "data/processed",
        "data/exports",
        "data/raw/documents",
        "logs",
        "config"
    ]
    
    for dir_path in directories:
        Path(dir_path).mkdir(parents=True, exist_ok=True)
        print(f"  ✅ {dir_path}")
    
    return True

def setup_virtual_env():
    """Setup virtual environment"""
    print("\n🔧 Setting up virtual environment...")
    
    if Path("venv").exists():
        print("  ℹ️  Virtual environment already exists")
        return True
    
    try:
        subprocess.run([sys.executable, "-m", "venv", "venv"], check=True)
        print("  ✅ Virtual environment created")
        
        # Get pip path based on OS
        if platform.system() == "Windows":
            pip_path = Path("venv/Scripts/pip.exe")
        else:
            pip_path = Path("venv/bin/pip")
        
        # Upgrade pip
        subprocess.run([str(pip_path), "install", "--upgrade", "pip"], 
                      check=True, capture_output=True)
        print("  ✅ pip upgraded")
        
        # Install requirements
        print("  📦 Installing dependencies (this may take a while)...")
        subprocess.run([str(pip_path), "install", "-r", "requirements.txt"], 
                      check=True, capture_output=True)
        print("  ✅ Dependencies installed")
        
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"  ❌ Failed to setup virtual environment: {e}")
        return False
    except Exception as e:
        print(f"  ❌ Unexpected error: {e}")
        return False

def create_config_templates():
    """Create configuration file templates"""
    print("\n⚙️  Creating configuration templates...")
    
    # Check if config.json exists
    config_file = Path("config/config.json")
    if not config_file.exists():
        print("  ✅ config/config.json already exists")
    else:
        print("  ℹ️  config/config.json created")
    
    # Create scheduler config
    scheduler_config = {
        "schedules": [
            {
                "name": "daily_full_crawl",
                "type": "daily",
                "time": "02:00",
                "command": "python src/run_pipeline.py",
                "enabled": False
            }
        ],
        "notification": {
            "enabled": False,
            "webhook": None
        }
    }
    
    scheduler_file = Path("config/scheduler_config.json")
    if not scheduler_file.exists():
        with open(scheduler_file, 'w') as f:
            json.dump(scheduler_config, f, indent=2)
        print("  ✅ config/scheduler_config.json created")
    else:
        print("  ℹ️  config/scheduler_config.json already exists")
    
    # Create Google Drive config template
    gdrive_config = {
        "folder_id": None,
        "sync_interval": 3600,
        "sync_paths": ["data/raw", "data/processed", "data/exports"],
        "exclude_patterns": ["*.tmp", "*.log", ".DS_Store"]
    }
    
    gdrive_file = Path("config/gdrive_config.json")
    if not gdrive_file.exists():
        with open(gdrive_file, 'w') as f:
            json.dump(gdrive_config, f, indent=2)
        print("  ✅ config/gdrive_config.json created")
    else:
        print("  ℹ️  config/gdrive_config.json already exists")
    
    return True

def test_import():
    """Test importing key modules"""
    print("\n🧪 Testing module imports...")
    
    modules = [
        ("cloudscraper", "Cloudflare bypass"),
        ("bs4", "HTML parsing"),
        ("requests", "HTTP requests")
    ]
    
    # Activate venv for import test
    if platform.system() == "Windows":
        python_path = Path("venv/Scripts/python.exe")
    else:
        python_path = Path("venv/bin/python")
    
    all_ok = True
    for module, description in modules:
        try:
            result = subprocess.run(
                [str(python_path), "-c", f"import {module}"],
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                print(f"  ✅ {module} ({description})")
            else:
                print(f"  ❌ {module} ({description})")
                all_ok = False
        except:
            print(f"  ❌ {module} ({description})")
            all_ok = False
    
    return all_ok

def display_next_steps():
    """Display next steps for user"""
    print("\n" + "=" * 60)
    print(" SETUP COMPLETE! ".center(60))
    print("=" * 60)
    print()
    print("📋 Next Steps:")
    print()
    
    if platform.system() == "Windows":
        print("1. Run the crawler:")
        print("   scripts\\run_windows.bat")
        print()
        print("2. Or use Python directly:")
        print("   venv\\Scripts\\activate")
        print("   python src/run_pipeline.py --test")
    else:
        print("1. Run the crawler:")
        print("   ./scripts/run_mac.sh")
        print()
        print("2. Or use Python directly:")
        print("   source venv/bin/activate")
        print("   python src/run_pipeline.py --test")
    
    print()
    print("3. For Google Drive sync:")
    print("   - Add credentials.json to config/")
    print("   - Run: python scripts/sync_gdrive.py --setup")
    print()
    print("4. Monitor progress:")
    print("   python scripts/monitor.py --watch")
    print()
    print("5. View documentation:")
    print("   cat README.md")
    print()
    print("=" * 60)

def main():
    """Main setup process"""
    print_header()
    
    # Run setup steps
    steps = [
        ("Python Check", check_python),
        ("Directory Setup", create_directories),
        ("Virtual Environment", setup_virtual_env),
        ("Configuration Files", create_config_templates),
        ("Module Test", test_import)
    ]
    
    failed = False
    for step_name, step_func in steps:
        if not step_func():
            print(f"\n❌ Setup failed at: {step_name}")
            failed = True
            break
    
    if not failed:
        display_next_steps()
        print("\n✨ Happy crawling!\n")
        return 0
    else:
        print("\n⚠️  Please fix the issues above and run setup again.\n")
        return 1

if __name__ == "__main__":
    sys.exit(main())
