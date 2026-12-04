import argparse
import logging

import yaml

from .bot import Bot


def main() -> None:
    ap = argparse.ArgumentParser(prog="clashbot")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--cycles", type=int, default=None, help="cycles to run, default forever")
    ap.add_argument("--dry-run", action="store_true",
                    help="read everything and log decisions, but never confirm upgrades or attack")
    ap.add_argument("--screenshot", metavar="PATH", help="save one screenshot and exit")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("RapidOCR", "onnxruntime"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    with open(args.config) as f:
        cfg = yaml.safe_load(f)
    if args.dry_run:
        cfg["dry_run"] = True

    bot = Bot(cfg)
    if args.screenshot:
        import cv2

        bot.adb.connect()
        cv2.imwrite(args.screenshot, bot.screen())
        return
    bot.run(args.cycles)


if __name__ == "__main__":
    main()
