import re
from pathlib import Path

path = Path(__file__).resolve().parents[1] / 'static' / 'script.js'
text = path.read_text(encoding='utf-8')
text = re.sub(r'const videoData = \[.*?\];\s*\n', '', text, count=1, flags=re.S)
insert = (
    "// videoData 定义见 video-data.js (VIDEO_DATA)\n"
    "const videoData = typeof VIDEO_DATA !== 'undefined' ? VIDEO_DATA : [];\n\n"
)
marker = '// ============================================\n// 全局变量'
text = text.replace(marker, insert + marker, 1)
path.write_text(text, encoding='utf-8')
print('patched', path)
