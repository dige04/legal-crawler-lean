#!/bin/bash

echo "==============================================="
echo "Legal Document Crawler - macOS/Linux Runner"
echo "==============================================="
echo

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check Python installation
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}ERROR: Python 3 is not installed${NC}"
    echo "Please install Python 3.8+ first"
    exit 1
fi

# Create virtual environment if not exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install/upgrade dependencies
echo "Checking dependencies..."
pip install -q --upgrade pip
pip install -q -r requirements.txt

# Create necessary directories
mkdir -p data/{raw,processed,exports}
mkdir -p logs
mkdir -p config

# Function to display menu
show_menu() {
    echo
    echo "Select operation:"
    echo "1. Run full pipeline"
    echo "2. Run test mode (limited data)"
    echo "3. Crawl URLs only"
    echo "4. Fetch documents only"
    echo "5. Process for RAG only"
    echo "6. Start Google Drive sync"
    echo "7. View logs"
    echo "8. Monitor progress"
    echo "9. Clean data"
    echo "0. Exit"
    echo
    read -p "Enter your choice (0-9): " choice
}

# Main loop
while true; do
    show_menu
    
    case $choice in
        1)
            echo -e "\n${GREEN}Starting full pipeline...${NC}"
            python src/run_pipeline.py
            ;;
        2)
            echo -e "\n${GREEN}Starting test mode...${NC}"
            python src/run_pipeline.py --test
            ;;
        3)
            read -p "Enter start page (default 1): " start_page
            start_page=${start_page:-1}
            read -p "Enter end page (default 100): " end_page
            end_page=${end_page:-100}
            echo -e "\n${GREEN}Crawling pages $start_page to $end_page...${NC}"
            python src/crawler_ajax.py --start-page $start_page --end-page $end_page
            ;;
        4)
            echo -e "\n${GREEN}Fetching documents...${NC}"
            python src/detail_fetcher_ajax.py
            ;;
        5)
            echo -e "\n${GREEN}Processing for RAG...${NC}"
            python src/rag_pipeline.py
            ;;
        6)
            echo -e "\n${GREEN}Starting Google Drive sync...${NC}"
            python scripts/sync_gdrive.py --daemon &
            echo "Sync started in background (PID: $!)"
            ;;
        7)
            echo -e "\n${YELLOW}Recent log entries:${NC}"
            if [ -f logs/pipeline.log ]; then
                tail -n 50 logs/pipeline.log
            else
                echo "No logs found."
            fi
            read -p "Press Enter to continue..."
            ;;
        8)
            echo -e "\n${GREEN}Monitoring progress...${NC}"
            watch -n 2 'tail -n 20 logs/pipeline.log 2>/dev/null || echo "No logs yet..."'
            ;;
        9)
            read -p "Are you sure you want to clean all data? (y/n): " confirm
            if [[ $confirm == "y" || $confirm == "Y" ]]; then
                echo -e "\n${YELLOW}Cleaning data...${NC}"
                rm -f data/raw/*.json
                rm -f data/processed/*.json
                rm -f data/exports/*
                rm -f logs/*.log
                echo -e "${GREEN}Data cleaned.${NC}"
            else
                echo "Cancelled."
            fi
            ;;
        0)
            echo -e "\n${GREEN}Goodbye!${NC}"
            exit 0
            ;;
        *)
            echo -e "${RED}Invalid choice. Please try again.${NC}"
            ;;
    esac
done
