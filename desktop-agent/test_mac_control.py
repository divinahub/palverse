"""Exercise macOS opt-in without ever requesting real permissions or touching a pairing."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import palverse_agent as agent

with tempfile.TemporaryDirectory() as tmp, patch.multiple(
    agent, CONF=Path(tmp) / 'config.json', MAC=True, WIN=False, NATIVE=False,
    claim_worker=lambda: True, serve_ui=lambda: True, worker=lambda **kw: None,
    permissions=lambda: {'screen': False, 'accessibility': False},
), patch.object(agent, 'request_permissions', return_value=[]) as prompt, \
        patch.object(agent, 'allowed', side_effect=AssertionError('Unexpected approval dialog')), \
        patch.object(agent, 'call') as post:
    agent.save({'token': 'fake', 'mode': 'auto'})
    agent.cmd_run(SimpleNamespace(no_open=True))
    assert agent.ui_state()['remote_control'] is False
    for kind in agent.CONTROL:
        job = dict(id='fake', kind=kind)
        agent.handle(agent.load(), job)
        assert post.call_args.args[3]['status'] == 'denied'
        try: agent.do(agent.load(), job)
        except PermissionError: pass
        else: raise AssertionError(kind)
    try: agent.ui_action({'action': 'ask_permissions'})
    except ValueError: pass
    else: raise AssertionError('asked while disabled')
    prompt.assert_not_called()
    toggle = lambda enabled: agent.ui_action({'action': 'remote_control', 'enabled': enabled})
    toggle(True)
    assert agent.ui_state()['remote_control'] is True
    toggle(True)
    agent.cmd_run(SimpleNamespace(no_open=True))
    with patch.object(agent, 'cg') as cg:
        cg.return_value = (cg, None)
        cg.CGPreflightPostEventAccess.return_value = False
        for kind in ('screenshot', 'click'):
            try: agent.do(agent.load(), dict(kind=kind))
            except PermissionError: pass
            else: raise AssertionError(kind)
        cg.CGRequestPostEventAccess.assert_not_called()
    toggle(False)
    assert agent.load()['remote_control'] is False
    prompt.assert_called_once_with()
print('macOS opt-in and silent startup passed')
