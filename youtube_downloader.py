"""
YouTube video and playlist downloader using yt-dlp
"""

import os
import logging
import threading
from pathlib import Path
import colorama
from colorama import Fore, Style

try:
    import yt_dlp
except ImportError:
    print(f"{Fore.RED}✗ Error:{Style.RESET_ALL} yt-dlp is not installed. Please install it with: pip install yt-dlp")
    yt_dlp = None

from progress_tracker import YouTubeProgressHook
from utils import sanitize_filename, print_error, print_warning, print_success, print_info

class YouTubeDownloader:
    """YouTube video and playlist downloader"""
    
    def __init__(self, config):
        self.config = config
        self.logger = logging.getLogger("YouTubeDownloader")
        
        if not yt_dlp:
            raise ImportError("yt-dlp is required for YouTube downloads")
    
    def download_video(self, url):
        """Download a single YouTube video"""
        try:
            print_info(f"Fetching video information...")
            
            # Setup yt-dlp options
            ydl_opts = self.config.youtube_opts.copy()
            
            # Add progress hook
            progress_hook = YouTubeProgressHook(self.config)
            ydl_opts['progress_hooks'] = [progress_hook]
            
            # Add error handling
            ydl_opts['ignoreerrors'] = False  # Don't ignore errors for single video
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # Extract video info first
                try:
                    info = ydl.extract_info(url, download=False)
                    if not info:
                        print_error("Could not extract video information")
                        return False
                    
                    video_title = info.get('title', 'Unknown Title')
                    duration = info.get('duration', 0)
                    uploader = info.get('uploader', 'Unknown')
                    view_count = info.get('view_count', 0)
                    
                    print(f"{Fore.CYAN}📺 Title:{Style.RESET_ALL} {video_title}")
                    print(f"{Fore.CYAN}👤 Uploader:{Style.RESET_ALL} {uploader}")
                    if duration:
                        print(f"{Fore.CYAN}⏱️  Duration:{Style.RESET_ALL} {self._format_duration(duration)}")
                    if view_count:
                        print(f"{Fore.CYAN}👁️  Views:{Style.RESET_ALL} {view_count:,}")
                    
                except Exception as e:
                    print_warning(f"Could not extract video info: {e}")
                
                # Download the video
                print(f"{Fore.YELLOW}⏳ Starting download...{Style.RESET_ALL}")
                ydl.download([url])
                
                # Clean up any supporting files
                self._cleanup_supporting_files(self.config.output_dir)
                
                return True
                
        except yt_dlp.DownloadError as e:
            print_error(f"YouTube download failed: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error in video download: {e}")
            print_error(f"Unexpected error: {e}")
            return False
    
    def download_playlist(self, url):
        """Download a YouTube playlist"""
        try:
            print_info(f"Fetching playlist information...")
            
            # Setup yt-dlp options for playlist
            ydl_opts = self.config.youtube_opts.copy()
            ydl_opts['noplaylist'] = False  # Enable playlist download
            ydl_opts['playlistend'] = None  # Download all videos
            
            # Add progress hook
            progress_hook = YouTubeProgressHook(self.config)
            ydl_opts['progress_hooks'] = [progress_hook]
            
            # Extract playlist info first
            with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True}) as info_ydl:
                try:
                    playlist_info = info_ydl.extract_info(url, download=False)
                    if not playlist_info:
                        print_error("Could not extract playlist information")
                        return False
                    
                    playlist_title = playlist_info.get('title', 'Unknown Playlist')
                    entries = playlist_info.get('entries', [])
                    playlist_count = len([e for e in entries if e])  # Count valid entries
                    uploader = playlist_info.get('uploader', 'Unknown')
                    
                    print(f"{Fore.CYAN}📚 Playlist:{Style.RESET_ALL} {playlist_title}")
                    print(f"{Fore.CYAN}👤 Creator:{Style.RESET_ALL} {uploader}")
                    print(f"{Fore.CYAN}📹 Videos:{Style.RESET_ALL} {playlist_count}")
                    
                    if playlist_count == 0:
                        print_warning("Playlist appears to be empty or inaccessible")
                        return False
                    
                except Exception as e:
                    print_warning(f"Could not extract playlist info: {e}")
                    print_info("Proceeding with download anyway...")
            
            # Create playlist subfolder
            playlist_folder = sanitize_filename(playlist_title) if 'playlist_title' in locals() else 'playlist'
            playlist_path = os.path.join(self.config.output_dir, playlist_folder)
            Path(playlist_path).mkdir(parents=True, exist_ok=True)
            
            # Update output template for playlist - clean filename without extra metadata
            ydl_opts['outtmpl'] = os.path.join(playlist_path, '%(playlist_index)02d - %(title)s.%(ext)s')
            
            # Override config to ensure we get playlist folder
            self.config.output_dir = playlist_path
            
            # Download the playlist
            print(f"{Fore.YELLOW}⏳ Starting playlist download...{Style.RESET_ALL}")
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            
            # Clean up any supporting files
            self._cleanup_supporting_files(playlist_path)
            
            print_success(f"Playlist download completed: {playlist_folder}")
            return True
            
        except yt_dlp.DownloadError as e:
            print_error(f"YouTube playlist download failed: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error in playlist download: {e}")
            print_error(f"Unexpected error: {e}")
            return False
    
    def get_video_info(self, url):
        """Get video information without downloading"""
        try:
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'extract_flat': False
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                return info
                
        except Exception as e:
            self.logger.error(f"Failed to get video info: {e}")
            return None
    
    def get_available_formats(self, url):
        """Get available video formats"""
        try:
            info = self.get_video_info(url)
            if not info:
                return []
            
            formats = info.get('formats', [])
            available_formats = []
            
            for fmt in formats:
                format_info = {
                    'format_id': fmt.get('format_id'),
                    'ext': fmt.get('ext'),
                    'resolution': fmt.get('resolution', 'unknown'),
                    'filesize': fmt.get('filesize'),
                    'vcodec': fmt.get('vcodec'),
                    'acodec': fmt.get('acodec'),
                    'fps': fmt.get('fps'),
                    'format_note': fmt.get('format_note', '')
                }
                available_formats.append(format_info)
            
            return available_formats
            
        except Exception as e:
            self.logger.error(f"Failed to get available formats: {e}")
            return []
    
    def download_audio_only(self, url):
        """Download audio-only version of YouTube video"""
        try:
            print_info(f"Downloading audio only...")
            
            # Setup audio-only options - no ffmpeg conversion needed
            ydl_opts = self.config.youtube_opts.copy()
            ydl_opts.update({
                'format': 'bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best',
                'extractaudio': False,  # Don't convert, just download
                'audioformat': None,    # Don't convert format
                'outtmpl': os.path.join(self.config.output_dir, '%(title)s.%(ext)s'),
                'postprocessors': []    # No post-processing
            })
            
            # Add progress hook
            progress_hook = YouTubeProgressHook(self.config)
            ydl_opts['progress_hooks'] = [progress_hook]
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            
            return True
            
        except Exception as e:
            print_error(f"Audio download failed: {e}")
            return False
    
    def _cleanup_supporting_files(self, directory):
        """Remove supporting files like .json, .description, .info files"""
        try:
            for file_path in Path(directory).rglob('*'):
                if file_path.is_file():
                    # Remove supporting files
                    if any(file_path.suffix == ext for ext in ['.info.json', '.description', '.annotations.xml', '.live_chat.json']):
                        file_path.unlink()
                        if self.config.verbose:
                            print(f"Cleaned up: {file_path.name}")
                    # Also remove any .part files
                    elif file_path.suffix == '.part':
                        file_path.unlink()
                        if self.config.verbose:
                            print(f"Cleaned up: {file_path.name}")
        except Exception as e:
            if self.config.verbose:
                print_warning(f"Cleanup warning: {e}")

    def _format_duration(self, seconds):
        """Format duration in seconds to readable format"""
        if seconds < 60:
            return f"{seconds}s"
        elif seconds < 3600:
            minutes = seconds // 60
            secs = seconds % 60
            return f"{minutes}m {secs}s"
        else:
            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            return f"{hours}h {minutes}m"
    
    def _estimate_file_size(self, info):
        """Estimate file size from video info"""
        # Try to get filesize from format info
        formats = info.get('formats', [])
        for fmt in formats:
            if fmt.get('format_id') == info.get('format_id'):
                return fmt.get('filesize')
        
        # Fallback estimation based on duration and quality
        duration = info.get('duration', 0)
        if duration:
            # Rough estimation: 1MB per minute for average quality
            return duration * 1024 * 1024 // 60
        
        return 0

class BatchYouTubeDownloader:
    """Batch downloader for multiple YouTube URLs"""
    
    def __init__(self, config):
        self.config = config
        self.downloader = YouTubeDownloader(config)
        self.logger = logging.getLogger("BatchYouTubeDownloader")
    
    def download_urls(self, urls):
        """Download multiple YouTube URLs"""
        successful = 0
        failed = 0
        
        for i, url in enumerate(urls, 1):
            print(f"\n{Fore.CYAN}[{i}/{len(urls)}]{Style.RESET_ALL} Processing: {url}")
            
            try:
                if 'playlist' in url:
                    success = self.downloader.download_playlist(url)
                else:
                    success = self.downloader.download_video(url)
                
                if success:
                    successful += 1
                else:
                    failed += 1
                    
            except Exception as e:
                self.logger.error(f"Failed to download {url}: {e}")
                print_error(f"Failed to download: {e}")
                failed += 1
        
        # Print summary
        print(f"\n{Fore.CYAN}📊 Batch Download Summary:{Style.RESET_ALL}")
        print(f"  {Fore.GREEN}✓ Successful:{Style.RESET_ALL} {successful}")
        print(f"  {Fore.RED}✗ Failed:{Style.RESET_ALL} {failed}")
        
        return successful, failed
