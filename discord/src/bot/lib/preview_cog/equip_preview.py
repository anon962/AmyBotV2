from server.utils.parse import price_to_int, int_to_price
from math import ceil
import re
import traceback
from dataclasses import dataclass

import requests
import tomli
import yarl

from config.paths import CONFIG_DIR


@dataclass
class EquipLink:
    is_expanded: bool

    eid: int
    key: str
    is_isekai: bool


def extract_equip_links(text: str):
    return _extract_links(text) + _extract_legacy_links(text)


def generate_equip_preview(
    links: list[EquipLink],
    prefer_percentiles=False,
    blame: str = "",
) -> tuple[list[str], bool]:
    config = tomli.loads((CONFIG_DIR / "preview_config.toml").read_text())

    with_info = []
    for l in links:
        d = _fetch_equip_info(
            config["equip"]["api_url"], l.eid, l.key, l.is_isekai, blame
        )
        with_info.append(dict(link=l, info=d))

        if d is None:
            return [], True

    try:
        previews = []
        for d in with_info:
            if d["link"].is_expanded:
                previews.append(
                    _format_expanded_equip_preview(
                        config,
                        d["info"],
                        prefer_percentiles=prefer_percentiles,
                    ),
                )
            else:
                previews.append(
                    _format_terse_equip_preview(
                        config,
                        d["info"],
                        prefer_percentiles=prefer_percentiles,
                    )
                )
    except Exception:
        traceback.print_exc()
        return [], True

    return previews, False


def _extract_links(text: str) -> list[EquipLink]:
    # http://hentaiverse.org/equip/123487856/579b582136
    matches = re.findall(
        r"(<?)(!?)[^\s]*hentaiverse\.org/(isekai/)?equip/(\d+)/([A-Za-z\d]{10})", text
    )

    parsed = [
        EquipLink(
            bool(is_expanded),
            int(eid),
            key,
            bool(is_isekai),
        )
        for is_hidden, is_expanded, is_isekai, eid, key in matches
        if not is_hidden
    ]

    return parsed


def _extract_legacy_links(text: str) -> list[EquipLink]:
    # http://hentaiverse.org/pages/showequip.php?eid=123487856&key=579b582136
    candidates = re.findall(r"(<?)(!?)([^\s]*hentaiverse\.org/[^\s]+)", text)

    matches = []
    for is_hidden, is_expanded, raw_link in candidates:
        if is_hidden:
            continue

        url = yarl.URL(raw_link)

        raw_eid = url.query.get("eid")
        if not raw_eid:
            continue

        try:
            eid = int(raw_eid)
        except ValueError:
            continue

        key = url.query.get("key")
        if not key:
            continue

        parts = [p.lower() for p in parts]
        is_isekai = "isekai" in parts

        matches.append(
            EquipLink(
                bool(is_expanded),
                int(eid),
                key,
                is_isekai,
            )
        )

    return matches


def _fetch_equip_info(api_url: str, eid: int, key: str, is_isekai: bool, blame: str):
    resp = requests.get(
        f"{api_url}/equip?eid={eid}&key={key}&is_isekai={is_isekai}",
        headers={"X-Forwarded-For": blame},
    )

    if resp.status_code == 200:
        return resp.json()
    else:
        return None


def _format_terse_equip_preview(
    config: dict,
    info: dict,
    prefer_percentiles: bool,
):
    cfg = config["equip"]["terse"]

    # use_legendary_ranges = config["equip"]["use_legendary_ranges"]
    # if use_legendary_ranges and not info["is_beta"]:
    #     percentiles = info["calculations"]["legendary_percentiles"]
    # else:
    percentiles = info["calculations"]["percentiles"]

    stats_to_show: list[list[str]] = []
    for eq, stat_paths in cfg["required_stats"].items():
        words = eq.split(" ")
        is_match = all(w in info["name"].lower() for w in words)
        if is_match:
            stats_to_show.extend(stat_paths)

    for cat, by_cat in percentiles.items():
        for name, p in by_cat.items():
            if p is None:
                continue

            path = [cat, name]
            if path in stats_to_show:
                continue

            is_negative = path in cfg["negative_stats"]

            if not is_negative and p >= cfg["min_percentile"]:
                stats_to_show.append(path)
            elif is_negative and p <= (100 - cfg["min_percentile"]):
                stats_to_show.append(path)

    stat_strs = []
    # stat_strs.append(f"Avg {info['calculations']['upgrade']['average_stat']:.0f}")

    avg = info["calculations"]["fusion"]["average_stat"]
    for path in stats_to_show:
        name = _find_abbrv(config, path) or path[-1]
        p = _get_percentile(percentiles, path[0], path[1])

        if path[0] == "weapon_damage" and info["weapon_damage"]["Attack Damage"]:
            base = info["weapon_damage"]["Attack Damage"]["base"]
        else:
            base = info["stats"].get(path[0], dict()).get(path[1], dict()).get("base")

        if base is not None and not prefer_percentiles:
            stat_strs.append(f"{name} {base or round(avg):.0f}")
        elif p and prefer_percentiles:
            stat_strs.append(f"{name} {round(p*100)}%")

    msg = _get_header(info)
    msg += "\n" + ", ".join(stat_strs)
    msg = f"```py\n{msg}\n```"

    return msg


