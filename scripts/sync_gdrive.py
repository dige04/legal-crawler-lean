#!/usr/bin/env python3
"""
Google Drive Sync Script for Legal Crawler
Automatically syncs crawled data to Google Drive for backup
"""

import os
import sys
import json
import time
import argparse
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
import hashlib

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    import pickle
except ImportError:
    print("Google Drive dependencies not installed. Please run:")
    print("pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib")
    sys.exit(1)

# Google Drive API scope
SCOPES = ['https://www.googleapis.com/auth/drive.file']

class GoogleDriveSync:
    """Handles synchronization with Google Drive"""
    
    def __init__(self, config_path: str = "config/gdrive_config.json"):
        self.config = self.load_config(config_path)
        self.service = None
        self.logger = self.setup_logging()
        self.file_hashes = {}  # Track file hashes to avoid duplicate uploads
        
    def load_config(self, config_path: str) -> Dict:
        """Load configuration from JSON file"""
        default_config = {
            "folder_id": None,
            "sync_interval": 3600,  # 1 hour
            "sync_paths": [
                "data/raw",
                "data/processed",
                "data/exports"
            ],
            "exclude_patterns": [
                "*.tmp",
                "*.log",
                ".DS_Store"
            ]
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
        fh = logging.FileHandler("logs/gdrive_sync.log")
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
    
    def authenticate(self):
        """Authenticate and build Google Drive service"""
        creds = None
        token_file = 'config/token.pickle'
        
        # Load existing token
        if os.path.exists(token_file):
            with open(token_file, 'rb') as token:
                creds = pickle.load(token)
        
        # Refresh or get new token
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists('config/credentials.json'):
                    self.logger.error("credentials.json not found in config/")
                    self.logger.info("Please follow these steps:")
                    self.logger.info("1. Go to https://console.cloud.google.com")
                    self.logger.info("2. Create a new project or select existing")
                    self.logger.info("3. Enable Google Drive API")
                    self.logger.info("4. Create credentials (OAuth 2.0 Client ID)")
                    self.logger.info("5. Download credentials.json to config/")
                    sys.exit(1)
                
                flow = InstalledAppFlow.from_client_secrets_file(
                    'config/credentials.json', SCOPES)
                creds = flow.run_local_server(port=0)
            
            # Save token for future use
            os.makedirs('config', exist_ok=True)
            with open(token_file, 'wb') as token:
                pickle.dump(creds, token)
        
        self.service = build('drive', 'v3', credentials=creds)
        self.logger.info("Successfully authenticated with Google Drive")
    
    def create_folder(self, name: str, parent_id: str = None) -> str:
        """Create a folder in Google Drive"""
        file_metadata = {
            'name': name,
            'mimeType': 'application/vnd.google-apps.folder'
        }
        
        if parent_id:
            file_metadata['parents'] = [parent_id]
        
        file = self.service.files().create(
            body=file_metadata,
            fields='id'
        ).execute()
        
        return file.get('id')
    
    def folder_exists(self, name: str, parent_id: str = None) -> Optional[str]:
        """Check if folder exists and return its ID"""
        query = f"name='{name}' and mimeType='application/vnd.google-apps.folder'"
        
        if parent_id:
            query += f" and '{parent_id}' in parents"
        
        results = self.service.files().list(
            q=query,
            fields="files(id, name)"
        ).execute()
        
        items = results.get('files', [])
        return items[0]['id'] if items else None
    
    def upload_file(self, file_path: str, folder_id: str = None) -> bool:
        """Upload a file to Google Drive"""
        try:
            file_name = os.path.basename(file_path)
            
            # Check if file has changed
            file_hash = self.get_file_hash(file_path)
            if file_path in self.file_hashes and self.file_hashes[file_path] == file_hash:
                self.logger.debug(f"File unchanged, skipping: {file_name}")
                return True
            
            # Check if file exists in Drive
            query = f"name='{file_name}'"
            if folder_id:
                query += f" and '{folder_id}' in parents"
            
            results = self.service.files().list(
                q=query,
                fields="files(id)"
            ).execute()
            
            items = results.get('files', [])
            
            file_metadata = {'name': file_name}
            if folder_id:
                file_metadata['parents'] = [folder_id]
            
            media = MediaFileUpload(file_path, resumable=True)
            
            if items:
                # Update existing file
                file_id = items[0]['id']
                file = self.service.files().update(
                    fileId=file_id,
                    media_body=media
                ).execute()
                self.logger.info(f"Updated: {file_name}")
            else:
                # Create new file
                file = self.service.files().create(
                    body=file_metadata,
                    media_body=media,
                    fields='id'
                ).execute()
                self.logger.info(f"Uploaded: {file_name}")
            
            # Update hash cache
            self.file_hashes[file_path] = file_hash
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to upload {file_path}: {e}")
            return False
    
    def get_file_hash(self, file_path: str) -> str:
        """Calculate file hash for change detection"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
    
    def should_exclude(self, file_path: str) -> bool:
        """Check if file should be excluded from sync"""
        from fnmatch import fnmatch
        
        file_name = os.path.basename(file_path)
        for pattern in self.config.get('exclude_patterns', []):
            if fnmatch(file_name, pattern):
                return True
        return False
    
    def sync_folder(self, local_path: str, drive_folder_id: str = None):
        """Sync a local folder to Google Drive"""
        if not os.path.exists(local_path):
            self.logger.warning(f"Path does not exist: {local_path}")
            return
        
        # Get or create Drive folder
        if not drive_folder_id:
            drive_folder_id = self.config.get('folder_id')
        
        if not drive_folder_id:
            # Create root folder if not specified
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            folder_name = f"legal-crawler-backup-{timestamp}"
            drive_folder_id = self.create_folder(folder_name)
            self.logger.info(f"Created Drive folder: {folder_name}")
            
            # Save folder ID for future use
            self.config['folder_id'] = drive_folder_id
            with open('config/gdrive_config.json', 'w') as f:
                json.dump(self.config, f, indent=2)
        
        # Create folder structure in Drive
        local_folder_name = os.path.basename(local_path)
        sub_folder_id = self.folder_exists(local_folder_name, drive_folder_id)
        if not sub_folder_id:
            sub_folder_id = self.create_folder(local_folder_name, drive_folder_id)
        
        # Upload files
        for root, dirs, files in os.walk(local_path):
            for file in files:
                file_path = os.path.join(root, file)
                
                if self.should_exclude(file_path):
                    continue
                
                # Create subdirectories in Drive if needed
                rel_path = os.path.relpath(root, local_path)
                if rel_path != '.':
                    # Create nested folder structure
                    current_folder_id = sub_folder_id
                    for folder in rel_path.split(os.sep):
                        next_folder_id = self.folder_exists(folder, current_folder_id)
                        if not next_folder_id:
                            next_folder_id = self.create_folder(folder, current_folder_id)
                        current_folder_id = next_folder_id
                    
                    self.upload_file(file_path, current_folder_id)
                else:
                    self.upload_file(file_path, sub_folder_id)
    
    def sync_all(self):
        """Sync all configured paths"""
        self.logger.info("Starting sync process...")
        
        for path in self.config.get('sync_paths', []):
            self.logger.info(f"Syncing {path}...")
            self.sync_folder(path)
        
        self.logger.info("Sync completed")
    
    def daemon_mode(self):
        """Run in daemon mode with periodic sync"""
        interval = self.config.get('sync_interval', 3600)
        self.logger.info(f"Starting daemon mode (sync every {interval} seconds)")
        
        while True:
            try:
                self.sync_all()
                self.logger.info(f"Next sync in {interval} seconds...")
                time.sleep(interval)
            except KeyboardInterrupt:
                self.logger.info("Daemon stopped by user")
                break
            except Exception as e:
                self.logger.error(f"Sync failed: {e}")
                self.logger.info(f"Retrying in {interval} seconds...")
                time.sleep(interval)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Google Drive sync for legal document crawler"
    )
    
    parser.add_argument('--daemon', action='store_true',
                       help='Run in daemon mode (continuous sync)')
    parser.add_argument('--sync-now', action='store_true',
                       help='Perform one-time sync')
    parser.add_argument('--config', type=str, default='config/gdrive_config.json',
                       help='Configuration file path')
    parser.add_argument('--folder', type=str,
                       help='Specific folder to sync')
    parser.add_argument('--setup', action='store_true',
                       help='Run initial setup')
    
    args = parser.parse_args()
    
    # Initialize sync
    sync = GoogleDriveSync(args.config)
    
    # Authenticate
    sync.authenticate()
    
    if args.setup:
        print("\nGoogle Drive Sync Setup")
        print("=" * 50)
        print("Authentication successful!")
        print("\nPlease configure your sync settings in:")
        print(f"  {args.config}")
        print("\nYou can now run sync with:")
        print("  python scripts/sync_gdrive.py --sync-now")
        print("  python scripts/sync_gdrive.py --daemon")
        
    elif args.daemon:
        sync.daemon_mode()
        
    elif args.folder:
        sync.sync_folder(args.folder)
        
    else:  # Default to sync-now
        sync.sync_all()


if __name__ == "__main__":
    main()
