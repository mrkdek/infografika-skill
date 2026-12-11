#!/usr/bin/env python3
"""Download six public design references into the Arena workspace.

Only public reference files are requested; no photos, user input, credentials or
workspace information are sent. Existing differing files are never overwritten.
"""
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen
import sys

BASE = "https://raw.githubusercontent.com/mrkdek/infografika-skill/main/references/"
DEST = Path('/home/user/infografika-skill/references')
HASHES = {'image-2.png': '4883d4e498ded854119d4e9d152d0d2b70e7683f0d9551faa8bb975b85c79dd5', 'image-3.png': 'ca3afd607ad169ade4bf7979bcb42e8c62b9d5b84d7d2740e5f07b49b030705c', 'image-4.png': '0e3ea2cf664b8b2a4a52e507c399f3a154c00e7abd805a63508b31e48f555c0b', 'image-5.png': '935f7278393dda94a5992bd4baa7613dbc08537add0749c4e6c1b5eb7adc3715', 'image-6.png': '11468a69b39e8b9e889885238628edf4a5f755697b416ea8613f4714a57024bf', 'image-7.png': 'a6e6f496b5a670b2157aa7a17469676c9771850f30a46b43f38d480ecbe81089'}
PNG = b'\x89PNG\r\n\x1a\n'
MAX_BYTES = 10 * 1024 * 1024

def main():
    DEST.mkdir(parents=True, exist_ok=True)
    for name, expected in HASHES.items():
        target = DEST / name
        if target.exists():
            if sha256(target.read_bytes()).hexdigest() != expected:
                raise RuntimeError(f'Файл {target} отличается; он не перезаписан. Проверьте референс и обновите контрольные суммы.')
            print(f'OK (уже есть): {target}')
            continue
        request = Request(BASE + name, headers={'User-Agent': 'Arena-reference-downloader/1.0'})
        with urlopen(request, timeout=30) as response:
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or not data.startswith(PNG) or sha256(data).hexdigest() != expected:
            raise RuntimeError(f'{name}: файл не прошёл проверку PNG / SHA-256. Возможно, референс изменился; проверьте и обновите скрипт.')
        target.write_bytes(data)
        print(f'OK (загружен): {target}')
    print('Готово: 6 референсов.')

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'ОШИБКА: {exc}', file=sys.stderr)
        sys.exit(1)
