"""
Progress tracking and display for downloads
"""

import time
import threading
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path
import sys
import colorama
from colorama import Fore, Style
from rich.console import Console
from rich.progress import Progress, BarColumn, TextColumn, TimeElapsedColumn, TimeRemainingColumn, FileSizeColumn, TransferSpeedColumn

# Initialize colorama for Windows terminal support
colorama.init(autoreset=True)

from utils import format_bytes, format_speed, format_time, create_progress_bar, get_terminal_width, clear_current_line

@dataclass
class DownloadStats:
    """Download statistics tracking"""
    total_size: int = 0
    downloaded: int = 0
    start_time: float = field(default_factory=time.time)
    last_update: float = field(default_factory=time.time)
    speed: float = 0.0
    eta: float = 0.0
    
    @property
    def progress(self) -> float:
        """Calculate download progress as percentage"""
        if self.total_size <= 0:
            return 0.0
        return min(1.0, self.downloaded / self.total_size)
    
    @property
    def elapsed_time(self) -> float:
        """Calculate elapsed time"""
        return time.time() - self.start_time
    
    def update_speed(self, new_downloaded: int):
        """Update download speed calculation"""
        current_time = time.time()
        time_diff = current_time - self.last_update
        
        if time_diff > 0:
            bytes_diff = new_downloaded - self.downloaded
            self.speed = bytes_diff / time_diff
            
            # Calculate ETA
            if self.speed > 0 and self.total_size > 0:
                remaining_bytes = self.total_size - new_downloaded
                self.eta = remaining_bytes / self.speed
            else:
                self.eta = 0
        
        self.downloaded = new_downloaded
        self.last_update = current_time

class ProgressTracker:
    """Progress tracking for downloads"""
    
    def __init__(self, config):
        self.config = config
        self.stats = DownloadStats()
        self.lock = threading.Lock()
        self.console = Console()
        self._stop_event = threading.Event()
        self._display_thread = None
        self.filename = ""
        
    def start(self, filename: str, total_size: int = 0):
        """Start progress tracking"""
        with self.lock:
            self.filename = filename
            self.stats = DownloadStats(total_size=total_size)
            self._stop_event.clear()
        
        # Start display thread for console progress
        if not self.config.verbose:
            self._display_thread = threading.Thread(target=self._display_progress, daemon=True)
            self._display_thread.start()
    
    def update(self, downloaded: int):
        """Update download progress"""
        with self.lock:
            self.stats.update_speed(downloaded)
    
    def stop(self):
        """Stop progress tracking"""
        self._stop_event.set()
        
        if self._display_thread and self._display_thread.is_alive():
            self._display_thread.join(timeout=1.0)
        
        # Print final progress
        self._print_final_progress()
    
    def _display_progress(self):
        """Display progress in console (runs in separate thread)"""
        while not self._stop_event.wait(self.config.update_interval):
            with self.lock:
                self._print_progress()
    
    def _print_progress(self):
        """Print current progress to console"""
        try:
            # Get terminal width for proper sizing
            terminal_width = get_terminal_width()
            
            if self.stats.total_size <= 0:
                # Indeterminate progress
                status_line = (f"{Fore.YELLOW}⏳{Style.RESET_ALL} {self.filename}: "
                              f"{format_bytes(self.stats.downloaded)} "
                              f"@ {format_speed(self.stats.speed)}")
            else:
                # Determinate progress with progress bar
                progress_percent = self.stats.progress * 100
                
                # Calculate available space for progress bar
                # Account for emojis, filename, percentage, speeds, etc.
                fixed_text_length = len(self.filename) + 50  # Rough estimate for fixed text
                available_width = max(20, terminal_width - fixed_text_length)
                progress_bar = create_progress_bar(self.stats.progress, min(40, available_width))
                
                status_line = (
                    f"{Fore.GREEN}📥{Style.RESET_ALL} {self.filename}: "
                    f"{progress_bar} {progress_percent:5.1f}% "
                    f"({format_bytes(self.stats.downloaded)}/{format_bytes(self.stats.total_size)}) "
                    f"@ {format_speed(self.stats.speed)}"
                )
                
                if self.stats.eta > 0:
                    status_line += f" ETA: {format_time(self.stats.eta)}"
            
            # Clear line and print status (proper terminal control)
            clear_current_line()
            print(status_line, end='', flush=True)
        except (UnicodeEncodeError, Exception) as e:
            # Fallback for encoding issues
            try:
                # Simple ASCII fallback
                simple_line = f"\rDownloading {self.filename}: {self.stats.progress*100:.1f}% @ {format_speed(self.stats.speed)}"
                print(simple_line, end='', flush=True)
            except Exception:
                pass  # Silently fail if even ASCII doesn't work
    
    def _print_final_progress(self):
        """Print final progress summary"""
        # Clear the current progress line first
        clear_current_line()
        
        if self.stats.downloaded > 0:
            avg_speed = self.stats.downloaded / max(self.stats.elapsed_time, 0.001)
            
            print(f"{Fore.GREEN}✓ Completed:{Style.RESET_ALL} {self.filename}")
            print(f"  {Fore.CYAN}Size:{Style.RESET_ALL} {format_bytes(self.stats.downloaded)}")
            print(f"  {Fore.CYAN}Time:{Style.RESET_ALL} {format_time(self.stats.elapsed_time)}")
            print(f"  {Fore.CYAN}Avg Speed:{Style.RESET_ALL} {format_speed(avg_speed)}")
        else:
            print()  # Just add a newline if no data

