"""Remove paper from reviewed illustrations in the reader, preserving source bytes."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

# These files already have an alpha channel. Only screen contrast needs adapting.
NATIVE = {'transparent': '', 'white-ink': 'invert(1) '}


def load_ink_profiles(registry: Path, output: Path) -> dict:
    """Match exact published bytes, including copies pinned for older translations."""
    profiles = json.loads(registry.read_text(encoding='utf-8'))
    if not isinstance(profiles, dict):
        raise ValueError('Invalid ink registry')
    verified, seen = {}, set()
    for name, profile in profiles.items():
        if (not re.fullmatch(r'[a-z][a-z0-9-]*', name) or not isinstance(profile, dict)
                or not isinstance(profile.get('images'), dict)):
            raise ValueError(f'Invalid ink profile: {name}')
        if name in NATIVE:
            if set(profile) != {'images'}:
                raise ValueError('Transparent ink already has an alpha channel')
        elif (set(profile) != {'paper', 'ink', 'images'}
              or any(type(profile[key]) is not int or not 0 <= profile[key] <= 255 for key in ('ink', 'paper'))
              or profile['ink'] == profile['paper']):
            raise ValueError(f'Invalid ink levels: {name}')
        for filename, digest in profile['images'].items():
            if (not re.fullmatch(r'[0-9a-f-]{36}-[0-9]+\.(?:png|jpe?g)', filename)
                    or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                    or (filename, digest) in seen):
                raise ValueError(f'Invalid or repeated ink image: {filename}')
            seen.add((filename, digest))
            for relative in (filename, f'retained/{digest}/{filename}'):
                src = '/images/articles/' + relative
                path = output / src.lstrip('/')
                if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
                    verified[src] = (name, profile)
    return verified


def _filter(name, profile):
    # The last row maps sRGB luminance to coverage. Paper becomes transparent,
    # ink becomes opaque, and intermediate tones retain smooth stroke edges.
    # The offset multiplies source alpha so transparent space outside an
    # object-fit image never turns into a frame. Reverse levels for white ink.
    paper, ink = profile['paper'], profile['ink']
    scale = 255 / (ink - paper)
    # The pale cyan illustration and its beige paper separate in the red channel.
    weights = (1, 0, 0) if name == 'cyan' else (.2126, .7152, .0722)
    alpha = ' '.join(f'{weight * scale:.6f}' for weight in weights)
    rgb = '1 0 0 0 0  0 1 0 0 0  0 0 1 0 0' if name in {'colour', 'cyan'} else '0 0 0 0 0 ' * 3
    return (f'<filter id="article-ink-{name}" color-interpolation-filters="sRGB">'
            f'<feColorMatrix type="matrix" values="{rgb} {alpha} {-paper / (ink - paper):.6f} 0"/>'
            '</filter>')


def ink_markup(images, verified):
    """Emit only the filters used on this page, outside the archival article."""
    selectors, filters = defaultdict(list), {}
    for image in images:
        src = image.get('public_path') or image.get('src')
        if src not in verified:
            continue
        name, profile = verified[src]
        selectors[name].append(f'.prose img[src="{src}"]')
        if name not in NATIVE and name not in filters:
            filters[name] = _filter(name, profile)
    if not selectors:
        return '', ''
    rules = []
    for name, group in selectors.items():
        effect = NATIVE.get(name, f'url(#article-ink-{name}) ')
        rules.append(f'{",".join(group)}{{filter:{effect}var(--article-ink-theme,opacity(1))}}')
    definitions = ''
    if filters:
        definitions = ('<svg aria-hidden="true" width="0" height="0" style="position:absolute">'
                       f'<defs>{"".join(filters.values())}</defs></svg>')
    return '<style>' + ''.join(rules) + '</style>', definitions
