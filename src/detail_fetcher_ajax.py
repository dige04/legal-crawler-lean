"""
Enhanced detail fetcher for extracting content from legal documents
Supports concurrent fetching with retry logic and proper content extraction
"""

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import hashlib

import cloudscraper
from bs4 import BeautifulSoup
import requests


class DetailFetcher:
    """Fetches and extracts content from individual legal document pages"""
    
    def __init__(self, method="cloudscraper", max_retries=3):
        self.method = method
        self.max_retries = max_retries
        self.session = None
        
        # User agents for rotation
        self.user_agents = [
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15"
        ]
        
        # Setup session
        self._setup_session()
        
        # Setup logging
        self._setup_logging()
        
        # Statistics
        self.stats = {
            "total_urls": 0,
            "successful": 0,
            "failed": 0,
            "skipped": 0,
            "retry_attempts": 0
        }
    
    def _setup_session(self):
        """Setup session with appropriate method"""
        if self.method == "cloudscraper":
            self.session = cloudscraper.create_scraper(
                browser={
                    'browser': 'chrome',
                    'platform': 'darwin',
                    'mobile': False,
                    'desktop': True
                },
                delay=10,  # Delay before solving challenge
                interpreter='nodejs'  # Use nodejs interpreter if available
            )
        else:
            self.session = requests.Session()
        
        # More realistic headers to avoid detection
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"macOS"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
            "Connection": "keep-alive",
            "Referer": "https://luatvietnam.vn/thue-phi-le-phi-4-f1.html"
        }
        self.session.headers.update(headers)
    
    def _setup_logging(self):
        """Setup logging configuration"""
        os.makedirs("log", exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler("log/detail_fetcher_ajax.log"),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def fetch_document(self, url: str, delay: float = 1.0) -> Optional[Dict]:
        """Fetch a single document with retry logic"""
        # Skip draft documents
        if "du-thao" in url:
            self.logger.debug(f"Skipping draft: {url}")
            self.stats["skipped"] += 1
            return None
        
        # Store original URL with fragment for metadata
        original_url = url
        
        # Remove hash fragment from URL for fetching (fixes 403 errors)
        # Hash fragments like #hieuluc, #taive, #luocdo cause Cloudflare issues
        if '#' in url:
            url_without_fragment = url.split('#')[0]
            self.logger.info(f"Removed fragment from URL: {url} -> {url_without_fragment}")
            fetch_url = url_without_fragment
        else:
            fetch_url = url
        
        for attempt in range(self.max_retries):
            try:
                # Increase delay with random jitter to avoid rate limiting
                import random
                actual_delay = delay + random.uniform(1, 3) + (attempt * 2)
                time.sleep(actual_delay)
                
                # Rotate user agent on retries
                if attempt > 0:
                    new_ua = random.choice(self.user_agents)
                    self.session.headers.update({"User-Agent": new_ua})
                
                response = self.session.get(fetch_url, timeout=45)
                
                if response.status_code == 200:
                    document_data = self.extract_document_content(response.text, original_url)
                    if document_data:
                        self.stats["successful"] += 1
                        self.logger.info(f"Successfully fetched: {document_data.get('law_id', 'unknown')}")
                        return document_data
                    else:
                        self.logger.warning(f"No content extracted from: {original_url}")
                        
                else:
                    self.logger.error(f"HTTP {response.status_code} for: {original_url}")
                    
            except Exception as e:
                self.logger.error(f"Error fetching {original_url}: {e}")
            
            if attempt < self.max_retries - 1:
                self.stats["retry_attempts"] += 1
                wait_time = 2 ** attempt
                self.logger.info(f"Retrying {original_url} after {wait_time} seconds...")
                time.sleep(wait_time)
        
        self.stats["failed"] += 1
        self.logger.error(f"Failed to fetch after {self.max_retries} attempts: {original_url}")
        return None
    
    def extract_document_content(self, html: str, url: str) -> Optional[Dict]:
        """Extract structured content from document HTML"""
        soup = BeautifulSoup(html, "html.parser")
        
        # Extract document ID from URL
        law_id = self._extract_law_id(url, soup)
        if not law_id:
            return None
        
        # Extract metadata
        metadata = self._extract_metadata(soup, url)
        
        # Extract main content
        content = self._extract_main_content(soup)
        
        # Extract structured sections
        sections = self._extract_sections(soup)
        
        # Compile document data
        document_data = {
            "law_id": law_id,
            "url": url,
            "title": metadata.get("title", ""),
            "date": metadata.get("date", ""),
            "issuing_agency": metadata.get("issuing_agency", ""),
            "document_type": metadata.get("document_type", ""),
            "status": metadata.get("status", "active"),
            "content": content,
            "sections": sections,
            "metadata": metadata,
            "scraped_at": datetime.now().isoformat(),
            "content_hash": hashlib.md5(content.encode()).hexdigest() if content else ""
        }
        
        return document_data
    
    def _extract_law_id(self, url: str, soup: BeautifulSoup) -> Optional[str]:
        """Extract law ID from URL or page content"""
        # Try from URL
        url_match = re.search(r'/van-ban/([^/]+)', url)
        if url_match:
            law_id = url_match.group(1).replace(".html", "")
            return law_id.replace("/", "-")
        
        # Try from page metadata
        meta_tag = soup.find("meta", {"property": "article:id"})
        if meta_tag:
            return meta_tag.get("content", "")
        
        # Generate from URL
        return hashlib.md5(url.encode()).hexdigest()[:12]
    
    def _extract_metadata(self, soup: BeautifulSoup, url: str) -> Dict:
        """Extract document metadata"""
        metadata = {}
        
        # Try JSON-LD structured data
        json_ld = soup.find("script", type="application/ld+json")
        if json_ld:
            try:
                data = json.loads(json_ld.string)
                metadata["title"] = data.get("name", "")
                metadata["date"] = data.get("legislationDate", "")
                metadata["document_type"] = data.get("@type", "")
            except:
                pass
        
        # Try meta tags
        if not metadata.get("title"):
            title_tag = soup.find("meta", property="og:title") or soup.find("title")
            if title_tag:
                metadata["title"] = title_tag.get("content", "") if hasattr(title_tag, 'get') else str(title_tag.string)
        
        # Extract issuing agency
        agency_patterns = [
            r"(Quốc hội|Chính phủ|Thủ tướng|Bộ [^,\.]+|UBND [^,\.]+|Cục [^,\.]+)",
            r"(National Assembly|Government|Prime Minister|Ministry of [^,\.]+)"
        ]
        
        for pattern in agency_patterns:
            match = re.search(pattern, metadata.get("title", ""), re.IGNORECASE)
            if match:
                metadata["issuing_agency"] = match.group(1)
                break
        
        # Extract document type
        doc_types = {
            "Luật": "law",
            "Nghị định": "decree", 
            "Thông tư": "circular",
            "Quyết định": "decision",
            "Công văn": "official_letter",
            "Nghị quyết": "resolution",
            "Chỉ thị": "directive"
        }
        
        for vn_type, en_type in doc_types.items():
            if vn_type.lower() in metadata.get("title", "").lower():
                metadata["document_type"] = en_type
                break
        
        # Extract date
        if not metadata.get("date"):
            date_patterns = [
                r"(\d{2}[/-]\d{2}[/-]\d{4})",
                r"(\d{4}[/-]\d{2}[/-]\d{2})",
                r"ngày (\d{1,2}) tháng (\d{1,2}) năm (\d{4})"
            ]
            
            content = str(soup)[:5000]  # Check first part of HTML
            for pattern in date_patterns:
                match = re.search(pattern, content)
                if match:
                    if len(match.groups()) == 3:
                        metadata["date"] = f"{match.group(3)}-{match.group(2)}-{match.group(1)}"
                    else:
                        metadata["date"] = match.group(1)
                    break
        
        return metadata
    
    def _extract_main_content(self, soup: BeautifulSoup) -> str:
        """Extract main text content from document"""
        content_parts = []
        
        # Try common content containers
        content_selectors = [
            ("div", {"class": ["content", "article-content", "law-content", "document-content"]}),
            ("article", {}),
            ("div", {"id": ["content", "main-content", "document"]}),
            ("div", {"class": ["entry-content", "post-content"]})
        ]
        
        for tag, attrs in content_selectors:
            containers = soup.find_all(tag, attrs)
            if containers:
                for container in containers:
                    # Remove script and style elements
                    for script in container(["script", "style"]):
                        script.decompose()
                    
                    # Get text
                    text = container.get_text(separator="\n", strip=True)
                    if text and len(text) > 100:  # Minimum content length
                        content_parts.append(text)
        
        # Fallback: get all paragraphs
        if not content_parts:
            paragraphs = soup.find_all("p")
            for p in paragraphs:
                text = p.get_text(strip=True)
                if text and len(text) > 50:
                    content_parts.append(text)
        
        return "\n\n".join(content_parts)
    
    def _extract_sections(self, soup: BeautifulSoup) -> List[Dict]:
        """Extract structured sections (chapters, articles, etc.)"""
        sections = []
        
        # Pattern for Vietnamese legal document sections
        section_patterns = [
            (r"Chương\s+([IVX\d]+)[:\.]?\s*(.*)", "chapter"),
            (r"Điều\s+(\d+)[:\.]?\s*(.*)", "article"),
            (r"Khoản\s+(\d+)[:\.]?\s*(.*)", "clause"),
            (r"Mục\s+(\d+)[:\.]?\s*(.*)", "section")
        ]
        
        # Find all text nodes
        text_elements = soup.find_all(text=True)
        
        current_chapter = None
        current_article = None
        
        for element in text_elements:
            text = element.strip()
            if not text:
                continue
            
            for pattern, section_type in section_patterns:
                match = re.match(pattern, text, re.IGNORECASE)
                if match:
                    section_data = {
                        "type": section_type,
                        "number": match.group(1),
                        "title": match.group(2).strip() if match.group(2) else "",
                        "content": ""
                    }
                    
                    # Get following content
                    parent = element.parent
                    if parent:
                        siblings = parent.find_next_siblings()
                        content_parts = []
                        for sibling in siblings[:3]:  # Limit to next 3 elements
                            content_parts.append(sibling.get_text(strip=True))
                        section_data["content"] = " ".join(content_parts)[:500]
                    
                    sections.append(section_data)
                    
                    # Track hierarchy
                    if section_type == "chapter":
                        current_chapter = section_data["number"]
                    elif section_type == "article":
                        current_article = section_data["number"]
                        if current_chapter:
                            section_data["chapter"] = current_chapter
                    
                    break
        
        return sections
    
    def process_urls_batch(self, urls: List[str], max_workers: int = 5, 
                          batch_size: int = 100) -> List[Dict]:
        """Process URLs in batches with concurrent fetching"""
        all_documents = []
        self.stats["total_urls"] = len(urls)
        
        self.logger.info(f"Starting to fetch {len(urls)} documents")
        self.logger.info(f"Workers: {max_workers}, Batch size: {batch_size}")
        
        # Process in batches
        for i in range(0, len(urls), batch_size):
            batch = urls[i:i+batch_size]
            batch_num = (i // batch_size) + 1
            total_batches = (len(urls) + batch_size - 1) // batch_size
            
            self.logger.info(f"\nProcessing batch {batch_num}/{total_batches}")
            
            # Concurrent fetch within batch
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(self.fetch_document, url): url 
                    for url in batch
                }
                
                for future in as_completed(futures):
                    url = futures[future]
                    try:
                        document = future.result()
                        if document:
                            all_documents.append(document)
                    except Exception as e:
                        self.logger.error(f"Unhandled error for {url}: {e}")
                        self.stats["failed"] += 1
            
            # Save intermediate results
            if (i + batch_size) % 500 == 0 or (i + batch_size) >= len(urls):
                self._save_intermediate_documents(all_documents, i + batch_size)
            
            # Progress report
            self._print_progress()
        
        return all_documents
    
    def _save_intermediate_documents(self, documents: List[Dict], checkpoint: int):
        """Save intermediate document data"""
        os.makedirs("data/raw/documents", exist_ok=True)
        
        filename = f"data/raw/documents/documents_checkpoint_{checkpoint}.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(documents, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved {len(documents)} documents to {filename}")
    
    def _print_progress(self):
        """Print fetching progress"""
        if self.stats["total_urls"] > 0:
            processed = self.stats["successful"] + self.stats["failed"] + self.stats["skipped"]
            progress = (processed / self.stats["total_urls"]) * 100
            success_rate = (self.stats["successful"] / max(processed, 1)) * 100
            
            self.logger.info(
                f"Progress: {processed}/{self.stats['total_urls']} ({progress:.1f}%), "
                f"Success rate: {success_rate:.1f}%, "
                f"Failed: {self.stats['failed']}, "
                f"Skipped: {self.stats['skipped']}"
            )
    
    def save_documents(self, documents: List[Dict], output_dir: str = "data/raw/documents"):
        """Save fetched documents to files"""
        os.makedirs(output_dir, exist_ok=True)
        
        # Save individual HTML and metadata files
        html_dir = os.path.join(output_dir, "html")
        meta_dir = os.path.join(output_dir, "metadata")
        os.makedirs(html_dir, exist_ok=True)
        os.makedirs(meta_dir, exist_ok=True)
        
        for doc in documents:
            law_id = doc.get("law_id", "unknown")
            
            # Save metadata
            meta_file = os.path.join(meta_dir, f"{law_id}_meta.json")
            with open(meta_file, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=2)
            
            # Save content
            if doc.get("content"):
                content_file = os.path.join(html_dir, f"{law_id}.txt")
                with open(content_file, "w", encoding="utf-8") as f:
                    f.write(doc["content"])
        
        # Save complete dataset
        all_docs_file = os.path.join(output_dir, "all_documents.json")
        with open(all_docs_file, "w", encoding="utf-8") as f:
            json.dump(documents, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved {len(documents)} documents to {output_dir}")
        
        # Save statistics
        stats_file = os.path.join(output_dir, "fetch_stats.json")
        with open(stats_file, "w", encoding="utf-8") as f:
            json.dump(self.stats, f, indent=2)


def main():
    """Main function to fetch document details"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Fetch details from legal document URLs")
    parser.add_argument("--input-file", type=str, 
                       default="data/raw/ajax_law_links.json",
                       help="Input JSON file with URLs")
    parser.add_argument("--output-dir", type=str,
                       default="data/raw/documents",
                       help="Output directory for documents")
    parser.add_argument("--method", choices=["cloudscraper", "requests"],
                       default="cloudscraper", help="Fetching method")
    parser.add_argument("--workers", type=int, default=5,
                       help="Number of concurrent workers")
    parser.add_argument("--batch-size", type=int, default=100,
                       help="Batch size for processing")
    parser.add_argument("--limit", type=int, default=0,
                       help="Limit number of URLs to process (0 for all)")
    
    args = parser.parse_args()
    
    # Load URLs
    if not os.path.exists(args.input_file):
        print(f"Input file not found: {args.input_file}")
        print("Please run the crawler first to generate URLs")
        return
    
    with open(args.input_file, "r", encoding="utf-8") as f:
        urls = json.load(f)
    
    print(f"Loaded {len(urls)} URLs from {args.input_file}")
    
    # Apply limit if specified
    if args.limit > 0:
        urls = urls[:args.limit]
        print(f"Limited to first {args.limit} URLs")
    
    # Initialize fetcher
    fetcher = DetailFetcher(method=args.method)
    
    try:
        # Fetch documents
        documents = fetcher.process_urls_batch(
            urls,
            max_workers=args.workers,
            batch_size=args.batch_size
        )
        
        # Save results
        fetcher.save_documents(documents, args.output_dir)
        
        # Print summary
        print("\n" + "=" * 60)
        print("DETAIL FETCHING COMPLETED")
        print("=" * 60)
        print(f"Total documents fetched: {len(documents)}")
        print(f"Successful: {fetcher.stats['successful']}")
        print(f"Failed: {fetcher.stats['failed']}")
        print(f"Skipped: {fetcher.stats['skipped']}")
        print(f"Output directory: {args.output_dir}")
        print("=" * 60)
        
    except KeyboardInterrupt:
        print("\nFetching interrupted by user")
    except Exception as e:
        logging.error(f"Fatal error: {e}")
        raise


if __name__ == "__main__":
    main()
