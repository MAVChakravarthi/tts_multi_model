# tts_backends.py
# This module provides pluggable wrappers for different TTS backends.
# Each backend must implement: list_voices() -> list(dict) and synthesize(text, voice, outfile, sample_rate)


import asyncio
from typing import List


# Edge TTS wrapper (edge-tts package)
import edge_tts


async def _edge_list_voices():
    voices = await edge_tts.list_voices()
    # flatten to simple dicts
    return [{'id': v['shortName'], 'gender': v.get('gender'), 'locale': v.get('locale')} for v in voices]


def edge_list_voices():
    return asyncio.get_event_loop().run_until_complete(_edge_list_voices())


async def _edge_synth(text, voice, outfile, rate=16000):
    communicate = edge_tts.Communicate(text, voice)
    # edge-tts writes mp3 by default; capture bytes and save as wav using pydub optional
    with open(outfile, 'wb') as f:
        async for chunk in communicate.stream():
            if chunk['type'] == 'audio':
                f.write(chunk['data'])


def edge_synthesize(text, voice, outfile, sample_rate=16000):
    # wrapper for sync usage
    return asyncio.get_event_loop().run_until_complete(_edge_synth(text, voice, outfile, sample_rate))




# Placeholder wrappers for Indic TTS models and SnorTTS
# For each backend you will implement list_voices() and synthesize().
# Example interface below (pseudocode):


class BackendInterface:
    name: str
    def list_voices(self) -> list:
        raise NotImplementedError
    def synthesize(self, text: str, voice: str, outfile: str):
        raise NotImplementedError


# Minimal example backend class you can extend for real models
class ExampleBackend(BackendInterface):
    name = 'example'
    def __init__(self):
        self.voices = [{'id':'ex_male_1','gender':'male','locale':'en-US'}, {'id':'ex_fem_1','gender':'female','locale':'en-IN'}]
    def list_voices(self):
        return self.voices
    def synthesize(self, text, voice, outfile):
        # implement model inference here (coqui, tacotron2 + vocoder, etc.)
        # For now just raise to remind the integrator
        raise NotImplementedError('Implement model synthesize here')


# Exported registry -- order matters for fallback voice allocation
BACKENDS = [
{
'name': 'edge',
'list_voices': edge_list_voices,
'synthesize': edge_synthesize
},
{
'name': 'example',
'list_voices': ExampleBackend().list_voices,
'synthesize': ExampleBackend().synthesize
}
]