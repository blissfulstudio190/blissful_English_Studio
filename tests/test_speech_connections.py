"""Azure connections are reused between clips. A synthetic SDK stands in for the provider."""
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace as Row
import unittest
from unittest.mock import patch

OPTIONS = ('female2', 'adult', 'natural')


class Signal:
    def connect(self, call): self.call = call
    def disconnect_all(self): self.call = None


def fake_sdk(made, outcomes):
    class Config:
        def __init__(self, **_): pass
        def set_speech_synthesis_output_format(self, value): self.format = value
        def set_property(self, *_): pass

    class Synthesizer:
        def __init__(self, speech_config, audio_config):
            self.config, self.synthesis_word_boundary = speech_config, Signal()
            made.append(self)

        def speak_text_async(self, text):
            def get():
                if not (outcomes.pop(0) if outcomes else True):
                    return Row(reason='canceled', cancellation_details=None)
                self.synthesis_word_boundary.call(Row(boundary_type='word', audio_offset=0, text_offset=0, text=text.split()[0]))
                return Row(reason='done', audio_data=b'x' * 6000)
            return Row(get=get)
    sdk = ModuleType('azure.cognitiveservices.speech')
    vars(sdk).update(
        SpeechConfig=Config, SpeechSynthesizer=Synthesizer, ResultReason=Row(SynthesizingAudioCompleted='done'),
        SpeechSynthesisBoundaryType=Row(Word='word'), SpeechSynthesisOutputFormat=Row(Audio24Khz48KBitRateMonoMp3='mp3'),
        PropertyId=Row(SpeechServiceResponse_RequestWordBoundary=1, SpeechServiceResponse_SynthesisEventsSyncToAudio=2))
    services, azure = ModuleType('azure.cognitiveservices'), ModuleType('azure')
    services.speech, azure.cognitiveservices = sdk, services
    return {'azure': azure, 'azure.cognitiveservices': services, 'azure.cognitiveservices.speech': sdk}


class SpeechConnections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        env = patch.dict(os.environ, {'BOOKING_DB': str(Path(temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'RENDER': 'false',
                                      'ADMIN_KEY': 'local-regression-only-password', 'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        env.start()
        cls.addClassCleanup(env.stop)
        import studio_speech_service
        cls.speech = studio_speech_service

    def setUp(self):
        self.made, self.outcomes = [], []
        self.pool = self.speech.VoiceMakers()
        for change in (patch.dict(sys.modules, fake_sdk(self.made, self.outcomes)),
                       patch.multiple(self.speech, SPEECH_READY=True, voice_makers=self.pool)):
            change.start()
            self.addCleanup(change.stop)

    def say(self, text='Hello there.', voice='female2'):
        return self.speech.tts_audio_timed(text, (voice,) + OPTIONS[1:])

    def test_the_next_clip_reuses_the_connection_without_mixing_words(self):
        first, second = self.say('Hello there.'), self.say('Goodbye now.')
        self.assertEqual(len(self.made), 1)
        self.assertEqual(first[2], 'audio/mpeg')
        self.assertEqual((len(first[1]), len(second[1])), (1, 1))
        self.say(voice='male')
        self.assertEqual(len(self.made), 2)

    def test_a_dropped_connection_is_replaced_once(self):
        self.say()
        self.outcomes[:] = [False, True]
        self.assertEqual(self.say()[0], b'x' * 6000)
        self.assertEqual(len(self.made), 2)
        self.outcomes[:] = [False, False]
        with self.assertRaises(RuntimeError):
            self.say()
        self.assertEqual(self.pool.rows, [])
        # A new connection that fails is not tried again.
        self.outcomes[:] = [False, True]
        with self.assertRaises(RuntimeError):
            self.say()

    def test_idle_and_extra_connections_are_closed(self):
        for voice in ('female', 'female2', 'aria', 'jenny', 'sara'):
            self.say(voice=voice)
        self.assertEqual(len(self.pool.rows), 4)
        self.pool.idle = 0
        self.assertIsNone(self.pool.take('sara'))
        self.assertEqual(self.pool.rows, [])


if __name__ == '__main__':
    unittest.main()
