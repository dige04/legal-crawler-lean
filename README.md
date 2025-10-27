# Legal Document Crawler & RAG Pipeline

A production-ready legal document crawler and RAG (Retrieval-Augmented Generation) pipeline for Vietnamese legal documents from luatvietnam.vn. Supports cross-platform deployment (Windows/Mac/Linux) with Docker and Google Drive integration.

## 🚀 Features

- **Cloudflare Bypass**: Advanced scraping with cloudscraper to handle Cloudflare protection
- **Concurrent Processing**: Multi-threaded crawling and document fetching
- **RAG Pipeline**: Document chunking and processing for AI/ML applications
- **Cross-Platform**: Works on Windows, macOS, and Linux
- **Docker Support**: Containerized deployment for consistency
- **Google Drive Sync**: Automatic backup and sync to cloud storage
- **Robust Error Handling**: Retry logic, rate limiting, and graceful failure recovery

## 📋 Requirements

- Python 3.8+
- Docker (optional, for containerized deployment)
- Google Drive API credentials (for sync feature)

## 🛠️ Installation

### Method 1: Local Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/legal-crawler-lean.git
cd legal-crawler-lean

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Method 2: Docker Installation

```bash
# Build Docker image
docker build -t legal-crawler .

# Run container
docker run -it -v $(pwd)/data:/app/data legal-crawler
```

## 🎯 Quick Start

### Run Complete Pipeline

```bash
# Run full pipeline (crawl, fetch, process)
python src/run_pipeline.py

# Run in test mode (limited data)
python src/run_pipeline.py --test

# Custom configuration
python src/run_pipeline.py --start-page 1 --end-page 100 --workers 3
```

### Run Individual Components

```bash
# 1. Crawl URLs only
python src/crawler_ajax.py --start-page 1 --end-page 100

# 2. Fetch documents only
python src/detail_fetcher_ajax.py --input-file data/raw/urls.json

# 3. Process for RAG only
python src/rag_pipeline.py --input-file data/raw/documents.json
```

## 📁 Project Structure

```
legal-crawler-lean/
├── src/                    # Source code
│   ├── crawler_ajax.py     # URL crawler with Cloudflare bypass
│   ├── detail_fetcher_ajax.py  # Document content fetcher
│   ├── rag_pipeline.py     # RAG processing pipeline
│   └── run_pipeline.py     # Main orchestrator
├── data/                   # Data directory
│   ├── raw/               # Raw crawled data
│   ├── processed/         # Processed documents
│   └── exports/           # Export files
├── scripts/               # Utility scripts
│   ├── run_windows.bat    # Windows batch script
│   ├── run_mac.sh         # macOS/Linux script
│   └── sync_gdrive.py     # Google Drive sync
├── docker/                # Docker configuration
│   ├── Dockerfile
│   └── docker-compose.yml
├── config/                # Configuration files
│   └── config.json        # Pipeline configuration
├── docs/                  # Documentation
├── logs/                  # Log files
└── requirements.txt       # Python dependencies
```

## ⚙️ Configuration

Edit `config/config.json` to customize:

```json
{
  "crawler": {
    "start_page": 1,
    "end_page": 2745,
    "workers": 5,
    "batch_size": 50,
    "max_retries": 3
  },
  "fetcher": {
    "workers": 2,
    "batch_size": 100,
    "max_retries": 3,
    "delay": 2
  },
  "rag": {
    "chunk_size": 1000,
    "chunk_overlap": 200,
    "semantic": true
  },
  "gdrive": {
    "folder_id": "your-folder-id",
    "sync_interval": 3600
  }
}
```

## 🔄 Google Drive Sync

### Setup

1. Enable Google Drive API in Google Cloud Console
2. Create credentials and download `credentials.json`
3. Place credentials in `config/credentials.json`
4. Run setup script:

```bash
python scripts/setup_gdrive.py
```

### Auto-sync

```bash
# Start sync daemon
python scripts/sync_gdrive.py --daemon

# Manual sync
python scripts/sync_gdrive.py --sync-now
```

## 🐳 Docker Deployment

### Build and Run

```bash
# Build image
docker build -t legal-crawler .

# Run with volume mounting
docker run -it \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/config:/app/config \
  -v $(pwd)/logs:/app/logs \
  legal-crawler

# Run with docker-compose
docker-compose up
```

### Docker Compose Services

- **crawler**: Main crawler service
- **redis**: Cache and queue management
- **nginx**: Reverse proxy for API (optional)

## 📊 Performance Tips

1. **Rate Limiting**: The crawler automatically handles rate limiting with delays and retries
2. **Concurrent Workers**: Adjust workers based on your system and target site limits
3. **Batch Processing**: Process documents in batches to manage memory
4. **Caching**: Use Redis cache in production for deduplication

## 🔍 Monitoring

### Logs

All logs are saved in `logs/` directory:
- `crawler.log`: URL crawling logs
- `fetcher.log`: Document fetching logs
- `pipeline.log`: Pipeline execution logs
- `sync.log`: Google Drive sync logs

### Statistics

View real-time statistics:
```bash
python scripts/monitor.py
```

## 🚨 Troubleshooting

### Common Issues

1. **403 Forbidden Errors**
   - Solution: The crawler automatically removes URL fragments that cause issues
   - Increase delay between requests in config

2. **Rate Limiting**
   - Solution: Reduce workers count
   - Add longer delays in config

3. **Memory Issues**
   - Solution: Reduce batch_size
   - Process in smaller chunks

4. **SSL Errors**
   - Solution: Update certificates
   - Use Docker for consistent environment

## 🔐 Security

- Never commit credentials to git
- Use environment variables for sensitive data
- Rotate API keys regularly
- Use VPN for additional anonymity if needed

## 📝 License

MIT License - see LICENSE file for details

## 🤝 Contributing

Contributions are welcome! Please read CONTRIBUTING.md for guidelines.

## 📧 Support

For issues and questions:
- Create an issue on GitHub
- Email: support@example.com

## 🔄 Updates

Check for updates regularly:
```bash
git pull origin main
pip install -r requirements.txt --upgrade
```

## ⭐ Acknowledgments

- Built with Python, BeautifulSoup, and Cloudscraper
- Designed for Vietnamese legal document processing
- Optimized for production deployment

---

**Note**: This crawler is designed for legitimate research and educational purposes. Always respect website terms of service and robots.txt.
