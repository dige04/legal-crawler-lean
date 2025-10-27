#!/usr/bin/env python3
"""
Main orchestrator script for the complete legal document crawling and RAG pipeline
Coordinates all stages: crawling, fetching, processing, and RAG preparation
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from typing import Dict, List, Optional

# Import our modules
import crawler_ajax
import detail_fetcher_ajax
import rag_pipeline


class PipelineOrchestrator:
    """Orchestrates the complete document processing pipeline"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.results = {}
        self.start_time = None
        
        # Setup logging
        self._setup_logging()
    
    def _setup_logging(self):
        """Setup centralized logging"""
        os.makedirs("log", exist_ok=True)
        
        log_file = f"log/pipeline_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        self.logger.info(f"Pipeline started with config: {self.config}")
    
    def run(self):
        """Run the complete pipeline"""
        self.start_time = time.time()
        
        try:
            print("\n" + "=" * 70)
            print("LEGAL DOCUMENT CRAWLING AND RAG PIPELINE")
            print("=" * 70)
            
            # Stage 1: Crawl URLs
            if self.config.get("skip_crawl"):
                self.logger.info("Skipping crawl stage (using existing URLs)")
                urls_file = self.config.get("urls_file", "data/raw/ajax_law_links.json")
                if not os.path.exists(urls_file):
                    raise FileNotFoundError(f"URLs file not found: {urls_file}")
                with open(urls_file, "r", encoding="utf-8") as f:
                    urls = json.load(f)
                self.results["urls"] = urls
            else:
                print("\n[Stage 1/3] Crawling document URLs...")
                urls = self.crawl_urls()
                self.results["urls"] = urls
            
            # Stage 2: Fetch document details
            if self.config.get("skip_fetch"):
                self.logger.info("Skipping fetch stage (using existing documents)")
                docs_file = self.config.get("documents_file", "data/raw/documents/all_documents.json")
                if not os.path.exists(docs_file):
                    raise FileNotFoundError(f"Documents file not found: {docs_file}")
                with open(docs_file, "r", encoding="utf-8") as f:
                    documents = json.load(f)
                self.results["documents"] = documents
            else:
                print("\n[Stage 2/3] Fetching document content...")
                documents = self.fetch_documents(self.results["urls"])
                self.results["documents"] = documents
            
            # Stage 3: Process for RAG
            if self.config.get("skip_rag"):
                self.logger.info("Skipping RAG processing stage")
                self.results["chunks"] = []
            else:
                print("\n[Stage 3/3] Processing documents for RAG...")
                chunks = self.process_for_rag(self.results["documents"])
                self.results["chunks"] = chunks
            
            # Save final results
            self.save_results()
            
            # Print summary
            self.print_summary()
            
        except KeyboardInterrupt:
            print("\n\nPipeline interrupted by user")
            self.logger.info("Pipeline interrupted by user")
            self.save_partial_results()
            
        except Exception as e:
            self.logger.error(f"Pipeline failed: {e}", exc_info=True)
            print(f"\n\nPipeline failed: {e}")
            self.save_partial_results()
            raise
    
    def crawl_urls(self) -> List[str]:
        """Stage 1: Crawl document URLs"""
        crawler_config = self.config.get("crawler", {})
        
        # Initialize crawler
        crawler = crawler_ajax.AjaxLuatVietnamCrawler(
            method=crawler_config.get("method", "cloudscraper"),
            max_retries=crawler_config.get("max_retries", 3)
        )
        
        # Determine page range
        if self.config.get("test_mode"):
            start_page = 1
            end_page = 5
            output_file = "data/raw/ajax_test_links.json"
        else:
            start_page = crawler_config.get("start_page", 1)
            end_page = crawler_config.get("end_page", 2745)
            output_file = "data/raw/ajax_law_links.json"
        
        self.logger.info(f"Crawling pages {start_page}-{end_page}")
        
        # Crawl pages
        urls = crawler.crawl_concurrent(
            start_page=start_page,
            end_page=end_page,
            max_workers=crawler_config.get("workers", 5),
            batch_size=crawler_config.get("batch_size", 50)
        )
        
        # Save URLs
        crawler.save_final_results(urls, output_file)
        
        self.logger.info(f"Crawled {len(urls)} URLs")
        print(f"✓ Crawled {len(urls)} document URLs")
        
        return urls
    
    def fetch_documents(self, urls: List[str]) -> List[Dict]:
        """Stage 2: Fetch document details"""
        fetcher_config = self.config.get("fetcher", {})
        
        # Limit URLs if in test mode
        if self.config.get("test_mode"):
            urls = urls[:10]
            self.logger.info(f"Test mode: limiting to {len(urls)} documents")
        elif fetcher_config.get("limit", 0) > 0:
            urls = urls[:fetcher_config["limit"]]
            self.logger.info(f"Limiting to {len(urls)} documents")
        
        # Initialize fetcher
        fetcher = detail_fetcher_ajax.DetailFetcher(
            method=fetcher_config.get("method", "cloudscraper"),
            max_retries=fetcher_config.get("max_retries", 3)
        )
        
        self.logger.info(f"Fetching {len(urls)} documents")
        
        # Reduce workers to avoid rate limiting
        max_workers = min(2, fetcher_config.get("workers", 5)) if self.config.get("test_mode") else fetcher_config.get("workers", 5)
        
        # Fetch documents
        documents = fetcher.process_urls_batch(
            urls,
            max_workers=max_workers,
            batch_size=fetcher_config.get("batch_size", 100)
        )
        
        # Save documents
        output_dir = "data/raw/documents"
        fetcher.save_documents(documents, output_dir)
        
        self.logger.info(f"Fetched {len(documents)} documents")
        print(f"✓ Fetched content from {len(documents)} documents")
        
        return documents
    
    def process_for_rag(self, documents: List[Dict]) -> List[Dict]:
        """Stage 3: Process documents for RAG"""
        rag_config = self.config.get("rag", {})
        
        # Configure chunking
        chunk_config = rag_pipeline.ChunkConfig(
            chunk_size=rag_config.get("chunk_size", 1000),
            chunk_overlap=rag_config.get("chunk_overlap", 200),
            use_semantic_chunking=rag_config.get("semantic", True),
            preserve_sections=rag_config.get("preserve_sections", True)
        )
        
        # Initialize pipeline
        pipeline = rag_pipeline.RAGPipeline(config=chunk_config)
        
        self.logger.info(f"Processing {len(documents)} documents for RAG")
        
        # Process documents
        chunks = pipeline.process_documents(documents)
        
        # Save chunks
        output_file = "data/processed/rag_chunks.json"
        pipeline.save_chunks(chunks, output_file)
        
        # Export for vector DB if requested
        if rag_config.get("export_vector_db", True):
            vector_db_file = "data/processed/vector_db_export.jsonl"
            pipeline.export_for_vector_db(chunks, vector_db_file)
            self.logger.info(f"Exported chunks for vector database")
        
        self.logger.info(f"Created {len(chunks)} chunks")
        print(f"✓ Created {len(chunks)} chunks for RAG")
        
        return chunks
    
    def save_results(self):
        """Save complete pipeline results"""
        results_dir = "data/pipeline_results"
        os.makedirs(results_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Save summary
        summary = {
            "timestamp": timestamp,
            "config": self.config,
            "results": {
                "urls_count": len(self.results.get("urls", [])),
                "documents_count": len(self.results.get("documents", [])),
                "chunks_count": len(self.results.get("chunks", [])),
                "execution_time": time.time() - self.start_time if self.start_time else 0
            }
        }
        
        summary_file = os.path.join(results_dir, f"pipeline_summary_{timestamp}.json")
        with open(summary_file, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved pipeline summary to {summary_file}")
    
    def save_partial_results(self):
        """Save partial results in case of failure"""
        partial_dir = "data/partial_results"
        os.makedirs(partial_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        for key, value in self.results.items():
            if value:
                filename = os.path.join(partial_dir, f"{key}_{timestamp}.json")
                with open(filename, "w", encoding="utf-8") as f:
                    json.dump(value, f, ensure_ascii=False, indent=2)
                self.logger.info(f"Saved partial {key} to {filename}")
    
    def print_summary(self):
        """Print execution summary"""
        execution_time = time.time() - self.start_time if self.start_time else 0
        
        print("\n" + "=" * 70)
        print("PIPELINE EXECUTION SUMMARY")
        print("=" * 70)
        print(f"Total URLs crawled:        {len(self.results.get('urls', [])):,}")
        print(f"Documents fetched:         {len(self.results.get('documents', [])):,}")
        print(f"RAG chunks created:        {len(self.results.get('chunks', [])):,}")
        print(f"Execution time:            {execution_time:.2f} seconds")
        print("=" * 70)
        
        print("\nOutput files:")
        print("  - URLs:        data/raw/ajax_law_links.json")
        print("  - Documents:   data/raw/documents/all_documents.json")
        print("  - RAG chunks:  data/processed/rag_chunks.json")
        print("  - Vector DB:   data/processed/vector_db_export.jsonl")
        print("=" * 70)


def load_config(config_file: Optional[str]) -> Dict:
    """Load configuration from file or use defaults"""
    default_config = {
        "test_mode": False,
        "crawler": {
            "method": "cloudscraper",
            "start_page": 1,
            "end_page": 2745,
            "workers": 5,
            "batch_size": 50,
            "max_retries": 3
        },
        "fetcher": {
            "method": "cloudscraper",
            "workers": 5,
            "batch_size": 100,
            "max_retries": 3,
            "limit": 0  # 0 means no limit
        },
        "rag": {
            "chunk_size": 1000,
            "chunk_overlap": 200,
            "semantic": True,
            "preserve_sections": True,
            "export_vector_db": True
        }
    }
    
    if config_file and os.path.exists(config_file):
        with open(config_file, "r", encoding="utf-8") as f:
            user_config = json.load(f)
        # Merge configs
        for key, value in user_config.items():
            if isinstance(value, dict) and key in default_config:
                default_config[key].update(value)
            else:
                default_config[key] = value
    
    return default_config


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Run complete legal document crawling and RAG pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run complete pipeline in test mode (first 5 pages, 10 documents)
  python run_pipeline.py --test

  # Run complete pipeline for all pages
  python run_pipeline.py

  # Skip crawling stage (use existing URLs)
  python run_pipeline.py --skip-crawl

  # Skip fetching stage (use existing documents)
  python run_pipeline.py --skip-fetch

  # Only crawl and fetch, skip RAG processing
  python run_pipeline.py --skip-rag

  # Use custom configuration file
  python run_pipeline.py --config config.json
        """
    )
    
    parser.add_argument("--test", action="store_true",
                       help="Run in test mode (limited data)")
    parser.add_argument("--skip-crawl", action="store_true",
                       help="Skip URL crawling stage")
    parser.add_argument("--skip-fetch", action="store_true",
                       help="Skip document fetching stage")
    parser.add_argument("--skip-rag", action="store_true",
                       help="Skip RAG processing stage")
    parser.add_argument("--config", type=str,
                       help="Configuration file (JSON)")
    parser.add_argument("--urls-file", type=str,
                       help="Use specific URLs file (when skipping crawl)")
    parser.add_argument("--documents-file", type=str,
                       help="Use specific documents file (when skipping fetch)")
    
    # Crawler options
    parser.add_argument("--start-page", type=int,
                       help="Starting page for crawler")
    parser.add_argument("--end-page", type=int,
                       help="Ending page for crawler")
    parser.add_argument("--crawler-workers", type=int,
                       help="Number of concurrent crawler workers")
    
    # Fetcher options
    parser.add_argument("--fetch-limit", type=int,
                       help="Limit number of documents to fetch")
    parser.add_argument("--fetcher-workers", type=int,
                       help="Number of concurrent fetcher workers")
    
    # RAG options
    parser.add_argument("--chunk-size", type=int,
                       help="Chunk size in tokens")
    parser.add_argument("--chunk-overlap", type=int,
                       help="Chunk overlap in tokens")
    parser.add_argument("--no-semantic", action="store_true",
                       help="Disable semantic chunking")
    
    args = parser.parse_args()
    
    # Load configuration
    config = load_config(args.config)
    
    # Apply command line overrides
    if args.test:
        config["test_mode"] = True
    
    if args.skip_crawl:
        config["skip_crawl"] = True
    if args.skip_fetch:
        config["skip_fetch"] = True
    if args.skip_rag:
        config["skip_rag"] = True
    
    if args.urls_file:
        config["urls_file"] = args.urls_file
    if args.documents_file:
        config["documents_file"] = args.documents_file
    
    # Crawler options
    if args.start_page:
        config["crawler"]["start_page"] = args.start_page
    if args.end_page:
        config["crawler"]["end_page"] = args.end_page
    if args.crawler_workers:
        config["crawler"]["workers"] = args.crawler_workers
    
    # Fetcher options
    if args.fetch_limit:
        config["fetcher"]["limit"] = args.fetch_limit
    if args.fetcher_workers:
        config["fetcher"]["workers"] = args.fetcher_workers
    
    # RAG options
    if args.chunk_size:
        config["rag"]["chunk_size"] = args.chunk_size
    if args.chunk_overlap:
        config["rag"]["chunk_overlap"] = args.chunk_overlap
    if args.no_semantic:
        config["rag"]["semantic"] = False
    
    # Run pipeline
    orchestrator = PipelineOrchestrator(config)
    orchestrator.run()


if __name__ == "__main__":
    main()
