"""Hold problematic legacy stock; allow only exact replacement files requested for the queue."""
import hashlib
import re
from pathlib import Path

# Replacement videos prepared after the older batch was reported faulty.
# Identification and digest are both mandatory: never trust a filename alone.
REPLACEMENTS = {
    'video_192.mp4': ('1Szuy7f0NTAfrgY-9cC56haD6JiKESvU1', '798328e2fc916b4247ca1e1ca8c2983b0bd42b1534a2771b7c2f613709412736'),
    'video_193.mp4': ('1wVJxeFt_ibIHgouATbnprUJgxqAF1EqO', '7819fa722a9bdd210e40cf35414d8d6a84de5cec3f3ac53f3eac0c1b4f8daa0d'),
    'video_217.mp4': ('10IB-49bcOjXudIJAZ92KjB8wI2hS85pm', 'b5147b0eca06c7b383e6e65080e3ca91c99ad653927d7056ea3463d9085792a6'),
    'video_218.mp4': ('1Nn0OaQYFoXwxXqjRx-bN49x3Qbsqlb5G', '5e86f749e768d9a8b4064a340b67655ea47824f567ab7d43daa9d19da414d39c'),
    'video_219.mp4': ('11mwynMJDNHubtVvWhZ9KDWpdhdHARsr5', '2c1036b27ebc213409d6b116420b1a0b26362ac1936e12724acedd555aa9d2de'),
    'video_220.mp4': ('1eixPzVYwoZJSsw2vNSkqmn4aKmczZnj3', '45ea53279e84c93dbe31a7f61034de2a9957a73def8b6ff0bd72393bedfd6a6c'),
    'video_221.mp4': ('1IatdtuDi3VTKM0I0OJWXZImnA4nOq0TA', '3338ceb49cfae18df23ce8b2fb4324564c41b13a07808c12213c34875162ed98'),
}

def held_names():
    # Owner approved 192/193 despite visual defects. Do not jump past the missing
    # 194–196 files to newer videos without resolving the original sequence.
    return {f'video_{n}.mp4' for n in range(194, 222)}

def require_quality_cleared(name, file_id=''):
    name=str(name).casefold()
    match=re.fullmatch(r'video_(\d+)\.mp4', name)
    if not match or int(match.group(1)) < 192:
        return
    entry=REPLACEMENTS.get(name)
    if not entry or file_id != entry[0]:
        raise RuntimeError('Video kalite kontrolünde bekliyor veya Drive dosyası değişmiş; yayın durduruldu')

def verify_replacement_bytes(name, file_id, path):
    require_quality_cleared(name, file_id)
    entry=REPLACEMENTS.get(str(name).casefold())
    if entry and hashlib.sha256(Path(path).read_bytes()).hexdigest() != entry[1]:
        raise RuntimeError('Video SHA256 uyuşmazlığı; yayın durduruldu')
