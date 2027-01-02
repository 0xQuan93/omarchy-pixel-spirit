"""Small fixed readbacks. No user strings become command arguments."""
import re
import subprocess

def verify(action, invoke=subprocess.run):
    if action in {'mute','unmute','mic_mute','mic_unmute'}:
        target='@DEFAULT_AUDIO_SOURCE@' if action.startswith('mic_') else '@DEFAULT_AUDIO_SINK@'
        result=invoke(['wpctl','get-volume',target],capture_output=True,text=True,timeout=2,check=True)
        # Accept the locale decimal mark from wpctl's printf %.2f.
        match=re.fullmatch(r'Volume:\s+\d+(?:[.,]\d+)?(?:\s+(\[MUTED\]))?\s*',result.stdout)
        return bool(match) and bool(match[1]) == (action in {'mute','mic_mute'})
    if action in {'power_saver','power_balanced'}:
        result=invoke(['powerprofilesctl','get'],capture_output=True,text=True,timeout=2,check=True)
        return result.stdout.strip() == ('power-saver' if action=='power_saver' else 'balanced')
    if action in {'dnd_on','dnd_off'}:
        # Independent of setDnd's acknowledgment: require the live notification state.
        result=invoke(['omarchy','shell','notifications','dndState'],
                      capture_output=True,text=True,timeout=2,check=True)
        return result.stdout.strip() == ('on' if action=='dnd_on' else 'off')
    if action in {'bluetooth_on','bluetooth_off'}:
        # Same Omarchy power helper used to set the radio; exit 0 means powered.
        result=invoke(['omarchy','bluetooth','power','is-on'],
                      capture_output=True,text=True,timeout=2,check=False)
        if getattr(result,'returncode',None) not in {0,1}:
            return False
        return (result.returncode==0) == (action=='bluetooth_on')
    return False
