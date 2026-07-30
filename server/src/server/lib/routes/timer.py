import traceback
import random
from pathlib import Path
from fastapi import responses
import base64
from PIL import Image
from config.paths import DATA_DIR
from math import floor
from myutils import utcnow
from fastapi import HTTPException
import datetime
from fastapi import APIRouter

_rt = APIRouter()

TIMER_DIR = DATA_DIR / "timer"


@_rt.get("/api/timer.svg")
def get_timer(
    end: str,
    title: str = "Auction Timer",
    finish: str = "Auction over!",
):
    template_file = DATA_DIR / "timer_template.html"
    im_file = DATA_DIR / "tmp" / "timer_1a.png"

    data = dict(
        **_create_all_keyframes(end),
        **_load_im(im_file),
        TITLE=title or " ",
        FINISH=finish or " ",
    )

    return _load_template(template_file, **data)


@_rt.get("/api/timer2.svg")
def get_timer2(
    end: str,
    title: str = "Auction Timer",
    finish: str = "Auction over!",
):
    if random.random() < 0.05:
        return get_timer(
            end=end,
            title=title,
            finish=finish,
        )

    template_file = DATA_DIR / "timer_template_2.html"

    im = lambda x: TIMER_DIR / (x + ".png")

    mascot = random.choice(
        [
            dict(
                fp=im("amy"),
                M_PRIMARY="#6049ab",
                M_BACKGROUND="#ffffff",
            ),
            dict(
                fp=im("pray"),
                M_PRIMARY="#58d8ff",
                M_BACKGROUND="#000000",
            ),
            dict(
                fp=im("dry"),
                M_PRIMARY="#ffe101",
                M_BACKGROUND="#000000",
            ),
        ]
    )
    bg = random.choice(
        [
            dict(
                fp=im("bg07"),
            ),
            dict(
                fp=im("bg06"),
            ),
            dict(
                fp=im("bg08m"),
            ),
            dict(
                fp=im("bg10"),
            ),
        ]
    )
    mascot_end = dict(
        fp=im("anne"),
        M_PRIMARY_END="#e74961",
        M_BACKGROUND_END="#000000",
    )
    bg_end = dict(
        fp=im("bg00"),
    )

    data = dict(
        **_create_all_keyframes(end, skip_days=True),
        **_load_im(bg["fp"], "I1"),
        **_load_im(mascot["fp"], "I2"),
        M_PRIMARY=mascot["M_PRIMARY"],
        M_BACKGROUND=mascot["M_BACKGROUND"],
        **_load_im(bg_end["fp"], "I3"),
        **_load_im(mascot_end["fp"], "I4"),
        M_PRIMARY_END=mascot_end["M_PRIMARY_END"],
        M_BACKGROUND_END=mascot_end["M_BACKGROUND_END"],
        TITLE=title or " ",
        FINISH=finish or " ",
    )

    return _load_template(template_file, **data)


@_rt.get("/api/timer3.svg")
def get_timer3(
    end: str,
    title: str = "Auction Timer",
    finish: str = "Auction over!",
):
    template_file = DATA_DIR / "timer_template_2.html"

    im = lambda x: TIMER_DIR / (x + ".png")

    mascot = random.choice(
        [
            dict(
                fp=im("amy"),
                M_PRIMARY="#6049ab",
                M_BACKGROUND="#ffffff",
            ),
            dict(
                fp=im("pray"),
                M_PRIMARY="#58d8ff",
                M_BACKGROUND="#000000",
            ),
            dict(
                fp=im("dry"),
                M_PRIMARY="#ffe101",
                M_BACKGROUND="#000000",
            ),
        ]
    )
    bg = random.choice(
        [
            dict(
                fp=im("bg07"),
            ),
            dict(
                fp=im("bg06"),
            ),
            dict(
                fp=im("bg08m"),
            ),
            dict(
                fp=im("bg10"),
            ),
        ]
    )
    mascot_end = dict(
        fp=im("anne"),
        M_PRIMARY_END="#e74961",
        M_BACKGROUND_END="#000000",
    )
    bg_end = dict(
        fp=im("bg00"),
    )

    data = dict(
        **_create_all_keyframes(end, skip_days=True),
        **_load_im(bg["fp"], "I1"),
        **_load_im(mascot["fp"], "I2"),
        M_PRIMARY=mascot["M_PRIMARY"],
        M_BACKGROUND=mascot["M_BACKGROUND"],
        **_load_im(bg_end["fp"], "I3"),
        **_load_im(mascot_end["fp"], "I4"),
        M_PRIMARY_END=mascot_end["M_PRIMARY_END"],
        M_BACKGROUND_END=mascot_end["M_BACKGROUND_END"],
        TITLE=title or " ",
        FINISH=finish or " ",
    )

    return _load_template(template_file, **data)


