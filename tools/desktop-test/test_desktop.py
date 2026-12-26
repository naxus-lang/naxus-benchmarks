"""Check the driver without opening a GUI."""
import unittest
from unittest.mock import Mock

from desktop_test import Desktop, Failure, validate


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.d = Desktop('unused')
        self.d.send = Mock()
        self.one = dict(count=1, visible=True, enabled=True, hittable=True, pending=0)
        self.focus = dict(command='focus', selector='input')

    def test_locator_required(self):
        for req in [dict(command='click'), dict(self.focus, index=-1), dict(self.focus, name=None),
                    dict(self.focus, extra=True), dict(self.focus, timeoutMs=0),
                    dict(self.focus, index=True), dict(command='eval'), 'press']:
            with self.assertRaises(Failure):
                validate(req)

    def test_duplicate_is_not_first_match(self):
        self.d.send.return_value = {'count': 2}
        with self.assertRaisesRegex(Failure, 'ambiguous-element'):
            self.d.execute(self.focus)
        self.assertEqual(self.commands(), ['find'])

    def commands(self):
        return [call.args[0]['command'] for call in self.d.send.call_args_list]

    def test_only_retry_observations(self):
        self.d.send.side_effect = [{'count': 0}, dict(self.one, pending=1),
                                   dict(self.one, hittable=False), self.one, Failure('response-timeout')]
        with self.assertRaisesRegex(Failure, 'response-timeout'):
            self.d.execute(self.focus)
        self.assertEqual(self.commands(), ['find'] * 4 + ['focus'])

    def test_stop_at_first_unknown_key_result(self):
        self.d.send.side_effect = [self.one, {}, Failure('host-exited')]
        with self.assertRaisesRegex(Failure, 'host-exited'):
            self.d.execute(dict(self.focus, command='type', text='abc'))
        self.assertEqual(self.commands(), ['find', 'press', 'press'])

    def test_timeout_contains_observation(self):
        self.d.send.return_value = {'count': 0}
        with self.assertRaisesRegex(Failure, 'wait-timeout') as ex:
            self.d.execute(dict(self.focus, command='wait', condition='visible', timeoutMs=1))
        self.assertEqual(ex.exception.details['observed'], {'count': 0})

    def test_assert_immediate_and_wait_settled(self):
        self.d.send.side_effect = [dict(self.one, equal=False), dict(self.one, equal=True, pending=1),
                                   dict(self.one, equal=True)]
        check = dict(self.focus, command='assert', condition='textEquals', text='example')
        with self.assertRaisesRegex(Failure, 'assertion-failed'):
            self.d.execute(check)
        self.d.execute(dict(check, command='wait'))
        self.assertEqual(self.commands(), ['find'] * 3)

    def test_zero_and_no_match(self):
        self.d.send.return_value = {'count': 0}
        self.d.execute(dict(self.focus, command='assert', condition='count', expected=0))
        self.d.execute(dict(self.focus, command='assert', condition='absent'))
        with self.assertRaises(Failure):
            self.d.execute(dict(self.focus, command='assert', condition='committed'))


if __name__ == '__main__':
    unittest.main()
