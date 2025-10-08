# voice_allocator.py
from typing import Dict, List


# voice record: {'id':str, 'gender':..., 'locale':..., 'backend': 'edge'}


def gather_voices_from_backends(backends) -> List[Dict]:
    all_voices = []
    for b in backends:
        try:
            vs = b['list_voices']()
        except Exception as e:
            print(f"Warning: failed to list voices from {b['name']}: {e}")
            vs = []
        # attach backend name
        for v in vs:
            v['backend'] = b['name']
            v['backend_synthesize'] = b['synthesize']
            all_voices.append(v)
    return all_voices




def allocate_voices(speakers: List[str], voices: List[Dict], prefer_gender=None) -> Dict[str, Dict]:
    """Return mapping speaker -> voice dict. Try to provide unique voices. If insufficient voices in a single backend, we rely on voices list order (which should be backend-ordered)"""
    assignment = {}
    used = set()


    # simple greedy: for each speaker, pick first unused voice matching gender preference if provided
    for i, spk in enumerate(speakers):
        picked = None
        for v in voices:
            if v['id'] in used:
                continue
            if prefer_gender and v.get('gender') and v.get('gender').lower() != prefer_gender.lower():
                continue
            # otherwise pick
            picked = v
            break
        if not picked:
            # if no match with gender, pick any unused
            for v in voices:
                if v['id'] not in used:
                    picked = v
            break
        if not picked:
            # all voices used; reuse fallback (pick first)
            picked = voices[0]
        used.add(picked['id'])
        assignment[spk] = picked
    return assignment