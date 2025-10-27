#!/usr/bin/env python3
"""
Scheduler for automated pipeline runs
Supports cron-like scheduling for regular crawling
"""

import os
import sys
import json
import time
import logging
import subprocess
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import schedule

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class PipelineScheduler:
    """Manages scheduled pipeline runs"""
    
    def __init__(self, config_path: str = "config/scheduler_config.json"):
        self.config = self.load_config(config_path)
        self.logger = self.setup_logging()
        self.running = False
        
    def load_config(self, config_path: str) -> Dict:
        """Load scheduler configuration"""
        default_config = {
            "schedules": [
                {
                    "name": "daily_crawl",
                    "type": "daily",
                    "time": "02:00",
                    "command": "python src/run_pipeline.py",
                    "enabled": True
                },
                {
                    "name": "hourly_check",
                    "type": "interval",
                    "interval_minutes": 60,
                    "command": "python src/run_pipeline.py --test",
                    "enabled": False
                }
            ],
            "max_retries": 3,
            "retry_delay": 300,
            "notification": {
                "enabled": False,
                "email": None,
                "webhook": None
            }
        }
        
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                user_config = json.load(f)
                default_config.update(user_config)
        
        return default_config
    
    def setup_logging(self) -> logging.Logger:
        """Setup logging configuration"""
        os.makedirs("logs", exist_ok=True)
        
        logger = logging.getLogger(__name__)
        logger.setLevel(logging.INFO)
        
        # File handler
        fh = logging.FileHandler("logs/scheduler.log")
        fh.setLevel(logging.INFO)
        
        # Console handler
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        
        # Formatter
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        fh.setFormatter(formatter)
        ch.setFormatter(formatter)
        
        logger.addHandler(fh)
        logger.addHandler(ch)
        
        return logger
    
    def run_pipeline(self, command: str, name: str = "manual") -> bool:
        """Execute pipeline command"""
        self.logger.info(f"Starting scheduled job: {name}")
        self.logger.info(f"Command: {command}")
        
        # Check if another job is running
        if self.running:
            self.logger.warning("Another job is already running, skipping...")
            return False
        
        self.running = True
        start_time = datetime.now()
        
        try:
            # Run command
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            )
            
            duration = (datetime.now() - start_time).total_seconds()
            
            if result.returncode == 0:
                self.logger.info(f"Job {name} completed successfully in {duration:.2f} seconds")
                self.send_notification(f"✅ Job {name} completed successfully", 
                                     f"Duration: {duration:.2f} seconds")
                return True
            else:
                self.logger.error(f"Job {name} failed with exit code {result.returncode}")
                self.logger.error(f"Error output: {result.stderr}")
                self.send_notification(f"❌ Job {name} failed", 
                                     f"Exit code: {result.returncode}\nError: {result.stderr[:500]}")
                return False
                
        except Exception as e:
            self.logger.error(f"Exception running job {name}: {e}")
            self.send_notification(f"❌ Job {name} crashed", str(e))
            return False
            
        finally:
            self.running = False
    
    def send_notification(self, subject: str, message: str):
        """Send notification (email/webhook)"""
        if not self.config.get('notification', {}).get('enabled'):
            return
        
        # Webhook notification
        webhook = self.config.get('notification', {}).get('webhook')
        if webhook:
            try:
                import requests
                payload = {
                    "text": f"{subject}\n{message}",
                    "timestamp": datetime.now().isoformat()
                }
                requests.post(webhook, json=payload, timeout=10)
            except Exception as e:
                self.logger.error(f"Failed to send webhook notification: {e}")
    
    def setup_schedules(self):
        """Setup all scheduled jobs"""
        schedule.clear()
        
        for job_config in self.config.get('schedules', []):
            if not job_config.get('enabled', True):
                continue
            
            name = job_config.get('name', 'unnamed')
            command = job_config.get('command')
            job_type = job_config.get('type', 'daily')
            
            if job_type == 'daily':
                time_str = job_config.get('time', '02:00')
                schedule.every().day.at(time_str).do(
                    self.run_pipeline, command=command, name=name
                )
                self.logger.info(f"Scheduled daily job '{name}' at {time_str}")
                
            elif job_type == 'hourly':
                schedule.every().hour.do(
                    self.run_pipeline, command=command, name=name
                )
                self.logger.info(f"Scheduled hourly job '{name}'")
                
            elif job_type == 'interval':
                minutes = job_config.get('interval_minutes', 60)
                schedule.every(minutes).minutes.do(
                    self.run_pipeline, command=command, name=name
                )
                self.logger.info(f"Scheduled job '{name}' every {minutes} minutes")
                
            elif job_type == 'weekly':
                day = job_config.get('day', 'monday')
                time_str = job_config.get('time', '02:00')
                getattr(schedule.every(), day.lower()).at(time_str).do(
                    self.run_pipeline, command=command, name=name
                )
                self.logger.info(f"Scheduled weekly job '{name}' on {day} at {time_str}")
    
    def run(self):
        """Main scheduler loop"""
        self.logger.info("Pipeline Scheduler started")
        self.logger.info(f"Loaded {len(self.config.get('schedules', []))} schedules")
        
        # Setup schedules
        self.setup_schedules()
        
        # Show next runs
        self.logger.info("Next scheduled runs:")
        for job in schedule.jobs:
            self.logger.info(f"  - {job}")
        
        # Main loop
        while True:
            try:
                schedule.run_pending()
                time.sleep(60)  # Check every minute
                
            except KeyboardInterrupt:
                self.logger.info("Scheduler stopped by user")
                break
                
            except Exception as e:
                self.logger.error(f"Scheduler error: {e}")
                time.sleep(60)


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Pipeline scheduler for automated runs"
    )
    
    parser.add_argument('--config', type=str, 
                       default='config/scheduler_config.json',
                       help='Configuration file path')
    parser.add_argument('--list', action='store_true',
                       help='List scheduled jobs')
    parser.add_argument('--run-now', type=str,
                       help='Run a specific job immediately')
    parser.add_argument('--daemon', action='store_true',
                       help='Run scheduler daemon')
    
    args = parser.parse_args()
    
    scheduler = PipelineScheduler(args.config)
    
    if args.list:
        print("\nScheduled Jobs:")
        print("=" * 50)
        for job in scheduler.config.get('schedules', []):
            status = "✅ Enabled" if job.get('enabled') else "❌ Disabled"
            print(f"- {job.get('name')}: {job.get('type')} - {status}")
            print(f"  Command: {job.get('command')}")
            if job.get('type') == 'daily':
                print(f"  Time: {job.get('time')}")
            elif job.get('type') == 'interval':
                print(f"  Interval: {job.get('interval_minutes')} minutes")
            print()
    
    elif args.run_now:
        # Find and run specific job
        for job in scheduler.config.get('schedules', []):
            if job.get('name') == args.run_now:
                scheduler.run_pipeline(job.get('command'), args.run_now)
                break
        else:
            print(f"Job '{args.run_now}' not found")
    
    else:  # Default to daemon mode
        scheduler.run()


if __name__ == "__main__":
    main()
