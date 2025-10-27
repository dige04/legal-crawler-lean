"""
Enhanced AJAX-compatible crawler for luatvietnam.vn with Cloudflare bypass
Implements retry logic, concurrent processing, and proper error handling
"""

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Set, Dict, Optional
import random

import cloudscraper
from bs4 import BeautifulSoup
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class AjaxLuatVietnamCrawler:
    """Enhanced crawler with AJAX support and robust error handling"""
    
    def __init__(self, method="cloudscraper", max_retries=3):
        self.method = method
        self.base_url = "https://luatvietnam.vn"
        self.max_retries = max_retries
        self.session = None
        
        # Setup session with retry strategy
        self._setup_session()
        
        # Setup logging
        self._setup_logging()
        
        # Statistics tracking
        self.stats = {
            "total_pages": 0,
            "successful_pages": 0,
            "failed_pages": 0,
            "total_urls": 0,
            "retry_attempts": 0
        }
    
    def _setup_session(self):
        """Setup session with appropriate method and retry strategy"""
        if self.method == "cloudscraper":
            # Use cloudscraper for Cloudflare bypass
            self.session = cloudscraper.create_scraper(
                browser={
                    'browser': 'chrome',
                    'platform': 'darwin',
                    'mobile': False
                }
            )
        else:
            # Standard requests session with retry
            self.session = requests.Session()
            retry_strategy = Retry(
                total=self.max_retries,
                status_forcelist=[429, 500, 502, 503, 504],
                backoff_factor=1,
                allowed_methods=["GET", "POST"]
            )
            adapter = HTTPAdapter(max_retries=retry_strategy)
            self.session.mount("http://", adapter)
            self.session.mount("https://", adapter)
        
        # Common headers for both methods
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Referer": "https://luatvietnam.vn/",
            "Cache-Control": "max-age=0"
        }
        self.session.headers.update(headers)
    
    def _setup_logging(self):
        """Setup comprehensive logging"""
        os.makedirs("log", exist_ok=True)
        
        # Configure main logger
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler("log/ajax_crawler.log"),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def fetch_page_with_retry(self, page_num: int, delay: float = 1.0) -> List[str]:
        """Fetch a single page with retry logic and exponential backoff"""
        url = f"{self.base_url}/thue-phi-le-phi-4-f1.html?page={page_num}"
        urls = []
        
        for attempt in range(self.max_retries):
            try:
                # Random delay to avoid rate limiting
                time.sleep(delay + random.uniform(0, 0.5))
                
                # Make request
                response = self.session.get(url, timeout=30)
                
                if response.status_code == 200:
                    urls = self.extract_urls_from_html(response.text, page_num)
                    self.stats["successful_pages"] += 1
                    self.logger.info(f"Page {page_num}: Successfully extracted {len(urls)} URLs")
                    
                    # Save HTML for debugging (first few pages)
                    if page_num <= 3:
                        self._save_debug_html(page_num, response.text)
                    
                    return urls
                    
                elif response.status_code == 403:
                    self.logger.warning(f"Page {page_num}: Cloudflare challenge detected (403)")
                    if attempt < self.max_retries - 1:
                        self.stats["retry_attempts"] += 1
                        time.sleep(2 ** attempt)  # Exponential backoff
                        continue
                        
                else:
                    self.logger.error(f"Page {page_num}: HTTP {response.status_code}")
                    
            except requests.exceptions.Timeout:
                self.logger.error(f"Page {page_num}: Timeout on attempt {attempt + 1}")
                
            except Exception as e:
                self.logger.error(f"Page {page_num}: Error on attempt {attempt + 1}: {e}")
            
            # Exponential backoff for retries
            if attempt < self.max_retries - 1:
                self.stats["retry_attempts"] += 1
                wait_time = 2 ** attempt
                self.logger.info(f"Retrying page {page_num} after {wait_time} seconds...")
                time.sleep(wait_time)
        
        self.stats["failed_pages"] += 1
        self.logger.error(f"Page {page_num}: Failed after {self.max_retries} attempts")
        return urls
    
    def extract_urls_from_html(self, html: str, page_num: int) -> List[str]:
        """Extract document URLs from HTML with improved parsing"""
        soup = BeautifulSoup(html, "html.parser")
        urls = set()
        
        # Method 1: Direct links to documents (/van-ban/)
        doc_links = soup.find_all("a", href=lambda x: x and "/van-ban/" in x)
        for link in doc_links:
            href = link.get("href")
            if href:
                full_url = self._normalize_url(href)
                if full_url:
                    urls.add(full_url)
        
        # Method 2: Find article containers
        article_selectors = [
            ("div", {"class": ["article", "post", "item", "entry"]}),
            ("article", {}),
            ("li", {"class": ["law-item", "document-item"]}),
            ("tr", {"class": ["data-row"]}),
        ]
        
        for tag, attrs in article_selectors:
            containers = soup.find_all(tag, attrs)
            for container in containers:
                links = container.find_all("a", href=True)
                for link in links:
                    href = link.get("href")
                    if href and ("/van-ban/" in href or "/thue/" in href):
                        full_url = self._normalize_url(href)
                        if full_url:
                            urls.add(full_url)
        
        # Method 3: Check for AJAX-loaded content markers
        scripts = soup.find_all("script")
        for script in scripts:
            if script.string and "ajax" in script.string.lower():
                self.logger.info(f"Page {page_num}: AJAX content detected")
        
        return list(urls)
    
    def _normalize_url(self, href: str) -> Optional[str]:
        """Normalize relative URLs to absolute URLs"""
        if not href:
            return None
            
        if href.startswith("http://") or href.startswith("https://"):
            return href
        elif href.startswith("/"):
            return self.base_url + href
        elif href.startswith("./"):
            return self.base_url + href[1:]
        else:
            return self.base_url + "/" + href
    
    def _save_debug_html(self, page_num: int, html: str):
        """Save HTML for debugging purposes"""
        debug_dir = "data/raw/ajax_debug"
        os.makedirs(debug_dir, exist_ok=True)
        
        filepath = os.path.join(debug_dir, f"page_{page_num}.html")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(html)
        self.logger.debug(f"Saved debug HTML to {filepath}")
    
    def crawl_concurrent(self, start_page: int = 1, end_page: int = 2745, 
                        max_workers: int = 5, batch_size: int = 50) -> List[str]:
        """Crawl pages concurrently with batch processing"""
        all_urls = set()
        self.stats["total_pages"] = end_page - start_page + 1
        
        self.logger.info(f"Starting concurrent crawl: pages {start_page}-{end_page}")
        self.logger.info(f"Workers: {max_workers}, Batch size: {batch_size}")
        
        # Process in batches
        for batch_start in range(start_page, end_page + 1, batch_size):
            batch_end = min(batch_start + batch_size - 1, end_page)
            batch_pages = list(range(batch_start, batch_end + 1))
            
            self.logger.info(f"\nProcessing batch: pages {batch_start}-{batch_end}")
            
            # Concurrent fetch within batch
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(self.fetch_page_with_retry, page): page 
                    for page in batch_pages
                }
                
                for future in as_completed(futures):
                    page = futures[future]
                    try:
                        urls = future.result()
                        all_urls.update(urls)
                        self.stats["total_urls"] = len(all_urls)
                    except Exception as e:
                        self.logger.error(f"Page {page}: Unhandled error: {e}")
            
            # Save intermediate results
            if batch_end % 100 == 0 or batch_end == end_page:
                self._save_intermediate_results(list(all_urls), batch_end)
            
            # Progress report
            self._print_progress()
        
        return list(all_urls)
    
    def _save_intermediate_results(self, urls: List[str], checkpoint: int):
        """Save intermediate crawling results"""
        os.makedirs("data/raw", exist_ok=True)
        
        filename = f"data/raw/ajax_intermediate_{checkpoint}.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(urls, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved {len(urls)} URLs to {filename}")
    
    def _print_progress(self):
        """Print crawling progress statistics"""
        if self.stats["total_pages"] > 0:
            success_rate = (self.stats["successful_pages"] / self.stats["total_pages"]) * 100
            self.logger.info(
                f"Progress: {self.stats['successful_pages']}/{self.stats['total_pages']} pages "
                f"({success_rate:.1f}% success), "
                f"URLs: {self.stats['total_urls']}, "
                f"Retries: {self.stats['retry_attempts']}"
            )
    
    def save_final_results(self, urls: List[str], filename: str = "data/raw/ajax_law_links.json"):
        """Save final crawling results"""
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(urls, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved {len(urls)} total URLs to {filename}")
        
        # Save statistics
        stats_file = filename.replace(".json", "_stats.json")
        with open(stats_file, "w", encoding="utf-8") as f:
            json.dump(self.stats, f, indent=2)
        
        self.logger.info(f"Saved statistics to {stats_file}")


def main():
    """Main function to run the enhanced crawler"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Enhanced AJAX crawler for luatvietnam.vn")
    parser.add_argument("--start-page", type=int, default=1, help="Starting page number")
    parser.add_argument("--end-page", type=int, default=2745, help="Ending page number")
    parser.add_argument("--method", choices=["cloudscraper", "requests"], 
                       default="cloudscraper", help="Crawling method")
    parser.add_argument("--workers", type=int, default=5, help="Number of concurrent workers")
    parser.add_argument("--batch-size", type=int, default=50, help="Batch size for processing")
    parser.add_argument("--test", action="store_true", help="Test mode (crawl only first 5 pages)")
    
    args = parser.parse_args()
    
    # Test mode configuration
    if args.test:
        print("\n=== TEST MODE: Crawling first 5 pages ===\n")
        start_page = 1
        end_page = 5
        output_file = "data/raw/ajax_test_links.json"
    else:
        start_page = args.start_page
        end_page = args.end_page
        output_file = "data/raw/ajax_law_links.json"
    
    # Initialize and run crawler
    crawler = AjaxLuatVietnamCrawler(method=args.method)
    
    try:
        # Crawl pages
        all_urls = crawler.crawl_concurrent(
            start_page=start_page,
            end_page=end_page,
            max_workers=args.workers,
            batch_size=args.batch_size
        )
        
        # Save results
        crawler.save_final_results(all_urls, output_file)
        
        # Print final summary
        print("\n" + "=" * 60)
        print("CRAWLING COMPLETED")
        print("=" * 60)
        print(f"Total unique URLs collected: {len(all_urls)}")
        print(f"Success rate: {(crawler.stats['successful_pages'] / crawler.stats['total_pages']) * 100:.1f}%")
        print(f"Failed pages: {crawler.stats['failed_pages']}")
        print(f"Total retries: {crawler.stats['retry_attempts']}")
        print(f"Results saved to: {output_file}")
        print("=" * 60)
        
    except KeyboardInterrupt:
        print("\nCrawling interrupted by user")
        # Save partial results
        if 'all_urls' in locals():
            crawler.save_final_results(all_urls, output_file.replace(".json", "_partial.json"))
    except Exception as e:
        logging.error(f"Fatal error: {e}")
        raise


if __name__ == "__main__":
    main()
