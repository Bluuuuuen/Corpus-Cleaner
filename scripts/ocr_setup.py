"""Explicit, local installation of the English Tesseract model."""
import hashlib
import os
from pathlib import Path
import urllib.request
import sys
import time

MODEL = Path(__file__).resolve().parents[1]/'tessdata'/'eng.traineddata'
URL = 'https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata'
SHA = '7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2'


def configure():
    if MODEL.exists() and not os.environ.get('TESSDATA_PREFIX'):
        os.environ['TESSDATA_PREFIX'] = str(MODEL.parent)


def install():
    if MODEL.exists():
        data = MODEL.read_bytes()
    else:
        for attempt in range(3):
            try:
                with urllib.request.urlopen(URL,timeout=30) as response:
                    data = response.read(8*1024*1024)
                break
            except OSError:
                if attempt==2:
                    raise
                time.sleep(2**attempt)
    if hashlib.sha256(data).hexdigest()!=SHA:
        raise ValueError('英文模型校验失败，未安装或覆盖文件')
    MODEL.parent.mkdir(exist_ok=True)
    if not MODEL.exists():
        with MODEL.open('xb') as f:
            f.write(data)
    print('英文 OCR 模型校验通过',MODEL)
    if os.getenv('TESSDATA_PREFIX'):
        print('已设置的 TESSDATA_PREFIX 优先，请确认其中包含所需语言包。')


if __name__=='__main__':
    try:
        install()
    except (ValueError,OSError) as exc:
        sys.exit(f'OCR 安装失败，请检查网络或手动设置 TESSDATA_PREFIX。{exc}')