def _format_expanded_equip_preview(
    config: dict,
    info: dict,
    prefer_percentiles: bool,
):
    cfg = config["equip"]["expanded"]
    use_legendary_ranges = config["equip"]["use_legendary_ranges"]

    percentiles = info["calculations"]["percentiles"]
    stats = info["stats"]

    # Bin stats-to-show
    cols = []
    seen = set()
    total = 0
    count = 0
    for col_cfg in cfg["categories"]:
        c = dict(header=col_cfg["name"], vals=[], cells=[])
        for path in col_cfg["stat_paths"]:
            p = _get_percentile(percentiles, path[0], path[1])
            if not p:
                continue

            if path[0] == "weapon_damage" and info["weapon_damage"]["Attack Damage"]:
                base = info["weapon_damage"]["Attack Damage"]["base"]
            else:
                base = stats.get(path[0], dict()).get(path[1], dict()).get("base")

            if base is None:
                continue

            if base > 0:
                total += base
                count += 1

            name = _find_abbrv(config, path) or path[-1]
            c["vals"].append(
                dict(
                    name=name,
                    p=p,
                    base=base,
                )
            )

            seen.add(tuple(path))

        cols.append(c)

    other_col: dict = dict(header="Other", vals=[], cells=[])
    for cat, by_cat in percentiles.items():
        for st, p in by_cat.items():
            # if p is None:
            #     continue

            if (cat, st) in seen:
                continue

            if cat == "weapon_damage" and info["weapon_damage"]["Attack Damage"]:
                base = info["weapon_damage"]["Attack Damage"]["base"]
            else:
                base = stats[cat][st]["base"]

            name = _find_abbrv(config, [cat, st]) or st
            other_col["vals"].append(
                dict(
                    name=name,
                    p=p,
                    base=base or info["calculations"]["fusion"]["average_stat"],
                )
            )
    cols.append(other_col)
    cols = [c for c in cols if len(c["vals"])]

    # Right-justify the percents (not necessarily the stat names)
    #    9% Pmit
    #   56% INT
    #   62% WIS
    for col in cols:
        xs = []

        for c in col["vals"]:
            if not prefer_percentiles and c["base"]:
                xs.append(f'{round(c["base"])}' if c["base"] is not None else "???")
            elif prefer_percentiles and c["p"]:
                xs.append(f'{round(c["p"]*100)}%' if c["p"] is not None else "???")

        max_width = max(len(x) for x in xs)
        col["cells"] = [
            f"{x:>{max_width}} {c['name']}" for x, c in zip(xs, col["vals"])
        ]

    # Format table
    hr_char = "-"
    vr_char = "|"
    padding = 1
    corner_char = "+"
    num_cols = len(cols)
    num_rows = max(len(c["cells"]) for c in cols)  # excludes header row

    col_widths = [
        max(max(len(cell) for cell in col["cells"]), len(col["header"])) for col in cols
    ]
    padding_str = " " * padding

    # width = content_width + padding_width + col_divider_width + table_border_width
    width = sum(col_widths) + (num_cols * 2 * padding) + (num_cols - 1) + 2
    height = num_rows + 3

    # "----------"
    hr = hr_char * width
    # "  ------  "
    hr = " " * (padding + 1) + hr[padding + 1 : -padding - 1] + " " * (padding + 1)
    # "+ ------ +"
    hr = corner_char + hr[1:-1] + corner_char

    rows: list[str] = [hr]

    header_row = []
    for col, w in zip(cols, col_widths):
        header_row.append(f'{col["header"]:<{w}}')
    header_row = (padding_str + vr_char + padding_str).join(header_row)
    header_row = vr_char + padding_str + header_row + padding_str + vr_char
    rows.append(header_row)

    rows.append(hr)

    for y in range(num_rows):
        stat_row = []
        for x in range(num_cols):
            col = cols[x]
            w = col_widths[x]

            cell = col["cells"][y] if y < len(col["cells"]) else ""
            cell = f"{cell:<{w}}"
            stat_row.append(cell)

        stat_row = (padding_str + vr_char + padding_str).join(stat_row)
        stat_row = vr_char + padding_str + stat_row + padding_str + vr_char
        rows.append(stat_row)

    rows.append(hr)

    # avg_str = f"{avg:.0f} Average"
    # rows.append(f"{vr_char} {avg_str}{' ' * (width-len(avg_str)-4)} {vr_char}")
    # rows.append(hr)

    # Add header and codeblock wrapping
    msg = _get_header(info)
    msg += "\n" + "\n".join(rows)
    msg = f"```py\n{msg}\n```"

    return msg


