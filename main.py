#!/usr/bin/env python3
"""
Osm Download Manager (ODM) - Multi-threaded download manager with YouTube support
"""

import argparse
import sys
import os
from pathlib import Path
from urllib.parse import urlparse
import colorama
from colorama import Fore, Style
from rich.console import Console

from config import Config
from downloader import FileDownloader
from youtube_downloader import YouTubeDownloader
from utils import is_youtube_url, validate_url, setup_logging

# Initialize colorama for cross-platform colored output
colorama.init(autoreset=True)
console = Console()

def print_banner():
    """Print application banner"""
    banner = f"""
{Fore.GREEN}╔══════════════════════════════════════════════════════════════╗
║                   OSM DOWNLOAD MANAGER v1.0                 ║
║              Multi-threaded Downloads & YouTube             ║
╚══════════════════════════════════════════════════════════════╝{Style.RESET_ALL}
"""
    print(banner)

def parse_arguments():
    """Parse command-line arguments"""
    parser = argparse.ArgumentParser(
        description="Multi-threaded download manager with YouTube support",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
{Fore.CYAN}Examples:{Style.RESET_ALL}
  odm https://example.com/file.zip ./downloads/
  odm https://youtube.com/watch?v=VIDEO_ID ./videos/
  odm https://youtube.com/playlist?list=PLAYLIST_ID ./playlists/
  odm https://example.com/file.zip ./downloads/ -t 8
  odm https://example.com/largefile.zip ./downloads/ --resume
        """
    )
    
    parser.add_argument('url', help='URL to download')
    parser.add_argument('output_path', help='Output directory or file path')
    parser.add_argument('-t', '--threads', type=int, default=4,
                      help='Number of download threads (default: 4)')
    parser.add_argument('--resume', action='store_true',
                      help='Resume interrupted downloads')
    parser.add_argument('--quality', default='best[ext=mp4]/best[height>=720]/best',
                      help='YouTube video quality (default: highest single stream)')
    parser.add_argument('--audio-only', action='store_true',
                      help='Download audio only for YouTube videos')
    parser.add_argument('--playlist', action='store_true',
                      help='Download entire YouTube playlist')
    parser.add_argument('--verbose', '-v', action='store_true',
                      help='Enable verbose logging')
    parser.add_argument('--max-retries', type=int, default=3,
                      help='Maximum download retries (default: 3)')
    
    return parser.parse_args()

def create_output_directory(output_path):
    """Create output directory if it doesn't exist"""
    try:
        Path(output_path).mkdir(parents=True, exist_ok=True)
        print(f"{Fore.GREEN}✓{Style.RESET_ALL} Output directory: {output_path}")
        return True
    except PermissionError:
        print(f"{Fore.RED}✗ Error:{Style.RESET_ALL} Permission denied creating directory: {output_path}")
        return False
    except Exception as e:
        print(f"{Fore.RED}✗ Error:{Style.RESET_ALL} Failed to create directory: {e}")
        return False

def download_file(url, config):
    """Download a regular file"""
    try:
        downloader = FileDownloader(config)
        success = downloader.download(url)
        
        if success:
            print(f"{Fore.GREEN}✓ Download completed:{Style.RESET_ALL} {url}")
            return True
        else:
            print(f"{Fore.RED}✗ Download failed:{Style.RESET_ALL} {url}")
            return False
            
    except Exception as e:
        print(f"{Fore.RED}✗ Error downloading {url}:{Style.RESET_ALL} {e}")
        return False

def download_youtube_content(url, config):
    """Download YouTube video or playlist"""
    try:
        yt_downloader = YouTubeDownloader(config)
        
        if config.playlist or 'playlist' in url:
            print(f"{Fore.CYAN}📺 Downloading YouTube playlist...{Style.RESET_ALL}")
            success = yt_downloader.download_playlist(url)
        else:
            print(f"{Fore.CYAN}📺 Downloading YouTube video...{Style.RESET_ALL}")
            success = yt_downloader.download_video(url)
        
        if success:
            print(f"{Fore.GREEN}✓ YouTube download completed:{Style.RESET_ALL} {url}")
            return True
        else:
            print(f"{Fore.RED}✗ YouTube download failed:{Style.RESET_ALL} {url}")
            return False
            
    except Exception as e:
        print(f"{Fore.RED}✗ Error downloading YouTube content:{Style.RESET_ALL} {e}")
        return False

def main():
    """Main application entry point"""
    print_banner()
    
    # Parse command-line arguments
    args = parse_arguments()
    
    # Setup logging
    setup_logging(args.verbose)
    
    # Create configuration
    config = Config(
        output_dir=args.output_path,
        max_threads=args.threads,
        resume_downloads=args.resume,
        youtube_quality=args.quality,
        audio_only=args.audio_only,
        playlist=args.playlist or 'playlist' in args.url.lower(),
        verbose=args.verbose,
        max_retries=args.max_retries
    )
    
    # Create output directory
    if not create_output_directory(config.output_dir):
        sys.exit(1)
    
    # Validate URL
    if not validate_url(args.url):
        print(f"{Fore.RED}✗ Invalid URL:{Style.RESET_ALL} {args.url}")
        sys.exit(1)
    
    print(f"{Fore.GREEN}✓{Style.RESET_ALL} Valid URL: {args.url}")
    
    # Start download
    print(f"\n{Fore.CYAN}🚀 Starting download with {config.max_threads} threads...{Style.RESET_ALL}\n")
    
    print(f"{Fore.YELLOW}⏳ Processing:{Style.RESET_ALL} {args.url}")
    
    if is_youtube_url(args.url):
        success = download_youtube_content(args.url, config)
    else:
        success = download_file(args.url, config)
    
    if success:
        print(f"\n{Fore.GREEN}🎉 Download completed successfully!{Style.RESET_ALL}")
        print(f"  {Fore.YELLOW}📁 Location:{Style.RESET_ALL} {config.output_dir}")
    else:
        print(f"\n{Fore.RED}✗ Download failed!{Style.RESET_ALL}")
        sys.exit(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}⚠️  Download interrupted by user{Style.RESET_ALL}")
        sys.exit(130)
    except Exception as e:
        print(f"\n{Fore.RED}💥 Unexpected error:{Style.RESET_ALL} {e}")
        sys.exit(1)