class RichProgressTracker:
    """Enhanced progress tracking using Rich library"""
    
    def __init__(self, config):
        self.config = config
        self.progress = None
        self.task_id = None
        self.console = Console()
        self.lock = threading.Lock()
    
    def start(self, filename: str, total_size: int = 0):
        """Start Rich progress display"""
        if self.config.verbose:
            return  # Don't show rich progress in verbose mode
        
        with self.lock:
            # Stop any existing progress
            if self.progress:
                self.progress.stop()
            
            # Create console with Windows-friendly settings
            console = Console(
                force_terminal=True,
                width=min(get_terminal_width(), 120),
                legacy_windows=sys.platform.startswith('win')
            )
            
            self.progress = Progress(
                TextColumn("[bold blue]{task.description}", style="bold blue"),
                BarColumn(bar_width=None, complete_style="green", finished_style="green"),
                TextColumn("[progress.percentage]{task.percentage:>3.1f}%"),
                "•",
                FileSizeColumn(),
                "•", 
                TransferSpeedColumn(),
                "•",
                TimeRemainingColumn(),
                console=console,
                transient=False
            )
            
            self.progress.start()
            
            # Truncate long filenames for better display
            display_name = filename[:45] + "..." if len(filename) > 45 else filename
            description = f"📥 {display_name}"
            
            # Fallback for emoji issues on some Windows terminals
            try:
                description.encode(sys.stdout.encoding or 'utf-8')
            except (UnicodeEncodeError, AttributeError):
                description = f"DL {display_name}"
            
            if total_size > 0:
                self.task_id = self.progress.add_task(description, total=total_size)
            else:
                self.task_id = self.progress.add_task(description, total=None)
    
    def update(self, downloaded: int):
        """Update Rich progress"""
        with self.lock:
            if self.progress and self.task_id is not None:
                self.progress.update(self.task_id, completed=downloaded)
    
    def stop(self):
        """Stop Rich progress display"""
        with self.lock:
            if self.progress:
                self.progress.stop()
                self.progress = None
                self.task_id = None

class MultiDownloadProgress:
    """Progress tracking for multiple concurrent downloads"""
    
    def __init__(self, config):
        self.config = config
        self.downloads = {}
        self.lock = threading.Lock()
        self.console = Console()
        
    def add_download(self, download_id: str, filename: str, total_size: int = 0):
        """Add a new download to track"""
        with self.lock:
            if self.config.verbose:
                tracker = ProgressTracker(self.config)
            else:
                tracker = RichProgressTracker(self.config)
            
            tracker.start(filename, total_size)
            self.downloads[download_id] = tracker
    
    def update_download(self, download_id: str, downloaded: int):
        """Update progress for a specific download"""
        with self.lock:
            if download_id in self.downloads:
                self.downloads[download_id].update(downloaded)
    
    def complete_download(self, download_id: str):
        """Mark download as complete"""
        with self.lock:
            if download_id in self.downloads:
                self.downloads[download_id].stop()
                del self.downloads[download_id]
    
    def stop_all(self):
        """Stop tracking all downloads"""
        with self.lock:
            for tracker in self.downloads.values():
                tracker.stop()
            self.downloads.clear()

class YouTubeProgressHook:
    """Progress hook for yt-dlp"""
    
    def __init__(self, config):
        self.config = config
        self.current_tracker = None
        self.last_filename = None
        self.lock = threading.Lock()
        
    def __call__(self, d):
        """yt-dlp progress hook callback"""
        with self.lock:
            if d['status'] == 'downloading':
                filename = d.get('filename', 'Unknown')
                
                # Extract just the filename without path for cleaner display
                if filename != 'Unknown':
                    filename = Path(filename).name
                
                # Initialize tracker if needed or filename changed
                if not self.current_tracker or self.last_filename != filename:
                    # Stop previous tracker if exists
                    if self.current_tracker:
                        self.current_tracker.stop()
                    
                    total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
                    
                    if self.config.verbose:
                        self.current_tracker = ProgressTracker(self.config)
                    else:
                        self.current_tracker = RichProgressTracker(self.config)
                    
                    self.current_tracker.start(filename, total_bytes)
                    self.last_filename = filename
                
                # Update progress
                downloaded = d.get('downloaded_bytes', 0)
                self.current_tracker.update(downloaded)
                
            elif d['status'] == 'finished':
                if self.current_tracker:
                    self.current_tracker.stop()
                    self.current_tracker = None
                    self.last_filename = None
                    
            elif d['status'] == 'error':
                if self.current_tracker:
                    self.current_tracker.stop()
                    self.current_tracker = None
                    self.last_filename = None
