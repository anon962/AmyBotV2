import statistics
from server.utils.html import search_or_raise
from server.utils.json_cache import JsonCache
from config.paths import DATA_DIR
import re
import time
import json
from pathlib import Path
from tqdm import tqdm
import requests

TMP_UPGRADE_DIR = DATA_DIR / "tmp_upgrade"


def main():
    cache = scrape()
    search(cache)
    # scrape_statfuse(cache)
    # wts(cache)


def wts(cache):
    groups: list[dict] = [
        dict(
            name="1H",
            patt=r"one-handed",
            exclude=[r"ethereal.*slaughter"],
        ),
        dict(
            name="2H",
            patt=r"two-handed",
            exclude=[r"ethereal.*slaughter"],
        ),
        # dict(
        #     name="Shield",
        #     patt=r"shield",
        #     exclude=[],
        # ),
        dict(
            name="Staff",
            patt=r"staff",
            exclude=[
                r"(hallowed|demonic|fiery|arctic|shocking|tempestuous) (willow|oak).*(focus|destr)",
                r"hallowed katalox staff of heimd",
                r"demonic katalox staff of fenr",
                r"(fiery|arctic|shocking|tempestuous) (redwood).*(elemental)",
            ],
        ),
        dict(
            name="Cloth",
            patt=r"cotton",
            exclude=[
                r"charged.*(demon|heaven|elemental)",
            ],
        ),
        dict(
            name="Phase",
            patt=r"phase",
            exclude=[
                r"(charged|mystic|radiant).*(fenr|heimd|surtr|nifl|freyr|mjol)",
            ],
        ),
        dict(
            name="Leather",
            patt=r"leather",
            exclude=[],
        ),
        dict(
            name="Shade",
            patt=r"shade",
            exclude=[
                "(savage|agile).*(fleet|shadow|arcanist)",
            ],
        ),
        dict(
            name="Plate",
            patt=r" plate",
            exclude=[],
        ),
        dict(
            name="Power",
            patt=r"power",
            exclude=[
                "(savage|mithril).*(balance|slaughter)",
            ],
        ),
    ]

    for g in groups:
        matched = []
        for eq in cache.values():
            try:
                if eq["d"]["name_parts"]["tier"] != "Legendary":
                    continue

                if not any(
                    re.search(ex, eq["d"]["name"], flags=re.IGNORECASE)
                    for ex in g["exclude"]
                ):
                    continue

                by_name = re.search(g["patt"], eq["d"]["name"], flags=re.IGNORECASE)
                by_cat = re.search(g["patt"], eq["d"]["category"], flags=re.IGNORECASE)
                if by_name or by_cat:
                    matched.append(eq)
            except Exception:
                pass

        def agg(eq):
            return [
                x["base"]
                for stats in eq["d"]["stats"].values()
                for x in stats.values()
                if x["base"] > 0
            ]

        matched.sort(
            key=lambda eq: statistics.median(agg(eq)) + statistics.mean(agg(eq)),
            reverse=True,
        )
        # matched = [
        #     x
        #     for x in matched
        #     if statistics.median(agg(x)) > 186 and statistics.median(agg(x)) > 193
        # ]
        matched = [x for x in matched if x or statistics.median(agg(x)) > 193]

        print("### " + g["name"] + f" ({len(matched):,})")
        for eq in matched:
            bases = agg(eq)
            median = statistics.median(bases)
            mean = statistics.mean(bases)

            print(
                "`" + "med=" + format(median, ".0f"),
                "avg=" + format(mean, ".1f"),
                "min=" + format(min(bases), ".0f") + "`",
                # to_data_link(eq),
                f"""[{eq["d"]["name"]}](https://hentaiverse.org/equip/{eq['eid']}/{eq['key']})""",
                "  ",
            )
        # print(",".join(str(eq["eid"]) for eq in matched))

        print()


