"""Hold the user-reported faulty range until individually reviewed and repaired."""
import re

def require_quality_cleared(name):
    match = re.fullmatch(r"video_(\d+)\.mp4", str(name), re.IGNORECASE)
    if match and int(match.group(1)) >= 192:
        raise RuntimeError("192 ve sonrası video kalite kontrolünden geçmedi; yayın güvenle durduruldu")
