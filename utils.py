"""
Utility functions for the Osm Download Manager
"""

import re
import logging
import sys
from urllib.parse import urlparse
from pathlib import Path
import colorama
from colorama import Fore, Style

def setup_logging(verbose=False):
    """Setup logging configuration"""
    level = logging.DEBUG if verbose else logging.INFO
    
    # Create logs directory if it doesn't exist
    Path('logs').mkdir(exist_ok=True)
    
    # Setup file handler
    file_handler = logging.FileHandler('logs/download_manager.log')
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(file_formatter)
    
    # Setup console handler for verbose mode
    if verbose:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_formatter = logging.Formatter(
            f'{Fore.CYAN}[%(levelname)s]{Style.RESET_ALL} %(message)s'
        )
        console_handler.setFormatter(console_formatter)
        
        # Configure root logger
        logging.basicConfig(
            level=level,
            handlers=[file_handler, console_handler]
        )
    else:
        logging.basicConfig(
            level=level,
            handlers=[file_handler]
        )

def is_youtube_url(url):
    """Check if URL is a YouTube URL"""
    youtube_patterns = [
        r'(?:https?://)?(?:www\.)?youtube\.com/',
        r'(?:https?://)?(?:www\.)?youtu\.be/',
        r'(?:https?://)?(?:www\.)?youtube-nocookie\.com/',
        r'(?:https?://)?(?:m\.)?youtube\.com/',
    ]
    
    return any(re.search(pattern, url, re.IGNORECASE) for pattern in youtube_patterns)

def validate_url(url):
    """Validate if URL is properly formatted"""
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except Exception:
        return False

def sanitize_filename(filename):
    """Sanitize filename by removing invalid characters"""
    # Remove invalid characters for file systems
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, '_')
    
    # Remove leading/trailing whitespace and dots
    filename = filename.strip(' .')
    
    # Ensure filename is not empty
    if not filename:
        filename = 'download'
    
    # Limit length to 255 characters (common filesystem limit)
    if len(filename) > 255:
        name, ext = Path(filename).stem, Path(filename).suffix
        max_name_length = 255 - len(ext)
        filename = name[:max_name_length] + ext
    
    return filename

def get_filename_from_url(url):
    """Extract filename from URL"""
    try:
        parsed = urlparse(url)
        filename = Path(parsed.path).name
        
        if not filename or filename == '/':
            # Try to get filename from query parameters
            if parsed.query:
                # Look for common filename parameters
                import urllib.parse
                params = urllib.parse.parse_qs(parsed.query)
                for param in ['filename', 'file', 'name']:
                    if param in params:
                        filename = params[param][0]
                        break
            
            # If still no filename, generate one
            if not filename:
                filename = f"download_{hash(url) % 10000}"
        
        return sanitize_filename(filename)
    
    except Exception:
        return f"download_{hash(url) % 10000}"

def format_bytes(bytes_value):
    """Format bytes into human readable format"""
    if bytes_value == 0:
        return "0 B"
    
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    unit_index = 0
    
    while bytes_value >= 1024 and unit_index < len(units) - 1:
        bytes_value /= 1024
        unit_index += 1
    
    if unit_index == 0:
        return f"{bytes_value} {units[unit_index]}"
    else:
        return f"{bytes_value:.2f} {units[unit_index]}"

def format_speed(bytes_per_second):
    """Format download speed"""
    return f"{format_bytes(bytes_per_second)}/s"

def format_time(seconds):
    """Format time duration"""
    if seconds < 60:
        return f"{seconds:.0f}s"
    elif seconds < 3600:
        minutes = seconds // 60
        secs = seconds % 60
        return f"{minutes:.0f}m {secs:.0f}s"
    else:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        return f"{hours:.0f}h {minutes:.0f}m"

def create_progress_bar(progress, width=50):
    """Create ASCII progress bar with better Windows terminal compatibility"""
    # Ensure width is reasonable
    width = max(10, min(width, 80))
    
    filled = int(width * progress)
    remaining = width - filled
    
    # Use characters that work well in Windows terminals
    filled_char = '█'
    empty_char = '░'
    partial_char = '▓'
    
    # Check if we're on Windows and adjust characters if needed
    import sys
    if sys.platform.startswith('win'):
        # Use simpler characters for better Windows compatibility
        filled_char = '#'
        empty_char = '-'
        partial_char = '='
    
    # Add partial fill character for smoother animation
    partial_progress = (width * progress) - filled
    if partial_progress > 0.3 and remaining > 0:
        bar = filled_char * filled + partial_char + empty_char * (remaining - 1)
    else:
        bar = filled_char * filled + empty_char * remaining
    
    return f"[{bar}]"

def get_terminal_width():
    """Get terminal width for progress bar sizing"""
    try:
        import shutil
        return shutil.get_terminal_size().columns
    except Exception:
        return 80  # Default width

def print_error(message):
    """Print error message with formatting"""
    print(f"{Fore.RED}✗ Error:{Style.RESET_ALL} {message}")

def print_warning(message):
    """Print warning message with formatting"""
    print(f"{Fore.YELLOW}⚠️  Warning:{Style.RESET_ALL} {message}")

def print_success(message):
    """Print success message with formatting"""
    print(f"{Fore.GREEN}✓{Style.RESET_ALL} {message}")

def print_info(message):
    """Print info message with formatting"""
    print(f"{Fore.CYAN}ℹ️{Style.RESET_ALL} {message}")

def clear_current_line():
    """Clear the current line in terminal"""
    terminal_width = get_terminal_width()
    print(f"\r{' ' * terminal_width}\r", end='', flush=True)

def move_cursor_up(lines=1):
    """Move cursor up by specified number of lines"""
    print(f"\033[{lines}A", end='', flush=True)

def clear_lines(lines=1):
    """Clear specified number of lines"""
    for _ in range(lines):
        clear_current_line()
        if _ < lines - 1:
            print()  # Move to next line
    # Move cursor back up
    if lines > 1:
        move_cursor_up(lines - 1)