def search(cache):
    patt = r"Legendary.*Cotton Shoes"

    macc = (
        lambda eq: eq["d"]["stats"]
        .get("misc", dict())
        .get("Magic Accuracy", dict())
        .get("base", 0)
    )
    agility = (
        lambda eq: eq["d"]["stats"]
        .get("Primary Attributes", dict())
        .get("Agility", dict())
        .get("base", 0)
    )

    matched = []
    for eq in cache.values():
        if "level" not in eq["d"]:
            continue

        if eq["d"]["level"] == "Soulbound":
            continue

        if macc(eq) < 185 or agility(eq) < 185:
            continue

        try:
            if re.search(patt, eq["d"]["name"]):
                matched.append(eq)
        except Exception:
            print(
                "error:",
                to_data_link(eq),
            )

    matched.sort(key=lambda eq: eq["d"]["calculations"]["upgrade"]["average_stat"])

    matched.sort(key=lambda eq: macc(eq) + agility(eq))
    for eq in matched:
        bases = [
            x["base"]
            for stats in eq["d"]["stats"].values()
            for x in stats.values()
            if x["base"] > 0
        ]
        median = statistics.median(bases)
        mean = statistics.mean(bases)

        print(
            # format(mean, ".1f"),
            # format(median, ".0f"),
            format(macc(eq), ".0f"),
            format(agility(eq), ".0f"),
            # format(eq["d"]["calculations"]["upgrade"]["average_stat"], ".1f"),
            format(eq["d"]["calculations"]["upgrade"]["num_stats"]),
            eq["d"]["name"],
            # to_data_link(eq),
            # f"https://hentaiverse.org/equip/{eq['eid']}/{eq['key']}",
            eq["eid"],
            # eq["d"]["level"] == "Soulbound",
        )

        # print(
        #     "\n" + format(eq["d"]["calculations"]["upgrade"]["average_stat"], ".1f"),
        #     f"""=HYPERLINK("https://hentaiverse.org/equip/{eq['eid']}/{eq['key']}", "{eq['d']['name']}")""",
        #     f"""dict(eid="{eq['eid']}", key="{eq['key']}")""",
        # )
    print(",".join([eq["eid"] for eq in matched[-20:]]))


