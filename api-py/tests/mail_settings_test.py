"""v107: sender-name and message-check rules (no network, nothing sent). Run inside palverse-web: python /tmp/mail_settings_test.py"""
import sys; sys.path.insert(0, '/srv')
import app as A
assert A.mail_name_check('Alex · Strategy') and not A.mail_name_check('Alex from Contoso') and not A.mail_name_check('Nguyễn Văn Ánh')
for bad in ['', 'ALEX STRATEGY', 'Boss Alex', 'alex@x.com', 'Alex!!', 'Alex 😀', 'x' * 41, 'Free Prize', 'Alex-']: assert A.mail_name_check(bad), bad
assert sum(not r['ok'] for r in A.mail_rules('Everything is good, boss', 'Hi boss Sam', [])) >= 3
good = 'Hi Sam,\n\nThank you for meeting with us last week. I have attached the summary of our discussion and the proposed timeline for the next phase. Could you let me know if Thursday afternoon works for a short follow-up call?\n\nBest regards,\nAlex'
assert all(r['ok'] for r in A.mail_rules('Proposal for the Q4 partnership review', good, []))
print('mail settings/check rules: OK')
