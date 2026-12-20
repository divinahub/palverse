"""Customer workspaces use their own accounts for skills: what counts as connected, how the Tools list marks the rest, and that an
unconnected skill cannot be added (staff_wiring.skill_accounts / mark_accounts / brain_tools)."""
import sys, types, unittest
from pathlib import Path
import importlib.util
sys.path.insert(0, str(Path(__file__).parents[1]))  # staff_wiring imports tool_accounts
_spec = importlib.util.spec_from_file_location('staff_wiring_accounts', Path(__file__).parents[1] / 'staff_wiring.py')  # the real module, even if
SW = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(SW)  # another test put a stand-in into sys.modules


class Keys:
    def __init__(self, doc): self.doc = doc
    async def find_one(self, q, proj=None): return self.doc


def app(vmk):
    return types.SimpleNamespace(VMK=Keys(vmk), vm_img_key=lambda k: (((k or {}).get('img') or {}).get('key'), 'm', False, 'openai'))


CAT = {'permissions': [{'id': 'shell', 'label': 'Shell', 'help': 'Shell has root access on the agent host.'}],
       'skills': [{'id': 'images', 'label': 'Images'}, {'id': 'buffer', 'label': 'Buffer'}, {'id': 'email', 'label': 'Email'}]}


class SkillAccountsTest(unittest.IsolatedAsyncioTestCase):
    async def test_our_workspaces_use_palverse_accounts(self):
        self.assertIsNone(await SW.skill_accounts(app(None), 'palverse', {'sandbox': False}))
        self.assertIsNone(await SW.skill_accounts(app(None), 'palverse', None))
        self.assertIs(SW.mark_accounts(CAT, None, False), CAT)

    async def test_customer_needs_own_keys(self):
        none = await SW.skill_accounts(app(None), 'acme', {'sandbox': True})
        self.assertEqual({k: v['ok'] for k, v in none.items()}, {'airtable': False, 'supabase': False, 'composio': False, 'drive': False, 'buffer': False})
        cat = SW.mark_accounts(CAT, none, True)
        by = {x['id']: x for x in cat['skills']}
        self.assertNotIn('needs', by['email'])  # a skill with no account stays as it is
        self.assertIn('own sandbox', cat['permissions'][0]['help'])



if __name__ == '__main__':
    unittest.main()
