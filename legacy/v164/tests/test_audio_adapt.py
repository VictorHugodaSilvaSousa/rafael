"""Áudio que convive com headset e escuta limpo: escolha de dispositivos e limpeza do microfone."""
import numpy as np

from core import audio_devices as ad
from core.mic_clean import LISTENING_RULES, MicCleaner

HFP = r"Headset (@System32\drivers\bthhfenum.sys,#2;%1 Hands-Free AG Audio%0)"


def dev(name, api, inp=0, out=0):
    return {"name": name, "hostapi_name": api, "max_input_channels": inp, "max_output_channels": out}


def test_default_is_kept_when_safe():
    devices = [dev("Microphone (USB)", "MME", inp=1), dev("Speakers", "MME", out=2)]
    assert ad.choose_device(devices, "input", None, 0)[0] is None
    assert ad.choose_device(devices, "output", None, 1)[0] is None


def test_hands_free_default_is_avoided():
    devices = [dev(HFP, "MME", inp=1), dev("Microsoft Sound Mapper - Input", "MME", inp=2),
               dev("Microphone (USB)", "MME", inp=1), dev(HFP, "Windows WDM-KS", inp=1)]
    index, why = ad.choose_device(devices, "input", None, 0, avoid_hands_free=True)
    assert index == 2 and "Hands-Free" in why


def test_wdm_ks_never_picked_and_no_alternative_means_default():
    devices = [dev(HFP, "MME", inp=1), dev("Mic", "Windows WDM-KS", inp=1)]
    assert ad.choose_device(devices, "input", None, 0, True)[0] is None
    assert ad.choose_device(devices, "input", None, 1, True)[0] is None  # default on WDM-KS also avoided, nothing safe left


def test_user_choice_wins():
    devices = [dev(HFP, "MME", inp=1)]
    assert ad.choose_device(devices, "input", 7, 0) == (7, "escolhido na configuração")
    assert ad.choose_device(devices, "input", "Meu Mic", 0)[0] is None  # nome que nao esta conectado: padrao


def pcm(level, n=512, seed=0):
    rng = np.random.default_rng(seed)
    return (rng.standard_normal(n) * level).astype("<i2").tobytes()


def rms(b):
    a = np.frombuffer(b, dtype="<i2").astype(np.float32)
    return float(np.sqrt(np.mean(a * a)))


def test_noise_is_lowered_and_not_speech():
    c = MicCleaner()
    out = None
    for i in range(80):
        out, speech = c.process(pcm(60, seed=i))
    assert not speech and rms(out) < 60 * 0.3


def test_speech_passes_untouched_and_is_flagged():
    c = MicCleaner()
    for i in range(60):
        c.process(pcm(60, seed=i))
    out, speech = c.process(pcm(3000, seed=99))
    assert speech and 2500 < rms(out) < 3500


def test_gate_hangs_over_then_closes():
    c = MicCleaner(hangover_blocks=5)
    for i in range(60):
        c.process(pcm(60, seed=i))
    c.process(pcm(3000, seed=1))
    held = [rms(c.process(pcm(150, seed=i))[0]) for i in range(5)]
    assert all(h > 100 for h in held)  # word tails are kept
    assert rms(c.process(pcm(150, seed=9))[0]) < 40  # then closed


def test_dc_offset_removed_and_odd_input_safe():
    c = MicCleaner()
    dc = (np.full(512, 4000)).astype("<i2").tobytes()
    out = None
    for _ in range(300):
        out, _ = c.process(dc)
    assert abs(np.frombuffer(out, dtype="<i2").mean()) < 400
    assert c.process(b"") == (b"", False) and c.process(b"abc") == (b"abc", False)


def test_listening_rules_forbid_inventing():
    assert "Never invent" in LISTENING_RULES and "repeat" in LISTENING_RULES


def test_default_is_respected_even_when_hands_free_unless_opted_in():
    devices = [dev(HFP, "MME", inp=1), dev("Microphone (USB)", "MME", inp=1)]
    assert ad.choose_device(devices, "input", None, 0) == (None, "padrão do Windows")
    assert ad.choose_device(devices, "input", None, 0, avoid_hands_free=True)[0] == 1


def test_microphone_by_name_survives_index_changes():
    names = [dev("Microphone (Audio_Device)", "MME", inp=1), dev("Headset (LU-995 Hands-Free AG Audio)", "MME", inp=1),
             dev("Headset (LU-995 Hands-Free AG Audio)", "Windows WASAPI", inp=1)]
    assert ad.choose_device(names, "input", "headset", 0)[0] == 1  # MME first (resamples to 16 kHz)
    assert ad.choose_device(names[:1], "input", "Headset", 0)[0] is None
    assert ad.choose_device(names, "input", "3", 0)[0] == "3"  # número continua valendo


def _bt(name, api="MME", inp=0, out=0):
    return {"name": name, "hostapi_name": api, "max_input_channels": inp, "max_output_channels": out}


HEADSETS = [
    _bt("Headset (LU-995 Hands-Free AG Audio)", inp=1), _bt("Microphone (Audio_Device)", inp=1),
    _bt("Fones de ouvido (2- LU-995 Stereo)", out=2), _bt("Headset (LU-995 Hands-Free AG Audio)", out=1),
    _bt("Headset (P47 Hands-Free AG Audio)", inp=1), _bt("Fones de ouvido (3- P47 Stereo)", out=2),
    _bt("Headset (P47 Hands-Free AG Audio)", out=1),
]


def test_headset_identity():
    assert ad.headset_id("Fones de ouvido (2- LU-995 Stereo)") == "lu-995"
    assert ad.headset_id("Headset (LU-995 Hands-Free AG Audio)") == "lu-995"
    assert ad.headset_id("Microphone (Audio_Device)") == "audio_device" and ad.headset_id("sem parenteses") == ""


def test_follows_the_headset_that_is_playing():
    assert ad.pick_headset_mic(HEADSETS, 2)[0] == 0   # tocando no LU-995 -> microfone do LU-995
    assert ad.pick_headset_mic(HEADSETS, 5)[0] == 4   # tocando no P47 -> microfone do P47, mesmo estando abaixo na lista


def test_wake_then_fall_back_when_mic_is_dead():
    assert ad.pick_headset_mic(HEADSETS, 5, 0)[2] is None
    index, _, wake = ad.pick_headset_mic(HEADSETS, 5, 1)
    assert index == 4 and wake == 6                      # abre a saida Hands-Free do mesmo aparelho em silencio
    assert ad.pick_headset_mic(HEADSETS, 5, 2)[0] is None  # ainda mudo: padrao do Windows


def test_no_headset_means_windows_default():
    assert ad.pick_headset_mic([_bt("Microphone (Audio_Device)", inp=1)], None)[0] is None
    assert ad.wants_headset("Headset") and ad.wants_headset("auto") and not ad.wants_headset("Microphone")
