"""Start named key sequences together on running lab clients."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from play import Pad


def together(commands):
    barrier = Barrier(len(commands), timeout=8)

    def send(command):
        pad, sequence = command
        pad.check()
        barrier.wait()
        pad.run(sequence)

    with ThreadPoolExecutor(max_workers=len(commands)) as pool:
        list(pool.map(send, commands))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sequences", nargs="+", metavar="PROFILE=SEQUENCE")
    pairs = [s.partition("=") for s in parser.parse_args().sequences]
    if not 2 <= len(pairs) <= 20 or len({p for p, _, _ in pairs}) != len(pairs) or not all(s for _,s,_ in pairs):
        parser.error("Provide 2 to 20 distinct profile sequences")
    together([(Pad(profile), seq) for profile, _, seq in pairs])
