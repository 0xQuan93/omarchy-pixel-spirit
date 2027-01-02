"""User request learning exercises the real broker, with no model or desktop effects."""
from contextlib import ExitStack
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parent/'plugin'))
import brain
import learned_phrases as learned


def answer(text='Windows tile to share the screen.',action='',**extra):
    return {'message':{'content':json.dumps(dict(text=text,action=action,emote='reading',**extra))},'done':True,'done_reason':'stop'}


class LearningIntegration(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(sys,'argv',['brain.py']))
        self.base=Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        for target,value in [('brain.BASE',self.base),('growth.memory_context',{}),
                             ('identity.profile',{'name':'Test','model':'test-model'}),
                             ('awareness.context',{}),('playroom.context',{}),('brain.context',{})]:
            self.stack.enter_context(patch(target,value) if target=='brain.BASE' else patch(target,return_value=value))
        self.stack.enter_context(patch('shutil.which',return_value='/test/tool'))
        self.stack.enter_context(patch('command_bank.defaults',return_value=(self.base/'config',self.base/'system',self.base)))
        self.effects=self.stack.enter_context(patch.object(brain,'execute',side_effect=AssertionError('Unexpected desktop effect')))
        self.model=self.stack.enter_context(patch('inference.request',return_value=answer()))
        self.message='Explain the concept of tiling window managers'

    def test_first_request_learns_and_repeat_skips_model_and_context(self):
        first=brain.chat(self.message)
        self.assertEqual(first['route'],'model');self.assertEqual(first['learnedKind'],'answer')
        with patch('growth.memory_context',side_effect=AssertionError('Rebuilt model context')):
            repeated=brain.chat(self.message)
        self.assertEqual(repeated['route'],'learned');self.assertIn('Saved local AI reply',repeated['text'])
        self.assertIn('Windows tile',repeated['text']);self.assertEqual(self.model.call_count,1)
        self.assertEqual(len(brain.read('history.json',[])),4)
        self.effects.assert_not_called()

    def test_live_machine_question_overrides_old_learned_answer_and_refreshes(self):
        phrase = 'What is my current volume?'
        ticket = learned.begin(self.base, phrase)
        learned.complete(self.base, phrase, ticket,
                         {'text': 'Your volume is 10%.', 'emote': 'reading', 'action': ''},
                         brain.controls())
        with patch('machine_status.read_output_volume', side_effect=[(35, False), (80, True)]) as reading:
            first = brain.chat(phrase)
            second = brain.chat(phrase)
        self.assertEqual(first['route'], 'local')
        self.assertEqual(first['text'], 'Output volume is 35%.')
        self.assertEqual(second['text'], 'Output volume is 80%. It is muted.')
        self.assertEqual(reading.call_count, 2)
        self.assertNotIn('10%', first['text'] + second['text'])
        self.assertFalse((self.base / 'history.json').exists())
        self.model.assert_not_called()
        self.effects.assert_not_called()

    def test_other_live_machine_question_never_replays_or_learns_a_snapshot(self):
        # Wi-Fi still lacks a reviewed readback, so keep it out of the reply bank.
        phrase = 'Is my Wi-Fi connected?'
        ticket = learned.begin(self.base, phrase)
        learned.complete(self.base, phrase, ticket,
                         {'text': 'Your Wi-Fi is connected.', 'emote': 'reading', 'action': ''},
                         brain.controls())
        self.model.return_value = answer('I cannot verify the current network state.')
        first = brain.chat(phrase)
        second = brain.chat(phrase)
        self.assertEqual(first['route'], 'model')
        self.assertEqual(second['route'], 'model')
        self.assertNotIn('Your Wi-Fi is connected.', first['text'] + second['text'])
        self.assertNotIn('learnedKind', first)
        self.assertNotIn('learnedKind', second)
        self.assertEqual(self.model.call_count, 2)
        self.effects.assert_not_called()

    def test_dnd_and_microphone_status_use_fresh_local_readbacks(self):
        with patch('machine_status.read_dnd_state', side_effect=['on', 'off']) as dnd, \
                patch('machine_status.read_input_volume',
                      side_effect=[(40, True), (55, False)]) as mic:
            first = brain.chat('Is do not disturb on?')
            second = brain.chat('Is do not disturb on?')
            muted = brain.chat('Is my microphone muted?')
            open_mic = brain.chat('Is my microphone muted?')
        self.assertEqual(first['text'], 'Do Not Disturb is on.')
        self.assertEqual(second['text'], 'Do Not Disturb is off.')
        self.assertEqual(muted['text'], 'The default microphone is muted.')
        self.assertEqual(open_mic['text'], 'The default microphone is not muted.')
        for reply in (first, second, muted, open_mic):
            self.assertEqual(reply['route'], 'local')
            self.assertEqual(reply['evidence']['status'], 'verified')
            self.assertNotIn('learnedKind', reply)
        self.assertEqual(dnd.call_count, 2)
        self.assertEqual(mic.call_count, 2)
        self.model.assert_not_called()
        self.effects.assert_not_called()

    def test_brightness_status_overrides_old_learned_answer(self):
        phrase = 'What is my current brightness?'
        ticket = learned.begin(self.base, phrase)
        learned.complete(self.base, phrase, ticket,
                         {'text': 'Your brightness is 10%.', 'emote': 'reading', 'action': ''},
                         brain.controls())
        with patch('machine_status.read_display_brightness', side_effect=[55, 80]) as reading:
            first = brain.chat(phrase)
            second = brain.chat(phrase)
        self.assertEqual(first['route'], 'local')
        self.assertEqual(first['text'], 'Screen brightness is 55%.')
        self.assertEqual(second['text'], 'Screen brightness is 80%.')
        self.assertEqual(first['evidence']['sourceId'], 'desktop.brightness')
        self.assertEqual(reading.call_count, 2)
        self.assertNotIn('10%', first['text'] + second['text'])
        self.assertNotIn('learnedKind', first)
        self.model.assert_not_called()
        self.effects.assert_not_called()

    def test_nightlight_and_bluetooth_status_use_fresh_local_readbacks(self):
        with patch('machine_status.read_nightlight_state', side_effect=['on', 'off']) as nightlight, \
                patch('machine_status.read_bluetooth_power',
                      side_effect=['on', 'off']) as bluetooth:
            first = brain.chat('Is night light on?')
            second = brain.chat('Is night light on?')
            powered = brain.chat('Is Bluetooth on?')
            quiet = brain.chat('Is Bluetooth on?')
        self.assertEqual(first['text'], 'Night light is on.')
        self.assertEqual(second['text'], 'Night light is off.')
        self.assertEqual(powered['text'], 'Bluetooth is on.')
        self.assertEqual(quiet['text'], 'Bluetooth is off.')
        for reply in (first, second, powered, quiet):
            self.assertEqual(reply['route'], 'local')
            self.assertEqual(reply['evidence']['status'], 'verified')
            self.assertNotIn('learnedKind', reply)
        self.assertEqual(first['evidence']['sourceId'], 'desktop.night-light')
        self.assertEqual(powered['evidence']['sourceId'], 'desktop.bluetooth')
        self.assertEqual(nightlight.call_count, 2)
        self.assertEqual(bluetooth.call_count, 2)
        self.model.assert_not_called()
        self.effects.assert_not_called()

    def test_action_repeat_is_fresh_run_proposal_not_execution(self):
        self.model.return_value=answer(action='mute')
        phrase='Would you help silence this machine?'
        first=brain.chat(phrase);second=brain.chat(phrase)
        self.assertEqual(first['learnedKind'],'action');self.assertEqual(second['action'],'mute')
        self.assertIn('Tap Run',second['text']);self.assertEqual(second['route'],'learned')
        self.assertEqual(self.model.call_count,1);self.effects.assert_not_called()

    def test_refresh_and_forget_use_stored_request_and_relearn(self):
        first=brain.chat(self.message)
        self.model.return_value=answer('An updated explanation.')
        args=['learning','refresh',first['learnedKey'],'eco']
        with patch.object(brain,'read_request',return_value=args): updated=brain.main()
        self.assertEqual(updated['route'],'model');self.assertEqual(self.model.call_count,2)
        self.assertEqual(self.model.call_args.args[0]['keep_alive'],0)
        self.assertIn('updated explanation',brain.chat(self.message)['text'])
        with patch.object(brain,'read_request',return_value=['learning','forget',first['learnedKey']]): brain.main()
        brain.chat(self.message);self.assertEqual(self.model.call_count,3)

    def test_omarchy_help_has_local_resources_without_model(self):
        local=self.base/'system/shell/README.md';local.parent.mkdir(parents=True);local.write_text('Local guide')
        with patch('omarchy_help._roots',return_value=(self.base/'system',self.base/'config')):
            for phrase in ('tell me about Omarchy','help me learn Omarchy','Omarchy docs','how do I change themes in Omarchy'):
                reply=brain.chat(phrase)
                self.assertEqual(reply['route'],'local');self.assertTrue(reply['resources'])
                if phrase=='tell me about Omarchy':self.assertTrue(any(r['kind']=='local' for r in reply['resources']))
                self.assertIn('omarchy.',reply['helpTopic'])
        self.model.assert_not_called();self.effects.assert_not_called()

    def test_model_cannot_inject_resources_plans_or_learning_controls(self):
        self.model.return_value=answer(resources=[{'url':'file:///secret'}],helpTopic='omarchy.docs',
                                      choices=[{'action':'browser'}],steps=[{'action':'browser'}],
                                      learnedKey='bad-key',route='local',autoCommand=True)
        result=brain.chat(self.message)
        for field in ('resources','helpTopic','choices','steps','autoCommand'):self.assertNotIn(field,result)
        self.assertNotEqual(result['learnedKey'],'bad-key');self.assertEqual(result['route'],'model')
        repeated=brain.chat(self.message)
        for field in ('resources','helpTopic','choices','steps','autoCommand'):self.assertNotIn(field,repeated)

    def test_failed_incomplete_or_invalid_model_result_is_not_a_saved_answer(self):
        cases=[TimeoutError('busy'),{'message':{'content':'invalid'}},
               dict(answer(),done_reason='length'),dict(answer(),done=False),answer(ok=False)]
        for index,case in enumerate(cases):
            phrase=self.message+' '+str(index)
            self.model.reset_mock()
            self.model.side_effect=case if isinstance(case,Exception) else None
            self.model.return_value=case
            first=brain.chat(phrase);second=brain.chat(phrase)
            self.assertEqual(first['learnedKind'],'unresolved');self.assertEqual(second['learnedKind'],'unresolved')
            self.assertEqual(second['action'],'');self.assertEqual(self.model.call_count,1)
            self.assertIn('Ask again',second['text'])

    def test_incomplete_reply_cannot_offer_action_or_change_room(self):
        for index,model_reply in enumerate((dict(answer(action='mute',roomActivity='read'),done=False),
                                             dict(answer(action='mute',roomActivity='read'),done_reason='length'),
                                             {key:value for key,value in answer(action='mute',roomActivity='read').items() if key!='done'})):
            with self.subTest(index=index):
                self.model.return_value=model_reply
                result=brain.chat(self.message+' incomplete '+str(index),learn=False)
                self.assertEqual(result['action'],'')
                self.assertNotIn('roomActivity',result)
                self.assertNotIn('actionLabel',result)
                self.assertEqual(result['route'],'local')
                self.effects.assert_not_called()

    def test_authored_route_overrides_old_learned_interpretation(self):
        ticket=learned.begin(self.base,'open browser')
        learned.complete(self.base,'open browser',ticket,dict(text='Wrong old answer',emote='idle',action=''),brain.controls())
        result=brain.chat('open browser')
        self.assertEqual(result['action'],'browser');self.assertEqual(result['route'],'local')
        self.model.assert_not_called()

    def test_internal_room_or_naming_requests_do_not_learn(self):
        self.model.return_value=answer('Try reading.',roomActivity='read')
        for _ in range(2):self.assertEqual(brain.chat(self.message,learn=False)['roomActivity'],'read')
        self.assertEqual(self.model.call_count,2);self.assertFalse((self.base/learned.FILE).exists())

    def test_learning_transport_bounds(self):
        for args in (['learning','forget','a'*64],['learning','refresh','a'*64,'eco']):
            self.assertEqual(brain.read_request(io.BytesIO((json.dumps(args)+'\n').encode())),args)
        for args in (['learning'],['learning','refresh']):
            with self.assertRaises(ValueError):brain.read_request(io.BytesIO((json.dumps(args)+'\n').encode()))
        for args in (['learning','forget','bad'],['learning','refresh','a'*64,'arbitrary']):
            with patch.object(brain,'read_request',return_value=args),self.assertRaises(ValueError):brain.main()

if __name__=='__main__':unittest.main()