def _load_template(fp: Path, **kwargs):
    template = fp.read_text()

    for k, v in kwargs.items():
        template = template.replace("%" + k + "%", str(v))

    return responses.Response(
        template,
        headers={"Content-Type": "image/svg+xml"},
    )


def _load_im(fp: Path, prefix="IMG"):
    im = Image.open(fp)
    im64 = base64.b64encode(fp.read_bytes()).decode("ascii")

    iw, ih = im.size
    cw, ch = (400, 150)
    k = min(cw / iw, ch / ih)
    w, h = iw * k, ih * k
    x = (cw - w) / 2
    y = (ch - h) / 2

    d = dict(
        D="data:image/png;base64," + im64,
        X=x,
        Y=y,
        W=w,
        H=h,
    )
    return {prefix + "_" + k: v for k, v in d.items()}


def _load_font(fp: Path):
    return base64.b64encode(fp.read_bytes()).decode("utf-8")


def _create_all_keyframes(
    end: str,
    skip_days=False,
) -> str:
    try:
        dt = datetime.datetime.fromisoformat(end)
    except Exception:
        traceback.print_exc()
        raise HTTPException(400)

    now = utcnow()
    delta: datetime.timedelta = dt - now

    rem = delta.total_seconds()
    ALL_SECONDS_LEFT = round(rem)

    if skip_days:
        DAYS_LEFT = 0
        DAYS_DELAY = 0.0
    else:
        DAYS_LEFT = floor(rem / 86400)
        rem -= DAYS_LEFT * 86400
        DAYS_DELAY = rem

    HOURS_LEFT = floor(rem / 3600)
    rem -= HOURS_LEFT * 3600
    HOURS_DELAY = rem
    hours_steps = (HOURS_LEFT or 1) if skip_days else 24

    MINUTES_LEFT = floor(rem / 60)
    rem -= MINUTES_LEFT * 60
    MINUTES_DELAY = round(rem)

    SECONDS_LEFT = round(rem)

    return dict(
        ALL_SECONDS_LEFT=ALL_SECONDS_LEFT - 1,
        DAYS_LEFT=DAYS_LEFT,
        DAYS_DELAY=DAYS_DELAY,
        HOURS_LEFT=HOURS_LEFT,
        HOURS_DELAY=HOURS_DELAY,
        MINUTES_LEFT=MINUTES_LEFT,
        MINUTES_DELAY=MINUTES_DELAY,
        SECONDS_LEFT=SECONDS_LEFT,
        DAYS_LEFT_2=DAYS_LEFT * 86400,
        KEYFRAMES_SECONDS=_create_keyframes(SECONDS_LEFT - 1, 60, "seconds"),
        KEYFRAMES_MINUTES=_create_keyframes(MINUTES_LEFT - 1, 60, "minutes"),
        KEYFRAMES_HOURS=_create_keyframes(HOURS_LEFT - 1, hours_steps, "hours"),
        KEYFRAMES_DAYS=_create_keyframes(DAYS_LEFT - 1, DAYS_LEFT or 1, "days"),
        TIMER_HIDDEN="hidden" if ALL_SECONDS_LEFT <= 0 else "",
        FINISH_SHOWN="" if ALL_SECONDS_LEFT > 0 else "shown",
        F1=_load_font(TIMER_DIR / "timer_font.otf"),
        F2=_load_font(TIMER_DIR / "timer_font_2.ttf"),
    )


def _create_keyframes(start: int, steps: int, name: str) -> str:
    result = f"@keyframes countdown-{name}" + " {"

    for i in range(steps):
        pct = (100 / steps) * i
        content = start - i if start - i >= 0 else steps + start - i
        result += f'{pct:.2f}%{{content: "{content:02d}"}}'

    last = start - steps + 1 if start - steps + 1 >= 0 else start + 1
    result += f'100%{{content:"{last:02d}"}}'
    result += "}"
    return result