def scrape_statfuse(cache):
    targets = [
        # # rapiers
        # dict(eid="252582771", key="ae68b79e91"),  # 177
        # dict(eid="293975583", key="39ca3e4208"),  # 183
        # dict(eid="302765419", key="d7e2f45eac"),  # 184
        # dict(eid="285039814", key="464bae99e5"),  # 184
        # dict(eid="284935193", key="d8c02fba43"),  # 184.1
        # dict(eid="295453889", key="6045617edd"),  # 185.4
        # # dict(eid="292101112", key="2ec0f1aa7d"), # 186
        # dict(eid="302633329", key="aa90e2e1d2"),  # 187
        # dict(eid="270598848", key="295a5e901a"),  # 187
        # # dict(eid="310828471", key="ad7e7ab0fe"), # 188
        # # dict(eid="302499658", key="4be9fd6087"), # 189
        # # dict(eid="302437238", key="c35c1fd577"), # 192
        # dict(eid="290641351", key="e26ba37606"),  # 194
        #
        # # phase pants
        # dict(eid="312215127", key="d53b47ecb6"),  # 185
        # dict(eid="237426364", key="b1d73ea89a"),  # 185.9
        # dict(eid="273950101", key="cbc2c9076a"),  # 186
        # dict(eid="311170649", key="48b7f39c53"),  # 188
        # dict(eid="308089301", key="5aa1df16af"),  # 191
        # dict(eid="283869508", key="3bbdc30b2c"),  # 194.1
        #
        # # phase cap
        # dict(eid="291563493", key="46c1822ec3"),  # 187.4
        # dict(eid="180469483", key="92cd7b5865"),  # 188.4
        # dict(eid="287636910", key="4ba4b79702"),  # 189.1
        # dict(eid="275588376", key="d48fa5a357"),  # 191.8
        # dict(eid="273350660", key="6c0b006bde"),  # 192.6
        #
        # # cotton cap
        # dict(eid="311795223", key="d041525e8f"),
        # dict(eid="190022537", key="13742af887"),
        # dict(eid="284978705", key="e3a415be4a"),
        # dict(eid="285200818", key="e12868d7d3"),
        #
        # # cotton
        # dict(eid="285816443", key="cdd0ee2e23"),
        # dict(eid="291518940", key="ac381b62ff"),
        # dict(eid="283723221", key="73a6d031c9"),
        # dict(eid="287364990", key="498c1001ac"),
        #
        # # leather / shade / power / plate
        # dict(eid="312304012", key="cf513ca763"),
        # dict(eid="312251359", key="c4bef00e66"),
        # dict(eid="312195869", key="9f98a1eb1c"),
        # dict(eid="312257424", key="6a7caf0b4d"),
        #
        # 1h (minus dagger) + 2h longsword
        dict(eid="312227789", key="97b2f5d582"),
        dict(eid="312181544", key="84291b00f2"),
        dict(eid="310832586", key="deb9102a36"),
        dict(eid="312222799", key="2e7dcf9d91"),
        dict(eid="312129925", key="0054e26369"),
    ]

    sf_cache = JsonCache(
        TMP_UPGRADE_DIR / "statfuse_html.json",
        default=dict(),
    )
    sf_data = sf_cache.load()

    for tgt in tqdm(targets, desc="fetching fusion pages..."):
        if tgt["eid"] not in sf_data:
            resp = requests.get(
                f"https://hentaiverse.org/?s=Bazaar&ss=am&screen=statfuse&upgrade_eqid={tgt['eid']}",
                headers=dict(
                    Cookie="sidebar_state=false; ipb_member_id=3950842; ipb_pass_hash=e6245eae7bfd55942aa4b32b1a7cb9a7"
                ),
            )
            sf_data[tgt["eid"]] = resp.text
            sf_cache.dump(sf_data)
            time.sleep(1)

    for tgt in targets:
        d = cache[tgt["eid"]]["d"]

        print()
        print(
            tgt["eid"],
            format(d["calculations"]["upgrade"]["average_stat"], ".1f"),
            d["calculations"]["upgrade"]["num_stats"],
            d["name"],
        )
        stats = [
            (n, s["base"]) for cat, ns in d["stats"].items() for n, s in ns.items()
        ]
        print(
            "\t"
            + ", ".join(
                f"{n}={base:.0f}"
                for n, base in sorted(stats, key=lambda kv: kv[1], reverse=True)
            )
        )

        eqitems = eval(
            search_or_raise("const eqitems=(.*?);", sf_data[tgt["eid"]]).groups()[0]
        )
        itemdata = eval(
            search_or_raise("const itemdata=(.*?);", sf_data[tgt["eid"]]).groups()[0]
        )

        credit_costs = dict()
        costs = dict()
        for eid, item in eqitems.items():
            if "Peerless" in item["t"]:
                continue

            bonus_stats = sum(stat["boost"] for stat in item["s"].values())

            #  {"60201":{"n":"Binding of Slaughter","c":50},"60202":{"n":"Binding of Balance","c":208}}
            visible_costs = dict()
            other_costs = dict()
            for bndid, qty in item["m"].items():
                bndid = int(bndid)

                data = itemdata[str(bndid)]
                if not (60201 <= bndid <= 60239):
                    visible_costs[data["n"]] = data["c"]
                else:
                    other_costs[data["n"]] = data["c"]

                if "Binding" in data["n"]:
                    continue
                costs.setdefault(data["n"], dict())
                costs[data["n"]].setdefault(bonus_stats, set())
                costs[data["n"]][bonus_stats].add(qty)

            credit_costs.setdefault(bonus_stats, set())
            credit_costs[bonus_stats].add(item["c"] / 1000)

        fmt = lambda bonus_costs: " / ".join(
            [
                f"{bonus}={list(costs)[0] if len(costs) == 1 else str(costs)}"
                for bonus, costs in sorted(bonus_costs.items(), key=lambda kv: kv[0])
            ]
        )

        absolute_min_bonus = d["calculations"]["upgrade"]["num_stats"]
        absolute_max_bonus = absolute_min_bonus * 2

        def normalize(counts):
            min_bonus = min(counts.keys())
            min_bonus_cost = min(counts[min_bonus])
            max_bonus = max(counts.keys())
            max_bonus_cost = max(counts[max_bonus])

            if max_bonus != min_bonus:
                decrement = (min_bonus_cost - max_bonus_cost) / (max_bonus - min_bonus)
            else:
                decrement = -999

            absolute_min_bonus_cost = (
                min_bonus_cost + (min_bonus - absolute_min_bonus) * decrement
            )
            absolute_max_bonus_cost = (
                absolute_min_bonus_cost
                - (absolute_max_bonus - absolute_min_bonus) * decrement
            )

            return absolute_min_bonus_cost, absolute_max_bonus_cost, decrement

        print("\n\tCredits")
        print("\t\t" + fmt(credit_costs))
        absolute_min_bonus_cost, absolute_max_bonus_cost, decrement = normalize(
            credit_costs
        )
        print(
            f"\t\t{absolute_min_bonus}={absolute_min_bonus_cost} / {absolute_max_bonus}={absolute_max_bonus_cost} / decrement={decrement}"
        )

        print()
        for item, counts in costs.items():
            print(f"\n\t{item}")
            print("\t\t" + fmt(counts))
            absolute_min_bonus_cost, absolute_max_bonus_cost, decrement = normalize(
                counts
            )
            print(
                f"\t\t{absolute_min_bonus}={absolute_min_bonus_cost} / {absolute_max_bonus}={absolute_max_bonus_cost} / decrement={decrement}"
            )


