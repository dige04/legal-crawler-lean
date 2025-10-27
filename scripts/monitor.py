#!/usr/bin/env python3
"""
Monitoring script for pipeline status and statistics
Provides real-time insights into crawling progress
"""

import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
import argparse

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class PipelineMonitor:
    """Monitor pipeline execution and statistics"""
    
    def __init__(self):
        self.data_dir = Path("data")
        self.logs_dir = Path("logs")
        
    def get_file_stats(self, directory: Path) -> Dict:
        """Get statistics about files in a directory"""
        if not directory.exists():
            return {"count": 0, "total_size": 0, "last_modified": None}
        
        files = list(directory.glob("**/*.json"))
        if not files:
            return {"count": 0, "total_size": 0, "last_modified": None}
        
        total_size = sum(f.stat().st_size for f in files)
        last_modified = max(f.stat().st_mtime for f in files)
        
        return {
            "count": len(files),
            "total_size": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "last_modified": datetime.fromtimestamp(last_modified).isoformat()
        }
    
    def get_crawler_stats(self) -> Dict:
        """Get crawler statistics from saved files"""
        stats = {
            "urls": 0,
            "documents": 0,
            "chunks": 0,
            "last_run": None
        }
        
        # Check for URL files
        url_files = list(self.data_dir.glob("raw/*_links.json"))
        for file in url_files:
            try:
                with open(file, 'r') as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        stats["urls"] += len(data)
            except:
                pass
        
        # Check for document files
        doc_dir = self.data_dir / "raw" / "documents"
        if doc_dir.exists():
            doc_files = list(doc_dir.glob("*.json"))
            for file in doc_files:
                try:
                    with open(file, 'r') as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            stats["documents"] += len(data)
                except:
                    pass
        
        # Check for RAG chunks
        chunk_files = list(self.data_dir.glob("processed/rag_chunks*.json"))
        for file in chunk_files:
            try:
                with open(file, 'r') as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        stats["chunks"] += len(data)
            except:
                pass
        
        # Get last run time from logs
        log_files = list(self.logs_dir.glob("pipeline*.log"))
        if log_files:
            latest_log = max(log_files, key=lambda f: f.stat().st_mtime)
            stats["last_run"] = datetime.fromtimestamp(
                latest_log.stat().st_mtime
            ).isoformat()
        
        return stats
    
    def get_recent_logs(self, lines: int = 20) -> List[str]:
        """Get recent log entries"""
        log_files = list(self.logs_dir.glob("*.log"))
        if not log_files:
            return ["No log files found"]
        
        # Get most recent log file
        latest_log = max(log_files, key=lambda f: f.stat().st_mtime)
        
        with open(latest_log, 'r') as f:
            all_lines = f.readlines()
            return all_lines[-lines:]
    
    def display_dashboard(self):
        """Display monitoring dashboard"""
        # Clear screen
        os.system('clear' if os.name == 'posix' else 'cls')
        
        print("=" * 70)
        print(" LEGAL CRAWLER MONITORING DASHBOARD ".center(70))
        print("=" * 70)
        print(f" Last Update: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ".center(70))
        print("=" * 70)
        print()
        
        # Crawler statistics
        stats = self.get_crawler_stats()
        print("📊 CRAWLER STATISTICS")
        print("-" * 35)
        print(f"  URLs Crawled:      {stats['urls']:,}")
        print(f"  Documents Fetched: {stats['documents']:,}")
        print(f"  RAG Chunks:        {stats['chunks']:,}")
        if stats['last_run']:
            print(f"  Last Run:          {stats['last_run']}")
        print()
        
        # File statistics
        print("💾 STORAGE STATISTICS")
        print("-" * 35)
        
        for dir_name, dir_path in [
            ("Raw Data", self.data_dir / "raw"),
            ("Processed", self.data_dir / "processed"),
            ("Exports", self.data_dir / "exports")
        ]:
            dir_stats = self.get_file_stats(dir_path)
            print(f"  {dir_name:12} {dir_stats['count']:4} files, "
                  f"{dir_stats['total_size_mb']:8.2f} MB")
        print()
        
        # Recent activity
        print("📝 RECENT ACTIVITY")
        print("-" * 35)
        recent_logs = self.get_recent_logs(10)
        for line in recent_logs[-5:]:  # Show last 5 lines
            # Truncate long lines
            line = line.strip()
            if len(line) > 65:
                line = line[:62] + "..."
            print(f"  {line}")
        print()
        
        # Check for errors
        error_count = sum(1 for line in recent_logs if 'ERROR' in line)
        warning_count = sum(1 for line in recent_logs if 'WARNING' in line)
        
        if error_count > 0 or warning_count > 0:
            print("⚠️  ALERTS")
            print("-" * 35)
            if error_count > 0:
                print(f"  🔴 {error_count} errors in recent logs")
            if warning_count > 0:
                print(f"  🟡 {warning_count} warnings in recent logs")
            print()
        
        print("=" * 70)
    
    def watch(self, interval: int = 5):
        """Watch mode - continuous monitoring"""
        try:
            while True:
                self.display_dashboard()
                print(f"\n[Refreshing every {interval} seconds. Press Ctrl+C to exit]")
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\n\nMonitoring stopped.")
    
    def export_stats(self, output_file: str = "stats.json"):
        """Export statistics to JSON file"""
        stats = {
            "timestamp": datetime.now().isoformat(),
            "crawler": self.get_crawler_stats(),
            "storage": {
                "raw": self.get_file_stats(self.data_dir / "raw"),
                "processed": self.get_file_stats(self.data_dir / "processed"),
                "exports": self.get_file_stats(self.data_dir / "exports")
            }
        }
        
        with open(output_file, 'w') as f:
            json.dump(stats, f, indent=2)
        
        print(f"Statistics exported to {output_file}")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Monitor legal crawler pipeline"
    )
    
    parser.add_argument('--watch', action='store_true',
                       help='Watch mode (continuous monitoring)')
    parser.add_argument('--interval', type=int, default=5,
                       help='Refresh interval in seconds (default: 5)')
    parser.add_argument('--export', type=str,
                       help='Export statistics to JSON file')
    parser.add_argument('--logs', type=int,
                       help='Show last N log lines')
    
    args = parser.parse_args()
    
    monitor = PipelineMonitor()
    
    if args.export:
        monitor.export_stats(args.export)
    elif args.logs:
        logs = monitor.get_recent_logs(args.logs)
        for line in logs:
            print(line.strip())
    elif args.watch:
        monitor.watch(args.interval)
    else:
        # Default: show dashboard once
        monitor.display_dashboard()


if __name__ == "__main__":
    main()
