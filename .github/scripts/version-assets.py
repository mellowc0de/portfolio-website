"""Generate content-versioned CSS/JS references, or verify them with --check.

Run from any directory. Uses only the Python standard library; no credentials.
Keep older assets so cached HTML continues to resolve its referenced files.
"""

import argparse
import hashlib
from pathlib import Path
import re
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    page_path = root / 'index.html'
    original_page = page_path.read_text(encoding='utf-8-sig')
    page = original_page
    errors = []

    for filename, attribute in [('style.css', 'href'), ('script.js', 'src')]:
        source = root / filename
        # Universal-newline reads produce identical versions on Windows and Linux.
        content = source.read_text(encoding='utf-8-sig')
        digest = hashlib.sha256(content.encode('utf-8')).hexdigest()[:12]
        asset = Path('assets') / f'{source.stem}.{digest}{source.suffix}'
        pattern = rf'({attribute}="\./)(?:assets/)?{source.stem}(?:\.[a-f0-9]{{12}})?{re.escape(source.suffix)}(")'
        page, count = re.subn(pattern, lambda match: f'{attribute}="./{asset.as_posix()}"', page)
        if count != 1:
            errors.append(f'Expected exactly one {filename} reference, found {count}.')
        destination = root / asset
        if args.check:
            if not destination.is_file() or destination.read_text(encoding='utf-8') != content:
                errors.append(f'Missing or stale asset: {asset.as_posix()}')
        elif not errors:
            destination.parent.mkdir(exist_ok=True)
            destination.write_text(content, encoding='utf-8', newline='\n')

    if args.check and page != original_page:
        errors.append('index.html does not reference the current asset versions.')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        print('Run: python .github/scripts/version-assets.py', file=sys.stderr)
        return 1
    if not args.check:
        page_path.write_text(page, encoding='utf-8', newline='\n')
    print('Versioned CSS and JavaScript are current.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
