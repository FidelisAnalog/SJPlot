"""
Make the recordings the manual's pictures are taken from.

    python3 tools/manual/make_recordings.py

They are made up: an imaginary moving-magnet cartridge into 47k, on the layouts of two test
records. They come out the same every time, so a picture changes only when SJPlot does. They
are written to tools/manual/recordings, which git ignores.
"""

from pathlib import Path

import numpy as np
from scipy.io.wavfile import write

FS = 96000
FOLDER = Path(__file__).resolve().parent / "recordings"


def db(level):
    return 10**(level/20)


def cartridge(f, load_pf, channel):
    """The response of the imaginary cartridge: its coil against the load, and its stylus assembly."""
    w = 2*np.pi*f
    electrical = np.abs(1/(1 - w*w*0.45*load_pf*1e-12 + 1j*w*0.45/47e3))
    r = f/(24500 + 900*channel)
    mechanical = 1/np.sqrt((1 - r*r)**2 + (r/0.8)**2)
    dip = -(1.6 + 0.3*channel)*np.exp(-(np.log2(f/7500)/0.9)**2)
    ripple = 0.12*np.sin(5*np.log(f) + channel) + 0.1*np.sin(17*np.log(f) + 2*channel)
    return electrical*mechanical*db(dip + ripple - 0.3*channel)


def constant_velocity(f):
    """What the STR 100 leaves for the engine's correction to put right: 6 dB per octave below 500 Hz."""
    return np.where(f < 500, f/500, 1)


def bass_equalized(f):
    """A record cut with the RIAA bass equalization only, for the engine's bass filter to put right."""
    w = 2*np.pi*f
    return np.abs((1 + 1j*w*3180e-6)/(1 + 1j*w*318e-6))/10


def worn(f):
    """A worn record: level lost above 25 kHz, as well as the RIAA bass equalization."""
    return bass_equalized(f)*np.where(f > 25000, db(-38*np.log2(np.maximum(f, 25000)/25000)), 1)


def sweep(channel, load_pf, cut, first, last, seconds):
    """One sweep: what the swept channel holds, and what the other channel hears of it."""
    t = np.arange(int(FS*seconds))/FS
    k = np.log(last/first)
    f = first*np.exp(t/seconds*k)
    phase = 2*np.pi*first*seconds/k*(np.exp(t/seconds*k) - 1)

    level = 0.1*cartridge(f, load_pf, channel)*cut(f)
    ramp = int(0.02*FS)
    level[:ramp] *= np.linspace(0, 1, ramp)
    level[-ramp:] *= np.linspace(1, 0, ramp)

    octaves = np.log2(f/1000)
    second = np.where(2*f < 47900, db(-36 + 2.2*octaves + 1.2*np.sin(3*octaves)), 0)
    third = np.where(3*f < 47900, db(-47 + 2.6*octaves + np.sin(4*octaves + 1)), 0)
    heard = db(-29 + 0.35*octaves**2 + 1.2*np.sin(2.3*octaves + channel))
    signal = level*(np.sin(phase) + second*np.sin(2*phase) + third*np.sin(3*phase))
    return signal, level*heard*np.sin(phase + 0.7)


def recording(name, load_pf, cut, first, last, seconds, noise):
    """A whole take: a 1 kHz pilot tone and the left sweep, then the same for the right."""
    pilot = 0.1*np.sin(2*np.pi*1000*np.arange(FS*8)/FS)
    gap = 3
    audio = np.random.default_rng(3).normal(0, noise, (int(FS*2*(gap + 8 + seconds + 1)), 2))
    for channel in (0, 1):
        at = int(FS*(gap + channel*(gap + 8 + seconds)))
        signal, heard = sweep(channel, load_pf, cut, first, last, seconds)
        audio[at:at + len(pilot), channel] += pilot
        audio[at:at + len(pilot), 1 - channel] += pilot*db(-28)
        at += len(pilot)
        audio[at:at + len(signal), channel] += signal
        audio[at:at + len(signal), 1 - channel] += heard
    FOLDER.mkdir(exist_ok=True)
    write(FOLDER / name, FS, audio.astype(np.float32))


if __name__ == "__main__":
    for load in (100, 300):
        recording(f"Example MM 47k {load}pF STR100.wav", load, constant_velocity, 40, 20000, 50, 4e-6)
    recording("Example MM 47k 150pF TRS1007.wav", 150, bass_equalized, 20, 20000, 50, 4e-6)
    # Sinks into noise at the top, so that some points there cannot be measured.
    recording("Example MM 47k 150pF QR2010.wav", 150, worn, 20, 45000, 16, 6e-4)