def wtf(cache):
    patt = r"Legendary (?!Mystic|Charged|Radiant).*"

    dist_avg = []
    dist_all = []

    matched = []
    for eq in cache.values():
        try:
            if re.search(patt, eq["d"]["name"]):
                matched.append(eq)
        except Exception:
            print(
                "error:",
                to_data_link(eq),
            )

    matched.sort(key=lambda eq: eq["d"]["calculations"]["upgrade"]["average_stat"])
    for eq in matched:
        print(
            format(eq["d"]["calculations"]["upgrade"]["average_stat"], ".1f"),
            format(eq["d"]["calculations"]["upgrade"]["num_stats"]),
            eq["d"]["name"],
            to_data_link(eq),
        )

    for eq in matched:
        has_weird = False
        for group in eq["d"]["stats"].values():
            for stat in group.values():
                if stat["base"] > 0:
                    dist_all.append(stat["base"])
                if stat["base"] == 199:
                    has_weird = True

        if not has_weird:
            dist_avg.append(eq["d"]["calculations"]["upgrade"]["average_stat"])

    weird_value = 199
    weird = []
    weird_by_name = dict()
    total_weird = 0
    for eq in matched:
        weird_count = 0
        for group_name, group in eq["d"]["stats"].items():
            for stat_name, stat in group.items():
                k = "/".join(
                    [
                        eq["d"]["name_parts"]["type"].split()[0],
                        # eq["d"]["name_parts"]["prefix"],
                        # eq["d"]["name_parts"]["suffix"],
                        group_name,
                        stat_name,
                    ]
                )
                weird_by_name.setdefault(k, dict(count=0, total=0, links=[]))
                weird_by_name[k]["total"] += 1

                if stat["base"] == weird_value:
                    weird_count += 1
                    total_weird += 1
                    weird_by_name[k]["count"] += 1
                    weird_by_name[k]["links"].append(to_data_link(eq))

        if weird_count > 0:
            eq["d"]["weird_count"] = weird_count
            weird.append(eq)

    weird.sort(key=lambda eq: eq["d"]["name_parts"]["type"])
    for eq in weird:
        print(eq["d"]["weird_count"], eq["d"]["name"], to_data_link(eq))
    print("total weird", total_weird)

    print("total", len(matched))

    weird_by_name_items = sorted(weird_by_name.items(), key=lambda x: (x[1]["total"]))
    for name, w in weird_by_name_items:
        msg = [
            format(w["count"] / w["total"], ".3f"),
            f"({w['count']} / {w['total']})",
            name,
        ]
        # if w["count"] == 1:
        #     msg.append(w["links"][0])
        print(*msg)

    hist_avg = [0 for _ in range(170, 200 + 1)]
    for x in dist_avg:
        hist_avg[round(x - 170)] += 1
    hist_avg_str = [f"{idx + 170}\t{count}" for idx, count in enumerate(hist_avg)]
    (TMP_UPGRADE_DIR / "dist_avg").write_text("\n".join(hist_avg_str))
    # (TMP_UPGRADE_DIR / "dist_avg").write_text(
    #     "\n".join(str(x) for x in dist_avg)
    # )

    hist_all = [0 for _ in range(170, 200 + 1)]
    for x in dist_all:
        hist_all[round(x - 170)] += 1
    hist_all_str = [f"{idx + 170}\t{count}" for idx, count in enumerate(hist_all)]
    (TMP_UPGRADE_DIR / "dist_all").write_text("\n".join(hist_all_str))
    # (TMP_UPGRADE_DIR / "dist_all").write_text(
    #     "\n".join(str(x) for x in dist_all)
    # )


def scrape():
    raw = (TMP_UPGRADE_DIR / "equips").read_text()
    lines = raw.splitlines()

    equips = dict()
    eq = None
    idx = 0
    while True:
        if idx >= len(lines):
            break

        ln = lines[idx]

        if not ln and eq:
            equips[eq["eid"]] = eq
            idx += 1
            continue
        else:
            eq = dict(
                name=ln,
                eid=lines[idx + 1],
                key=lines[idx + 2],
            )
            idx += 3
            continue

    cache_file = TMP_UPGRADE_DIR / "myequips.json"
    try:
        cache = json.loads(cache_file.read_text())
    except Exception:
        cache = dict()

    for idx, (eid, eq) in tqdm(list(enumerate(equips.items()))):
        if eid in cache and "d" in cache[eid]:
            continue

        resp = requests.get(
            f'https://hvdata.gisadan.dev/equip?eid={eq["eid"]}&key={eq["key"]}'
        )
        eq["d"] = resp.json()
        cache[eid] = eq
        time.sleep(0.5)

        if idx % 10 == 0:
            cache_file.write_text(json.dumps(cache, indent=2))

    cache_file.write_text(json.dumps(cache, indent=2))

    return cache


def to_data_link(eq):
    return f"https://hvdata.gisadan.dev/equip?eid={eq['eid']}&key={eq['key']}"


main()
