import argparse
import logging

import yaml

from .bot import Bot


def main() -> None:
    ap = argparse.ArgumentParser(prog="clashbot")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--cycles", type=int, default=None, help="attacks to run, default forever")
    ap.add_argument("--screenshot", metavar="PATH", help="save one screenshot and exit")
    ap.add_argument("--calibrate", action="store_true", help="record building positions")
    ap.add_argument("--image", metavar="PATH", help="with --calibrate: use a saved screenshot")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with open(args.config) as f:
        cfg = yaml.safe_load(f)

    bot = Bot(cfg)
    if args.calibrate:
        import cv2

        from .calibrate import calibrate

        if args.image:
            screen = cv2.imread(args.image, cv2.IMREAD_COLOR)
            if screen is None:
                raise SystemExit(f"could not read {args.image}")
        else:
            bot.adb.connect()
            screen = bot.screen()
        calibrate(
            screen,
            bot.ui,
            cfg.get("layout_anchor", "anchor_townhall"),
            cfg.get("layout_path", "data/layout.yaml"),
        )
        return
    if args.screenshot:
        import cv2

        bot.adb.connect()
        cv2.imwrite(args.screenshot, bot.screen())
        return
    bot.run(args.cycles)


if __name__ == "__main__":
    main()
