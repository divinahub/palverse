"""Name-only onboarding for Robot Office. Run with PYTHONPATH=api-py."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from onboarding import set_character


class RobotOnboardingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.boss = {'id': 'boss', 'default': True}
        self.app = SimpleNamespace(
            tbots=lambda tenant: [{'id': 'staff'}, self.boss],
            rename_bot=AsyncMock(return_value=SimpleNamespace(status_code=200)),
            TEN=SimpleNamespace(update_one=AsyncMock()), now_ms=lambda: 123,
            broadcast=Mock(), activity=AsyncMock())

    async def test_name_only(self):
        code, _ = await set_character(self.app, 'demo', 'owner', 'owner', {'name': '  Morgan  Lee '})
        self.assertEqual(code, 200)
        self.app.rename_bot.assert_awaited_once_with(self.boss, 'demo', staff='Morgan Lee')
        self.app.TEN.update_one.assert_awaited_once_with(
            {'id': 'demo'}, {'$set': {'onboarding.character_at': 123}})

    async def test_blank_does_not_complete_step(self):
        code, _ = await set_character(self.app, 'demo', 'owner', 'owner', {'name': ' '})
        self.assertEqual(code, 400)
        self.app.rename_bot.assert_not_awaited()
        self.app.TEN.update_one.assert_not_awaited()

    async def test_no_owner_chooses_an_agent(self):
        staff = {'id': 'staff'}
        self.app.tbots = lambda tenant: [staff, {'id': 'other'}]
        self.app.make_boss = AsyncMock()
        code, body = await set_character(self.app, 'demo', 'owner', 'owner', {'name': 'Sam'})
        self.assertEqual((code, body.get('choose_owner')), (409, True))
        self.app.make_boss.assert_not_awaited()
        code, _ = await set_character(self.app, 'demo', 'owner', 'owner', {'name': 'Sam', 'agent': 'staff'})
        self.assertEqual(code, 200)
        self.app.make_boss.assert_awaited_once_with(staff, 'demo')
        self.app.rename_bot.assert_awaited_once_with(staff, 'demo', staff='Sam')


if __name__ == '__main__':
    unittest.main()