def _find_abbrv(config: dict, stat_path: list[str]):
    return next(
        (
            x["alias"]
            for x in config["equip"]["abbreviations"]
            if x["stat_path"] == stat_path
        ),
        None,
    )


def _get_percentile(percentiles: dict, cat: str, stat: str) -> float | None:
    return percentiles.get(cat, dict()).get(stat, None)


def _get_header(info: dict):
    """
    @ Whatever nickname
    # (Legendary Charged Phase Gloves of Heimdall)
    # Level 500 • Tradeable • Owned by hujiko555
    """

    lines = []

    name: str = info["name"]
    if name.lower() == name:
        name = _capitalize_name(name)

    if info["alt_name"]:
        alt_name: str = info["alt_name"]
        if alt_name.lower() == alt_name:
            alt_name = _capitalize_name(alt_name)

        # @ Whatever nickname
        # # (Legendary Cobalt Power Gauntlets of Slaughter)
        lines.append(f"@ {alt_name}")
        lines.append(f"# ({name})")
    else:
        # @ Legendary Cobalt Power Gauntlets of Slaughter
        lines.append(f"@ {name}")

    # Level 196 • Tradeable
    if not info["level"] == "Soulbound":
        status = "Soulbound"
    if not info["level"] == "Unassigned":
        status = "Unassigned"
    elif info["is_tradeable"]:
        status = f'Level {info["level"]} • Tradeable'
    else:
        status = f'Level {info["level"]} • Untradeable'
    status += f" • Owned by {info['owner']['name']}"
    lines.append(f"# {status}")

    # Dropped by cheekyjtx • Owned by cheekyjtx
    if info["owner"].get("source_name"):
        # status2 = f"Generated for [{info['owner']['source_name']}]"
        # if info["owner"]["source_mob"]:
        #     status2 += f" by [{info['owner']['source_mob']}]"
        # status2 += f" on {info['owner']['date']}"
        status2 = f"{info['owner']['source_name']}"
        if info["owner"]["source_mob"]:
            status2 += f" • {info['owner']['source_mob']}"
        status2 += f" • {info['owner']['date']}"
        lines.append(f"# {status2}")

    # Avg 189 • 6~12 Fusions Left (15~30m)
    f = info["calculations"]["fusion"]
    stat_summary = f"# {f['average_stat']:.0f} Avg"
    is_legendary = info["name_parts"]["tier"] == "Legendary"
    is_super_peerless = (
        info["name_parts"]["tier"] == "Peerless" and f["average_stat"] > 200
    )
    if is_legendary or is_super_peerless:
        rem_fusions_min = ceil(f["total_rem"] / (2 * f["num_stats"]))
        rem_fusions_max = ceil(f["total_rem"] / (f["num_stats"]))
        stat_summary += f" • {rem_fusions_min}~{rem_fusions_max} Fusions Left"
        if f["min_cost"] and f["max_cost"]:
            min_cost_rounded = round(
                f["min_cost"] / 10**6, None if f["min_cost"] > 1 else 1
            )
            max_cost_rounded = round(
                f["max_cost"] / 10**6, None if f["max_cost"] > 1 else 1
            )
            stat_summary += f" ({min_cost_rounded}~{max_cost_rounded}m)"

    lines.append(stat_summary)

    return "\n".join(lines)


def _capitalize_name(name: str):
    words = name.split()

    new_words = []
    for w in words:
        if w not in ["of", "the"]:
            new_words.append(w.capitalize())
        else:
            new_words.append(w)

    return " ".join(new_words)
