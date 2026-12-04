import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dispatch
import install


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.source = self.home / 'source'
        self.source.mkdir()
        package = Path(install.__file__).parent
        for name in ('dispatch.py', 'README.md', 'config.example.json', 'CHANGELOG.md', 'SKILL.md'):
            shutil.copy2(package / name, self.source / name)
        self.config = self.home / '.config/herdr-dispatch/config.json'
        self.current = self.home / '.local/share/herdr-dispatch'
        self.state = self.home / '.local/state/herdr-dispatch'
        for change in (patch.object(Path, 'home', return_value=self.home), patch.object(install, '__file__', str(self.source/'install.py')), patch.multiple(dispatch, HOME=self.home, CONFIG=self.config, STATE=self.state), patch.dict(os.environ, OPENCLAW_SKILLS_DIR=str(self.home / 'skills'))):
            change.start()
            self.addCleanup(change.stop)
        self.addCleanup(os.umask, os.umask(0o077))

    def test_install_upgrade_and_rollback(self):
        install.install()
        first = self.current.resolve()
        cli = self.home / '.local/bin/herdr-dispatch'
        self.assertTrue(os.access(cli, os.X_OK))
        skill = self.home / 'skills/herdr-dispatch/SKILL.md'
        original = skill.read_bytes()
        config = self.config.read_bytes() + b' '
        self.config.write_bytes(config)
        connection = dispatch.db()
        with connection:
            connection.execute("INSERT INTO jobs VALUES ('keep','{}')")
        connection.close()
        install.install()
        self.assertEqual(self.current.resolve(), first)
        (self.source / 'SKILL.md').write_bytes(original + b'updated')
        install.install()
        self.assertNotEqual(self.current.resolve(), first)
        self.assertEqual(skill.read_bytes(), original + b'updated')
        (self.source / 'SKILL.md').write_bytes(original)
        install.install()
        self.assertEqual(self.current.resolve(), first)
        self.assertEqual(skill.read_bytes(), original)
        self.assertEqual(self.config.read_bytes(), config)
        connection = sqlite3.connect(self.state / 'tasks.sqlite3')
        self.addCleanup(connection.close)
        self.assertEqual(connection.execute('SELECT id FROM jobs').fetchone(), ('keep',))

    def test_preserves_unmanaged_install(self):
        self.current.mkdir(parents=True)
        with self.assertRaises(SystemExit):
            install.install()
        self.assertTrue(self.current.is_dir())
        self.assertFalse(self.config.exists())
