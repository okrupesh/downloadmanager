"""
Configuration management for the Osm Download Manager
"""

import os
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Config:
    """Configuration class for Osm Download Manager"""
    
    # Basic settings
    output_dir: str = "downloads/"
    max_threads: int = 4
    resume_downloads: bool = False
    verbose: bool = False
    max_retries: int = 3
    
    # YouTube specific settings - single stream to avoid ffmpeg requirement
    youtube_quality: str = "best[ext=mp4]/best[height>=720]/best"
    audio_only: bool = False
    playlist: bool = False
    
    # Network settings
    chunk_size: int = 8192  # 8KB chunks
    timeout: int = 30  # 30 seconds timeout
    user_agent: str = "OsmDownloadManager/1.0"
    
    # Progress settings
    progress_bar_width: int = 50
    update_interval: float = 0.25  # Progress update interval in seconds - slower for better performance
    
    def __post_init__(self):
        """Post-initialization setup"""
        # Ensure output directory ends with slash
        if not self.output_dir.endswith('/'):
            self.output_dir += '/'
        
        # Create absolute path
        self.output_dir = str(Path(self.output_dir).resolve())
        
        # Validate thread count
        if self.max_threads < 1:
            self.max_threads = 1
        elif self.max_threads > 16:
            self.max_threads = 16
        
        # Validate chunk size
        if self.chunk_size < 1024:
            self.chunk_size = 1024
        elif self.chunk_size > 1024 * 1024:  # 1MB max
            self.chunk_size = 1024 * 1024
    
    @property
    def headers(self):
        """Get HTTP headers for requests"""
        return {
            'User-Agent': self.user_agent,
            'Accept': '*/*',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive'
        }
    
    @property
    def youtube_opts(self):
        """Get yt-dlp options"""
        opts = {
            'outtmpl': os.path.join(self.output_dir, '%(title)s.%(ext)s'),
            'format': self.youtube_quality,
            'noplaylist': not self.playlist,
            'extractaudio': self.audio_only,
            'audioformat': 'mp3' if self.audio_only else None,
            'audioquality': '192' if self.audio_only else None,
            'writeinfojson': False,
            'writesubtitles': False,
            'writeautomaticsub': False,
            'writethumbnail': False,
            'writeautomaticsub': False,
            'writesubtitles': False,
            'ignoreerrors': True,
            'no_warnings': not self.verbose,
            'quiet': not self.verbose,
            'keepvideo': False,  # Remove intermediate files
            'embedsubtitles': False,
            'embed_subs': False,
            'writeinfojson': False,
            'writedescription': False,
            'writeannotations': False,
        }
        
        # Add format selector for audio only - avoid ffmpeg conversion
        if self.audio_only:
            opts['format'] = 'bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best'
            opts['extractaudio'] = False  # Don't extract, just download audio stream
            opts['audioformat'] = None    # Don't convert format
        
        return opts
