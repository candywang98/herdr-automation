"""Install a tested release for the current user."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

import dispatch


def install():
    os.umask(0o077)
    source = Path(__file__).resolve().parent
    home = Path.home()
    current = home / '.local/share/herdr-dispatch'
    releases = current.with_name('herdr-dispatch-releases')
    releases.mkdir(parents=True, exist_ok=True)
    with (releases / '.install.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.lexists(current) and (not current.is_symlink() or current.readlink().parent != releases):
            raise SystemExit(f'Existing unmanaged installation at {current}. See README section 10.')
        cfg = dispatch.conf()
        db_path = dispatch.STATE / 'tasks.sqlite3'
        if db_path.exists():
            connection = sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True)
            try:
                if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='outbox'").fetchone():
                    raise SystemExit('Existing v1 database. Archive v1 and use a new v2 state directory.')
            finally:
                connection.close()
        skills = Path(os.environ.get('OPENCLAW_SKILLS_DIR', cfg['skills_root'])).expanduser().resolve()
        if dispatch.CONFIG.exists() and skills != Path(cfg['skills_root']).expanduser().resolve():
            raise SystemExit('OPENCLAW_SKILLS_DIR differs from skills_root in the existing configuration.')
        links = {home / '.local/bin/herdr-dispatch': current / 'dispatch.py', skills / 'herdr-dispatch': current / 'skill'}
        for path, target in links.items():
            if os.path.lexists(path) and (not path.is_symlink() or path.readlink() != target):
                raise SystemExit(f'Existing unmanaged entry at {path}. See README section 10.')
        files = [Path(name) for name in ('dispatch.py', 'README.md', 'config.example.json', 'CHANGELOG.md', 'SKILL.md')]
        for pattern in ('examples/*.example.json', 'examples/batch.json', 'examples/checks.json', 'examples/daily-example.sh', 'examples/verify_csv.py', 'systemd/*.service.example'):
            files.extend(path.relative_to(source) for path in sorted(source.glob(pattern)))
        digest = hashlib.sha256()
        with TemporaryDirectory(dir=releases) as temp:
            stage = Path(temp) / 'release'
            stage.mkdir()
            for relative in files:
                dest = stage / ('skill/SKILL.md' if relative == Path('SKILL.md') else relative)
                dest.parent.mkdir(exist_ok=True)
                shutil.copy2(source / relative, dest)
                digest.update(os.fsencode(relative) + bytes([0]) + hashlib.sha256(dest.read_bytes()).digest() + bytes([bool(dest.stat().st_mode & 0o111)]))
            release = releases / digest.hexdigest()
            if not release.exists():
                stage.rename(release)
            if not dispatch.CONFIG.exists():
                config = json.loads((release / 'config.example.json').read_text())
                config['skills_root'] = str(skills)
                dispatch.CONFIG.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=dispatch.CONFIG.parent) as config_temp:
                    initial = Path(config_temp) / 'config.json'
                    initial.write_text(json.dumps(config, indent=2) + chr(10))
                    os.link(initial, dispatch.CONFIG)
            for path, target in links.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.is_symlink():
                    path.symlink_to(target)
            pointer = Path(temp) / 'current'
            pointer.symlink_to(release)
            pointer.replace(current)
        print(f'Installed Herdr Automation {dispatch.VERSION} at {current}.')


if __name__ == '__main__':
    install()
