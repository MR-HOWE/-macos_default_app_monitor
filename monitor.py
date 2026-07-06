import os
import time
import plistlib
import logging
import subprocess
from watchdog.observers.polling import PollingObserver as Observer
from watchdog.events import FileSystemEventHandler

# Paths
HOME = os.path.expanduser("~")
PLIST_DIR = os.path.join(HOME, "Library", "Preferences", "com.apple.LaunchServices")
PLIST_FILE = "com.apple.LaunchServices.secure.plist"
PLIST_PATH = os.path.join(PLIST_DIR, PLIST_FILE)
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "changes.log")
TERMINAL_NOTIFIER = "/opt/homebrew/bin/terminal-notifier"

# Configure logging
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format='%(asctime)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

def read_ls_handlers():
    """Reads the plist and returns the LSHandlers list."""
    if not os.path.exists(PLIST_PATH):
        return []
    try:
        with open(PLIST_PATH, 'rb') as f:
            plist = plistlib.load(f)
            return plist.get('LSHandlers', [])
    except Exception as e:
        logging.error(f"Error reading plist: {e}")
        return []

def parse_handler(h):
    target = h.get('LSHandlerContentType') or h.get('LSHandlerURLScheme') or "Unknown"
    short_target = target.replace('public.', '').replace('com.apple.', '')
    
    app = h.get('LSHandlerRoleAll') or h.get('LSHandlerRoleViewer') or h.get('LSHandlerRoleEditor') or "Unknown"
    short_app = app.split('.')[-1] if '.' in app else app
    
    return target, short_target, app, short_app

def compare_handlers(old_handlers, new_handlers):
    old_strs = {str(h): h for h in old_handlers}
    new_strs = {str(h): h for h in new_handlers}
    
    removed = [h for s, h in old_strs.items() if s not in new_strs]
    added = [h for s, h in new_strs.items() if s not in old_strs]
    
    changes = []
    short_summaries = []
    
    removed_map = {}
    for h in removed:
        tgt, stgt, app, sapp = parse_handler(h)
        removed_map[tgt] = (stgt, app, sapp, h)
        
    added_map = {}
    for h in added:
        tgt, stgt, app, sapp = parse_handler(h)
        added_map[tgt] = (stgt, app, sapp, h)
        
    all_targets = set(removed_map.keys()) | set(added_map.keys())
    
    for tgt in all_targets:
        if tgt in removed_map and tgt in added_map:
            stgt, old_app, old_sapp, _ = removed_map[tgt]
            _, new_app, new_sapp, _ = added_map[tgt]
            changes.append(f"CHANGED: {tgt} | {old_app} -> {new_app}")
            short_summaries.append(f"{stgt}: {old_sapp} ➔ {new_sapp}")
        elif tgt in added_map:
            stgt, app, sapp, _ = added_map[tgt]
            changes.append(f"ADDED: {tgt} -> {app}")
            short_summaries.append(f"{stgt} ➔ {sapp}")
        elif tgt in removed_map:
            stgt, app, sapp, _ = removed_map[tgt]
            changes.append(f"REMOVED: {tgt} -> {app}")
            short_summaries.append(f"{stgt}: {sapp} ➔ ∅")
            
    return changes, short_summaries

class PlistHandler(FileSystemEventHandler):
    def __init__(self):
        super().__init__()
        self.current_handlers = read_ls_handlers()
        self.last_check = 0
        logging.info(f"Started monitoring. Baseline has {len(self.current_handlers)} handlers.")
        
    def on_any_event(self, event):
        src_match = hasattr(event, 'src_path') and os.path.basename(event.src_path).lower() == PLIST_FILE.lower()
        dest_match = hasattr(event, 'dest_path') and os.path.basename(event.dest_path).lower() == PLIST_FILE.lower()
        
        if src_match or dest_match:
            now = time.time()
            # Debounce events
            if now - self.last_check > 2:
                self.last_check = now
                # Wait a short moment to ensure the file is fully written by macOS
                time.sleep(0.5)
                self.check_changes()

    def check_changes(self):
        new_handlers = read_ls_handlers()
        changes, short_summaries = compare_handlers(self.current_handlers, new_handlers)
        
        if changes:
            change_str = "\n".join(changes)
            logging.info(f"Changes detected:\n{change_str}")
            
            # Send notification
            if len(short_summaries) <= 3:
                summary = "\n".join(short_summaries)
            else:
                summary = "\n".join(short_summaries[:2]) + f"\n...及其他 {len(short_summaries)-2} 项变动"
                
            cmd = [
                TERMINAL_NOTIFIER,
                "-title", "默认应用发生更改",
                "-subtitle", f"共 {len(changes)} 项变动",
                "-message", summary,
                "-sound", "default",
                "-open", f"file://{LOG_FILE}"
            ]
            try:
                subprocess.run(cmd, check=False)
            except Exception as e:
                logging.error(f"Failed to send notification: {e}")
                
            self.current_handlers = new_handlers

if __name__ == "__main__":
    event_handler = PlistHandler()
    observer = Observer()
    observer.schedule(event_handler, PLIST_DIR, recursive=False)
    observer.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
