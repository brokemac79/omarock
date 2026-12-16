import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import omarock as app
from roborock.data.containers import UserData, RRiot, Reference


class CoreTests(IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.enterContext(patch.object(Path, 'home', return_value=home))
        self.enterContext(patch.object(app, 'CONFIG', home))
        self.path = home / '.roborock'
        self.user = UserData(RRiot('account', 's', 'h', 'k', Reference()))
        app.store_session(self.user, 'test@example.org')

    async def test_shared_format(self):
        record = json.loads(self.path.read_text())
        self.assertEqual(record['userData'], self.user.as_dict())
        record['other'] = 'preserve'
        app.write_session_file(self.path, record)
        cache = app.SessionCache(self.path)
        data = await cache.get()
        data.home_map_content_base64[1] = 'YWJj'
        await cache.set(data)
        await cache.set(data)
        restored = app.SessionCache(self.path)
        self.assertEqual((await restored.get()).home_map_content_base64[1], 'YWJj')
        self.assertEqual(restored.record['other'], 'preserve')
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    async def test_changed_login(self):
        cache = app.SessionCache(self.path)
        app.store_session(self.user, 'other@example.org')
        with self.assertRaises(ValueError):
            await cache.set(await cache.get())
        self.assertEqual(app.SessionCache(self.path).email, 'other@example.org')

    async def test_selected_device_and_cleanup(self):
        manager = AsyncMock()
        manager.get_devices.return_value = [
            SimpleNamespace(duid=i, name=i, v1_properties=AsyncMock()) for i in ['a', 'b']]
        with patch('roborock.devices.device_manager.create_device_manager', return_value=manager):
            for identifier in (None, 'missing', 'b'):
                robot = app.Robot()
                robot.config = {'device_id': identifier}
                if identifier == 'b':
                    await robot.connect()
                    self.assertEqual(robot.schedule_target, app.schedule_target('account', 'b'))
                    robot.v.start.assert_awaited_once()
                else:
                    with self.assertRaises(ValueError):
                        await robot.connect()
                await robot.close()
                await robot.close()
        self.assertEqual(manager.close.await_count, 3)
