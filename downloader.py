"""
Multi-threaded file downloader
"""

import os
import threading
import time
import logging
from pathlib import Path
from urllib.parse import urlparse
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import colorama
from colorama import Fore, Style

from progress_tracker import ProgressTracker, RichProgressTracker
from utils import get_filename_from_url, sanitize_filename, print_error, print_warning, print_success

class DownloadThread(threading.Thread):
    """Individual download thread for chunk-based downloading"""
    
    def __init__(self, url, output_file, start_byte, end_byte, thread_id, config, shared_data):
        super().__init__(daemon=True)
        self.url = url
        self.output_file = output_file
        self.start_byte = start_byte
        self.end_byte = end_byte
        self.thread_id = thread_id
        self.config = config
        self.shared_data = shared_data
        self.logger = logging.getLogger(f"DownloadThread-{thread_id}")
        
    def run(self):
        """Run the download thread"""
        try:
            self._download_chunk()
        except Exception as e:
            self.logger.error(f"Thread {self.thread_id} failed: {e}")
            self.shared_data['errors'].append(f"Thread {self.thread_id}: {e}")
    
    def _download_chunk(self):
        """Download a specific chunk of the file"""
        # Setup session with retries
        session = requests.Session()
        retry_strategy = Retry(
            total=self.config.max_retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        # Set range header for chunk download
        headers = self.config.headers.copy()
        if self.end_byte:
            headers['Range'] = f'bytes={self.start_byte}-{self.end_byte}'
        else:
            headers['Range'] = f'bytes={self.start_byte}-'
        
        try:
            response = session.get(
                self.url,
                headers=headers,
                stream=True,
                timeout=self.config.timeout
            )
            response.raise_for_status()
            
            # Create temporary file for this chunk
            temp_file = f"{self.output_file}.part{self.thread_id}"
            bytes_downloaded = 0
            
            with open(temp_file, 'wb') as f:
                for chunk in response.iter_content(chunk_size=self.config.chunk_size):
                    if chunk:
                        f.write(chunk)
                        bytes_downloaded += len(chunk)
                        
                        # Update shared progress
                        with self.shared_data['lock']:
                            self.shared_data['downloaded'] += len(chunk)
                            if self.shared_data['progress_tracker']:
                                self.shared_data['progress_tracker'].update(
                                    self.shared_data['downloaded']
                                )
            
            # Mark thread as completed
            with self.shared_data['lock']:
                self.shared_data['completed_threads'] += 1
            
            self.logger.debug(f"Thread {self.thread_id} completed: {bytes_downloaded} bytes")
            
        except Exception as e:
            self.logger.error(f"Thread {self.thread_id} error: {e}")
            # Clean up partial file
            temp_file = f"{self.output_file}.part{self.thread_id}"
            if os.path.exists(temp_file):
                os.remove(temp_file)
            raise

class FileDownloader:
    """Multi-threaded file downloader"""
    
    def __init__(self, config):
        self.config = config
        self.logger = logging.getLogger("FileDownloader")
        self.session = self._create_session()
        
    def _create_session(self):
        """Create requests session with retry strategy"""
        session = requests.Session()
        retry_strategy = Retry(
            total=self.config.max_retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        return session
    
    def download(self, url):
        """Download a file from URL"""
        try:
            # Get file info
            file_info = self._get_file_info(url)
            if not file_info:
                return False
            
            filename = file_info['filename']
            total_size = file_info['size']
            supports_ranges = file_info['supports_ranges']
            
            output_path = os.path.join(self.config.output_dir, filename)
            
            # Check if file already exists and handle resume
            if os.path.exists(output_path):
                if self.config.resume_downloads:
                    existing_size = os.path.getsize(output_path)
                    if existing_size == total_size:
                        print_success(f"File already exists and is complete: {filename}")
                        return True
                    elif existing_size < total_size and supports_ranges:
                        print(f"{Fore.YELLOW}⏳{Style.RESET_ALL} Resuming download: {filename}")
                        return self._resume_download(url, output_path, existing_size, total_size)
                else:
                    print_warning(f"File exists, overwriting: {filename}")
            
            # Start progress tracking
            if self.config.verbose:
                progress_tracker = ProgressTracker(self.config)
            else:
                progress_tracker = RichProgressTracker(self.config)
            
            progress_tracker.start(filename, total_size)
            
            try:
                if supports_ranges and total_size > 1024 * 1024 and self.config.max_threads > 1:
                    # Multi-threaded download for large files
                    success = self._download_multithreaded(url, output_path, total_size, progress_tracker)
                else:
                    # Single-threaded download
                    success = self._download_single_threaded(url, output_path, progress_tracker)
                
                progress_tracker.stop()
                return success
                
            except Exception as e:
                progress_tracker.stop()
                raise e
                
        except Exception as e:
            print_error(f"Download failed: {e}")
            return False
    
    def _get_file_info(self, url):
        """Get file information (size, name, range support)"""
        try:
            # Send HEAD request to get file info
            response = self.session.head(url, headers=self.config.headers, timeout=self.config.timeout)
            
            # If HEAD is not supported, try GET with range 0-0
            if response.status_code == 405:
                headers = self.config.headers.copy()
                headers['Range'] = 'bytes=0-0'
                response = self.session.get(url, headers=headers, timeout=self.config.timeout)
            
            response.raise_for_status()
            
            # Get filename
            filename = self._extract_filename(response, url)
            
            # Get file size
            content_length = response.headers.get('Content-Length')
            if content_length:
                total_size = int(content_length)
            else:
                total_size = 0
            
            # Check range support
            supports_ranges = response.headers.get('Accept-Ranges') == 'bytes'
            
            return {
                'filename': filename,
                'size': total_size,
                'supports_ranges': supports_ranges
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get file info: {e}")
            return None
    
    def _extract_filename(self, response, url):
        """Extract filename from response or URL"""
        # Try Content-Disposition header first
        content_disposition = response.headers.get('Content-Disposition', '')
        if 'filename=' in content_disposition:
            # Extract filename from Content-Disposition
            import re
            match = re.search(r'filename[*]?=([^;]+)', content_disposition)
            if match:
                filename = match.group(1).strip('"\'')
                return sanitize_filename(filename)
        
        # Fall back to URL-based filename
        return get_filename_from_url(url)
    
    def _download_single_threaded(self, url, output_path, progress_tracker):
        """Download file using single thread"""
        try:
            response = self.session.get(
                url,
                headers=self.config.headers,
                stream=True,
                timeout=self.config.timeout
            )
            response.raise_for_status()
            
            bytes_downloaded = 0
            
            with open(output_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=self.config.chunk_size):
                    if chunk:
                        f.write(chunk)
                        bytes_downloaded += len(chunk)
                        progress_tracker.update(bytes_downloaded)
            
            return True
            
        except Exception as e:
            self.logger.error(f"Single-threaded download failed: {e}")
            # Clean up partial file
            if os.path.exists(output_path):
                os.remove(output_path)
            return False
    
    def _download_multithreaded(self, url, output_path, total_size, progress_tracker):
        """Download file using multiple threads"""
        try:
            # Calculate chunk size per thread
            chunk_size = total_size // self.config.max_threads
            
            # Shared data for threads
            shared_data = {
                'downloaded': 0,
                'completed_threads': 0,
                'errors': [],
                'lock': threading.Lock(),
                'progress_tracker': progress_tracker
            }
            
            # Create and start download threads
            threads = []
            for i in range(self.config.max_threads):
                start_byte = i * chunk_size
                
                if i == self.config.max_threads - 1:
                    # Last thread downloads remaining bytes
                    end_byte = total_size - 1
                else:
                    end_byte = start_byte + chunk_size - 1
                
                thread = DownloadThread(
                    url, output_path, start_byte, end_byte, i, self.config, shared_data
                )
                threads.append(thread)
                thread.start()
            
            # Wait for all threads to complete
            for thread in threads:
                thread.join()
            
            # Check for errors
            if shared_data['errors']:
                raise Exception(f"Download errors: {shared_data['errors']}")
            
            # Combine all chunks into final file
            success = self._combine_chunks(output_path, self.config.max_threads)
            
            return success
            
        except Exception as e:
            self.logger.error(f"Multi-threaded download failed: {e}")
            self._cleanup_chunks(output_path, self.config.max_threads)
            return False
    
    def _combine_chunks(self, output_path, num_threads):
        """Combine downloaded chunks into final file"""
        try:
            with open(output_path, 'wb') as output_file:
                for i in range(num_threads):
                    chunk_file = f"{output_path}.part{i}"
                    if os.path.exists(chunk_file):
                        with open(chunk_file, 'rb') as chunk:
                            output_file.write(chunk.read())
                        os.remove(chunk_file)
                    else:
                        raise Exception(f"Missing chunk file: {chunk_file}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to combine chunks: {e}")
            self._cleanup_chunks(output_path, num_threads)
            return False
    
    def _cleanup_chunks(self, output_path, num_threads):
        """Clean up partial chunk files"""
        for i in range(num_threads):
            chunk_file = f"{output_path}.part{i}"
            if os.path.exists(chunk_file):
                try:
                    os.remove(chunk_file)
                except Exception:
                    pass
    
    def _resume_download(self, url, output_path, existing_size, total_size):
        """Resume an interrupted download"""
        try:
            headers = self.config.headers.copy()
            headers['Range'] = f'bytes={existing_size}-'
            
            response = self.session.get(
                url,
                headers=headers,
                stream=True,
                timeout=self.config.timeout
            )
            response.raise_for_status()
            
            # Setup progress tracking
            filename = os.path.basename(output_path)
            if self.config.verbose:
                progress_tracker = ProgressTracker(self.config)
            else:
                progress_tracker = RichProgressTracker(self.config)
            
            progress_tracker.start(filename, total_size)
            progress_tracker.update(existing_size)  # Start from existing progress
            
            bytes_downloaded = existing_size
            
            with open(output_path, 'ab') as f:  # Append mode
                for chunk in response.iter_content(chunk_size=self.config.chunk_size):
                    if chunk:
                        f.write(chunk)
                        bytes_downloaded += len(chunk)
                        progress_tracker.update(bytes_downloaded)
            
            progress_tracker.stop()
            return True
            
        except Exception as e:
            self.logger.error(f"Resume download failed: {e}")
            return False
