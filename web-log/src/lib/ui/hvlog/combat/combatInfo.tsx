import { CombatSummary, CombatSummaryEventMap } from "@/lib/stats/combatStats"
import { AllSummaryStats } from "@/lib/summary"
import { avg, formatNumber, sortBy } from "@/lib/utils/miscUtils"
import { groupBy, sort, sum, ValueOf } from "myutils"
import { useEffect, useRef } from "react"
import { EventSummaryData } from "../eventSummary"
import { TallyTable, TallyTableProps } from "../tallyTable"
import { ActionChart } from "./actionChart"
import { HealChart } from "./healChart"

export function CombatInfo({ stats }: { stats: AllSummaryStats }) {
    return (
        <div className="combat-info p-8 overflow-auto h-full flex flex-col gap-12">
            <div className="flex gap-8">
                {MiscTable(stats)}
                {CastTable(stats)}
            </div>

            {DamageTable(stats)}

            {stats.combat.critMults.length > 0 ? CritTable(stats) : null}

            <div className="flex gap-8">
                {HealTable(stats)}
                {DebuffTable(stats)}
            </div>

            {DamageTakenTable(stats)}

            <ActionChartWrapper stats={stats} />
            <HealChartWrapper stats={stats} />
        </div>
    )
}

type CastTableData = TallyTableProps<
    { count: number; countRound: number },
    { label: string; count: number; countRound: number; uptime: number }
>

function CastTable({ meta, combat }: AllSummaryStats) {
    let rows = [] as CastTableData["rows"]

    for (const { label, data, showSub } of [
        { label: "Heals", data: combat.heal, showSub: true },
        { label: "Buffs", data: combat.buff, showSub: true },
        { label: "Debuffs", data: combat.debuff, showSub: true },
        { label: "Spells", data: combat.spell, showSub: true },
        { label: "Attacks", data: combat.attack, showSub: false },
        { label: "Skills", data: combat.skill, showSub: true },
    ]) {
        const binned = sortBy(
            [
                ...groupBy(
                    data,
                    (x: EventSummaryData<ValueOf<CombatSummaryEventMap>>) =>
                        x.key,
                ).values(),
            ].map((xs) => ({
                label: xs[0].key,
                count: xs.length,
                countRound: xs.length / (meta.round?.end ?? 1),
                uptime:
                    xs[0].key in combat.downtime
                        ? ((meta.round?.end ?? 1) -
                              (combat.downtime[xs[0].key] ?? 0)) /
                          (meta.round?.end ?? 1)
                        : -1,
            })),
            [{ fn: (r) => r.count }, { fn: (r) => r.label, reverse: true }],
        ).reverse()

        rows.push({
            label,
            value: {
                count: data.length,
                countRound: sum(binned.map((d) => d.countRound)),
            },
            subValues: showSub ? binned : undefined,
            selectable: showSub ? binned.length > 0 : false,
            disabled: binned.length === 0,
        })
    }

    // if (group.label === "Times Sparked" && subRows.length) {
    //     subRows[0].label = "Spark of Life"
    // }

    rows = sortBy(rows, [
        { fn: (r) => r.value.count },
        { fn: (r) => r.label, reverse: true },
    ]).reverse()

    const columns: CastTableData["columns"] = [
        { label: "Turns", get: (x) => x.count },
        { label: "Per Round", get: (x) => x.countRound },
    ]
    const subColumns: CastTableData["subColumns"] = [
        { label: "Spell", get: (x) => x.label, align: "left" },
        { label: "Turns", get: (x) => x.count },
        { label: "Per Round", get: (x) => x.countRound },
        {
            label: "Uptime",
            get: (x) => x.uptime,
            format: ((x: number) => (x >= 0 ? fmtPercentage(x) : "-")) as any,
            tooltip: (
                <span>
                    Percentage of rounds that were started with this action
                    ready.
                </span>
            ),
        },
    ]

    return (
        <TallyTable
            label="Actions"
            rows={rows}
            columns={columns}
            subColumns={subColumns}
            className="casts w-max"
            // hideTotal
        />
    )
}

type DamageTableData = TallyTableProps<{
    count: number
    hitCount: number
    hitCountAvg: number
    damage: number
    hitRate: number
    critRate: number | null
    killRate: number
    failRate: number | null
    resistRate: number | null
    glanceRate: number | null
    parryRate: number | null
}>

function DamageTable({ combat }: AllSummaryStats) {
    const hitData = [] as Array<{
        name: string
        count: number
        hitCount: number
        hitValues: number[]
        crits?: number
        kills: number
        fails: number
        glances?: number
        resists?: number
        parries?: number
    }>
    for (const k of Object.keys(combat) as Array<keyof CombatSummary>) {
        switch (k) {
            case "spell": {
                hitData.push(
                    ...[...groupBy(combat.spell, (x) => x.key).values()].map(
                        (casts) => {
                            const hits = casts.flatMap((x) => x.hits)
                            return {
                                name: casts[0].key,
                                count: casts.length,
                                hitCount: hits.length,
                                hitValues: hits.map((h) => h.value),
                                crits: hits.filter((h) => h.crit).length,
                                kills: hits.filter((h) => h.kill).length,
                                fails: hits.filter((h) => h.value === 0).length,
                                glances: hits.filter((h) => h.glance).length,
                                resists: hits.filter((h) => h.resist).length,
                            }
                        },
                    ),
                )
                break
            }
            case "passiveAttack":
                hitData.push(
                    ...[
                        ...groupBy(combat.passiveAttack, (x) => x.key).values(),
                    ].map((xs) => {
                        return {
                            name: xs[0].key,
                            count: xs.length,
                            hitCount: xs.length,
                            hitValues: xs.map((x) => x.damage),
                            kills: xs.filter((x) => x.kill).length,
                            fails: xs.filter((x) => x.damage === 0).length,
                        }
                    }),
                )
                break
            case "skill":
                hitData.push(
                    ...[...groupBy(combat.skill, (x) => x.key).values()].map(
                        (xs) => {
                            const hits = xs.flatMap((x) => x.hits)
                            return {
                                name: xs[0].key,
                                count: xs.length,
                                hitCount: hits.length,
                                hitValues: hits.map((h) => h.value),
                                crits: hits.filter((h) => h.crit).length,
                                kills: hits.filter((h) => h.kill).length,
                                fails: hits.filter((h) => h.value === 0).length,
                            }
                        },
                    ),
                )
                break
            case "attack": {
                const attacks: Record<string, (typeof hitData)[number]> = {}

                const increment = (
                    d2: Omit<(typeof hitData)[number], "count">,
                ) => {
                    attacks[d2.name] ??= {
                        name: d2.name,
                        count: 0,
                        hitCount: 0,
                        hitValues: [],
                        kills: 0,
                        fails: 0,
                    }
                    const d = attacks[d2.name]

                    d.count += 1
                    d.hitCount += d2.hitCount
                    d.hitValues.push(...d2.hitValues)
                    d.kills += d2.kills
                    d.fails += d2.fails
                    if (d2.crits !== undefined) {
                        d.crits ??= 0
                        d.crits += d2.crits
                    }
                    if (d2.fails !== undefined) {
                        d.fails ??= 0
                        d.fails += d2.fails
                    }
                    if (d2.glances !== undefined) {
                        d.glances ??= 0
                        d.glances += d2.glances
                    }
                    if (d2.parries !== undefined) {
                        d.parries ??= 0
                        d.parries += d2.parries
                    }
                }

                for (const x of combat.attack) {
                    const binned = [
                        ...groupBy(
                            [x.primaryHit, ...x.secondaryHits],
                            (h) => h.type,
                        ).values(),
                    ]

                    for (const hits of binned) {
                        increment({
                            name: hits[0].type,
                            hitCount: hits.length,
                            hitValues: hits.map((h) => h.value),
                            crits: hits.filter((h) => h.crit).length,
                            kills: hits.filter((h) => h.kill).length,
                            glances: hits.filter((h) => h.glance).length,
                            parries: hits.filter((h) => h.parry).length,
                            fails: hits.filter((h) => h.value === 0).length,
                        })
                    }
                }

                hitData.push(...Object.values(attacks))

                // hitData.push(
                //     ...[
                //         ...groupBy(
                //             combat.attack.flatMap((x) => [
                //                 x.primaryHit,
                //                 ...x.secondaryHits,
                //             ]),
                //             (h) => h.type,
                //         ).values(),
                //     ].map((hits) => {
                //         return {
                //             name: hits[0].type,
                //             count: hits.length, // @fixme: domino count = phit count
                //             hitCount: hits.length,
                //             hitValues: hits.map((h) => h.value),
                //             crits: hits.filter((h) => h.crit).length,
                //             kills: hits.filter((h) => h.kill).length,
                //             glances: hits.filter((h) => h.glance).length,
                //             parries: hits.filter((h) => h.parry).length,
                //         }
                //     }),
                // )
                break
            }
        }
    }

    const rows: DamageTableData["rows"] = sort(
        hitData.flatMap((x) => {
            let hitRate = 1
            hitRate -= x.fails / x.hitCount
            if (x.fails !== undefined) {
                hitRate -= x.fails / x.hitCount
            }
            if (x.glances !== undefined) {
                hitRate -= x.glances / x.hitCount
            }
            if (x.resists !== undefined) {
                hitRate -= x.resists / x.hitCount
            }
            if (x.parries !== undefined) {
                hitRate -= x.parries / x.hitCount
            }

            // Hard to tell if a cast that was always fully resisted is a spell or debuff
            // So just assume the more likely case of debuff when zero damage
            if (x.hitValues.every((v) => v === 0)) {
                return []
            }

            return [
                {
                    label: x.name,
                    value: {
                        count: x.count,
                        hitCount: x.hitCount,
                        hitCountAvg: x.hitCount / x.count,
                        damage: avg(x.hitValues),
                        hitRate,
                        critRate:
                            x.crits !== undefined ? x.crits / x.hitCount : null,
                        killRate: x.kills / x.hitCount,
                        failRate:
                            x.fails !== undefined ? x.fails / x.hitCount : null,
                        glanceRate:
                            x.glances !== undefined
                                ? x.glances / x.hitCount
                                : null,
                        resistRate:
                            x.resists !== undefined
                                ? x.resists / x.hitCount
                                : null,
                        parryRate:
                            x.parries !== undefined
                                ? x.parries / x.hitCount
                                : null,
                    },
                },
            ]
        }),
        (r) => r.value.damage * r.value.hitCount,
        true,
    )

    const totalDamage = rows.reduce(
        (acc, r) => acc + r.value.damage * r.value.hitCount,
        0,
    )

    const hasParries = hitData.some((x) => "parries" in x)
    const hasResists = hitData.some((x) => "resists" in x)

    const columnsMaybe: Array<DamageTableData["columns"][number] | null> = [
        {
            label: "Dmg",
            get: (x) => x.damage,
            format: (x) => {
                if (x >= 10_000) {
                    return `${(x / 1000).toFixed(0)}k`
                } else if (x >= 1_000) {
                    return `${(x / 1000).toFixed(1)}k`
                } else {
                    return formatNumber(x)
                }
            },
            tooltip: <span>Average damage per monster hit.</span>,
        },
        {
            label: "Count",
            get: (x) => x.count,
        },
        {
            label: "Weight",
            get: (x) => (x.damage * x.hitCount) / totalDamage,
            format: fmtPercentage,
            tooltip: <span>Percentage of total damage.</span>,
        },
        {
            label: "Target Count",
            get: (x) => x.hitCountAvg,
            format: (x) => `${x.toFixed(1)}`,
            tooltip: <span>Average number of monsters hit per cast.</span>,
        },
        {
            label: "Kill Rate",
            get: (x) => x.killRate,
            format: fmtPercentage,
            tooltip: <span>Percentage of hits that killed the target.</span>,
        },
        {
            label: "Crit Rate",
            get: (x) => x.critRate ?? -1,
            format: fmtPercentage,
        },
        // {
        //     label: "Success Rate",
        //     get: (x) => x.hitRate,
        //     format: fmtPercentage,
        //     tooltip: <span>Percentage of hits that dealt full damage.</span>,
        // },
        {
            label: "Fail Rate",
            get: (x) => x.failRate ?? -1,
            format: fmtPercentage,
            tooltip: (
                <span>
                    Percentage of hits that dealt zero damage.
                    <br />
                    (Failed both accuracy rolls or both parry / resist rolls)
                </span>
            ),
        },
        {
            label: "Glance Rate",
            get: (x) => x.glanceRate ?? -1,
            format: fmtPercentage,
        },
        hasResists
            ? {
                  label: "Partial Resists",
                  get: (x) => x.resistRate ?? -1,
                  format: fmtPercentage,
                  //   tooltip: (
                  //       <span>
                  //           Percentage of spell hits that were partially resisted.
                  //           <br />
                  //           (Failed 1 of 2 rolls.)
                  //       </span>
                  //   ),
              }
            : null,
        hasParries
            ? {
                  label: "Partial Parries",
                  get: (x) => x.parryRate ?? -1,
                  format: fmtPercentage,
                  //   tooltip: (
                  //       <span>
                  //           Percentage of hits that were partially parried.
                  //           <br />
                  //           (Failed 1 of 2 rolls.)
                  //       </span>
                  //   ),
              }
            : null,
    ]

    const columns = columnsMaybe.filter((x) => x !== null)

    return (
        <TallyTable
            label="Damage"
            rows={rows}
            columns={columns}
            className="offensive"
            rowStyle={{
                gridTemplateColumns: `minmax(20ch, 1fr) repeat(${columns.length}, minmax(6ch, 1fr))`,
            }}
            hideTotal
        />
    )
}

type MiscTableData = TallyTableProps<{
    value: string
}>

function MiscTable({ combat, meta }: AllSummaryStats) {
    const sparks = combat.spark.length
    const ponies = combat.riddlemaster.length

    const gems = combat.heal.filter((x) => x.key.includes("Gem"))
    const gemsByName = sort(
        [...groupBy(gems, (x) => x.key).values()].map((grp) => ({
            label: grp[0].key,
            count: grp.length,
        })),
        (xs) => xs.count,
        true,
    )

    const rows: MiscTableData["rows"] = [
        {
            label: "Rounds",
            value: {
                value: meta.round?.end
                    ? `${meta.round.end} / ${meta.round.max}`
                    : "1 / ???",
            },
        },
        {
            label: "Turns",
            value: {
                value: formatNumber(meta.turnIndices.length),
            },
        },
        {
            label: "SoL Triggers",
            value: {
                value: formatNumber(sparks),
            },
            disabled: sparks === 0,
        },
        {
            label: "Riddlemasters",
            value: {
                value: formatNumber(ponies),
            },
            disabled: ponies === 0,
        },
        {
            label: "Gems",
            value: {
                value: formatNumber(gems.length),
            },
            subValues: gemsByName,
            disabled: gems.length === 0,
            selectable: gems.length > 0,
        },
    ]

    const columns: MiscTableData["columns"] = [
        {
            label: "Value",
            get: (x) => 0,
            format: (_, x) => x.value, // this is awful
        },
    ]
    const subColumns: CastTableData["subColumns"] = [
        { label: "Name", get: (x) => x.label, align: "left" },
        { label: "Count", get: (x) => x.count },
    ]

    return (
        <TallyTable
            label="Misc"
            rows={rows}
            columns={columns}
            subColumns={subColumns}
            className="misc w-max"
            hideTotal
        />
    )
}

type DebuffTableData = TallyTableProps<{
    count: number
    hitCount: number
    hitCountAvg: number
    hitRate: number
    missRate: number
    partialResistRate: number
    resistRate: number
}>

function DebuffTable({ combat }: AllSummaryStats) {
    const rows: DebuffTableData["rows"] = sort(
        [...groupBy(combat.debuff, (x) => x.key).values()].map((casts) => {
            const hits = sum(casts.map((cast) => cast.hitCount))
            const partialResists = sum(
                casts.map((cast) => cast.partialResistCount),
            )
            const resists = sum(casts.map((cast) => cast.resistCount))
            const misses = sum(casts.map((cast) => cast.missCount))
            const total = hits + misses + partialResists + resists

            return {
                label: casts[0].key,
                value: {
                    count: casts.length,
                    hitCount: hits,
                    hitCountAvg: hits / casts.length,
                    hitRate: hits / total,
                    partialResistRate: partialResists / total,
                    resistRate: resists / total,
                    missRate: misses / total,
                },
                selectable: false,
                disabled: false,
            }
        }),
        (r) => r.value.count,
    )

    const columns: DebuffTableData["columns"] = [
        {
            label: "Casts",
            get: (x) => x.count,
        },
        {
            label: "Target Count",
            get: (x) => x.hitCountAvg,
            format: (x) => `${x.toFixed(1)}`,
            tooltip: <span>Average number of monsters hit per cast.</span>,
        },
        // {
        //     label: "Misses",
        //     get: (x) => x.missRate,
        //     format: (x) => `${(100 * x).toFixed(2)}%`,
        // },
        {
            label: "Partial\nResists",
            get: (x) => x.partialResistRate,
            format: (x) => `${(100 * x).toFixed(2)}%`,
        },
        {
            label: "Resists",
            get: (x) => x.resistRate,
            format: (x) => `${(100 * x).toFixed(2)}%`,
        },
    ]

    return rows.length ? (
        <TallyTable
            label="Debuffs"
            rows={rows}
            columns={columns}
            className="debuffs w-max max-w-[50%]"
            hideTotal
        />
    ) : (
        <></>
    )
}

type HealTableData = TallyTableProps<
    {
        count: number
        value: number
    },
    {
        label: string
        count: number
        value: number
    }
>

function HealTable({ combat }: AllSummaryStats) {
    const newRow = (label: string) =>
        ({
            label,
            disabled: false,
            selectable: true,
            value: {
                count: 0,
                value: 0,
            },
            subValues: [],
        }) as HealTableData["rows"][number]

    const rowMap = {
        hpA: newRow("HP (active)"),
        hpP: newRow("HP (passive)"),
        mpA: newRow("MP (active)"),
        mpP: newRow("MP (passive)"),
        spA: newRow("SP (active)"),
        spP: newRow("SP (passive)"),
    } as const

    function add(type: keyof typeof rowMap, label: string, values: number[]) {
        const total = sum(values)
        rowMap[type].subValues!.push({
            label,
            count: values.length,
            value: total,
        })
        rowMap[type].value.count += values.length
        rowMap[type].value.value += total
    }

    for (const [type, key, data] of [
        ["hpA", "health", combat.heal],
        ["mpA", "magic", combat.heal],
        ["spA", "spirit", combat.heal],
        ["hpP", "health", combat.passiveHeal],
        ["mpP", "magic", combat.passiveHeal],
        ["spP", "spirit", combat.passiveHeal],
    ] as const) {
        for (const source of [...groupBy(data, (x) => x.key).values()]) {
            if (source.some((x) => x[key] > 0)) {
                add(
                    type,
                    source[0].key,
                    source.map((x) => x[key]),
                )
            }
        }
    }

    const rows = Object.values(rowMap)
    for (const row of rows) {
        row.disabled = row.subValues!.length === 0
        row.selectable = row.subValues!.length > 0
        row.subValues = sort(row.subValues!, (r) => r.value, true)
    }

    const columns: HealTableData["columns"] = [
        {
            label: "Value",
            get: (x) => x.value,
        },
        {
            label: "Count",
            get: (x) => x.count,
        },
    ]

    const subColumns: HealTableData["subColumns"] = [
        {
            label: "Name",
            get: (x) => x.label,
        },
        {
            label: "Value",
            get: (x) => x.value,
        },
        {
            label: "Count",
            get: (x) => x.count,
        },
    ]

    return (
        <TallyTable
            label="Heals"
            rows={rows}
            columns={columns}
            subColumns={subColumns}
            className="heals w-max"
            hideTotal
        />
    )
}

function HealChartWrapper({ stats }: { stats: AllSummaryStats }) {
    const { meta, combat, indexMap } = stats

    const chart = new HealChart(combat, indexMap, meta.round?.end ?? 1)
    const el = chart.render()

    const container = useRef<HTMLDivElement>(null)

    useEffect(() => {
        el.remove()
        container?.current?.appendChild(el)
        return () => el.remove()
    }, [el, container.current])

    return (
        <div className="flex flex-col">
            <h1 className="text-base font-bold">Heals</h1>
            <span className="text-sm text-muted-foreground py-1">
                Red tick marks denote Spark of Life triggers.
            </span>

            <div ref={container} className="w-full flex"></div>
        </div>
    )
}

function ActionChartWrapper({ stats }: { stats: AllSummaryStats }) {
    const { meta, combat, indexMap } = stats

    const chart = new ActionChart(combat, meta, meta.round?.end ?? 1, indexMap)
    const el = chart.render()

    const container = useRef<HTMLDivElement>(null)

    useEffect(() => {
        el.remove()
        container?.current?.appendChild(el)
        return () => el.remove()
    }, [el, container.current])

    return (
        <div className="flex flex-col">
            <h1 className="text-base font-bold">Actions</h1>
            <span className="text-sm text-muted-foreground py-1">
                Red tick marks denote Spark of Life triggers. Averaged over{" "}
                {(meta.round?.end ?? 1) > 300 ? 30 : 10} rounds.
            </span>

            <div ref={container} className="w-full flex"></div>
        </div>
    )
}

function fmtPercentage(x: number) {
    if (x < 0) {
        return "-"
    }

    const p = x * 100
    if (p < 0.1) {
        return "0%"
    } else if (p < 10) {
        return `${p.toFixed(1)}%`
    } else {
        return `${p.toFixed(0)}%`
    }
}

type DamageTakenData = TallyTableProps<
    CombatSummary["damageTaken"][string] & {
        damageTotal: number
    },
    {
        label: string
        damageTotal: number
    }
>

function DamageTakenTable({ meta, combat }: AllSummaryStats) {
    const rows: DamageTakenData["rows"] = sort(
        Object.entries(combat.damageTaken).map(([k, v]) => ({
            label: k,
            value: {
                ...v,
                damageTotal: sum(Object.values(v.types)),
            },
            subValues: sort(
                Object.entries(v.types).map(([k, v]) => ({
                    label: k,
                    damageTotal: v,
                })),
                (r) => r.damageTotal,
                true,
            ),
            selectable: true,
        })),
        (r) => r.value.damageTotal,
        true,
    )

    const damageTotalTotal = sum(rows.map((r) => r.value.damageTotal))

    const columns: DamageTakenData["columns"] = [
        {
            label: "Per Round",
            get: (x) => x.damageTotal / (meta.round?.end ?? 1),
            format: (x) => {
                if (x >= 10_000) {
                    return `${(x / 1000).toFixed(0)}k`
                } else if (x >= 1_000) {
                    return `${(x / 1000).toFixed(1)}k`
                } else {
                    return formatNumber(x)
                }
            },
            tooltip: <span>Average damage taken per round.</span>,
        },
        {
            label: "Per Hit",
            get: (x) => x.damageTotal / x.hitCount,
            format: (x) => {
                if (x >= 10_000) {
                    return `${(x / 1000).toFixed(0)}k`
                } else if (x >= 1_000) {
                    return `${(x / 1000).toFixed(1)}k`
                } else {
                    return formatNumber(x)
                }
            },
            tooltip: <span>Average damage taken per hit.</span>,
        },
        {
            label: "Hits",
            get: (x) => x.hitCount,
        },
        {
            label: "Weight",
            get: (v) => v.damageTotal / damageTotalTotal,
            format: fmtPercentage,
            tooltip: <span>Percentage of total damage taken.</span>,
        },
        {
            label: "C.",
            get: (x) => x.crits / x.hitCount,
            format: fmtPercentage,
            tooltip: <span>Critical hits.</span>,
        },
        {
            label: "G.",
            get: (x) => x.glances / x.hitCount,
            format: fmtPercentage,
            tooltip: <span>Glances.</span>,
        },
        {
            label: "E.",
            get: (x) => x.evades / x.hitCount,
            format: fmtPercentage,
            tooltip: <span>Evades.</span>,
        },
        {
            label: "P.P.",
            get: (x) => (x.partialParries ? x.partialParries / x.hitCount : -1),
            format: fmtPercentage,
            tooltip: <span>Partial parries.</span>,
        },
        {
            label: "P.",
            get: (x) => (x.parries ? x.parries / x.hitCount : -1),
            format: fmtPercentage,
            tooltip: <span>Parries.</span>,
        },
        {
            label: "P.B.",
            get: (x) => (x.partialBlocks ? x.partialBlocks / x.hitCount : -1),
            format: fmtPercentage,
            tooltip: <span>Partial blocks.</span>,
        },
        {
            label: "B.",
            get: (x) => (x.blocks ? x.blocks / x.hitCount : -1),
            format: fmtPercentage,
            tooltip: <span>Blocks.</span>,
        },
        {
            label: "P.R.",
            get: (x) => (x.partialResists ? x.partialResists / x.hitCount : -1),
            format: fmtPercentage,
            tooltip: <span>Partial Resists.</span>,
        },
        {
            label: "R.",
            get: (x) => (x.resists ? x.resists / x.hitCount : -1),
            format: fmtPercentage,
            tooltip: <span>Resists.</span>,
        },
        {
            label: "W.",
            get: (x) => (x.whiffs ? x.whiffs / x.hitCount : -1),
            format: fmtPercentage,
            tooltip: <span>Whiffs.</span>,
        },
        // {
        //     label: "Absorbs",
        //     get: (x) => (x.absorbs ? x.absorbs / x.hitCount : -1),
        //     format: fmtPercentage,
        // },
    ]

    const subColumns: DamageTakenData["subColumns"] = [
        {
            label: "Type",
            get: (v) => v.label,
        },
        {
            label: "Total",
            get: (v) => v.damageTotal,
            // @ts-ignore
            format: (v: number) => {
                if (v >= 10_000) {
                    return `${(v / 1000).toFixed(0)}k`
                } else if (v >= 1_000) {
                    return `${(v / 1000).toFixed(1)}k`
                } else {
                    return formatNumber(v)
                }
            },
        },
    ]

    return rows.length ? (
        <TallyTable
            label="Damage Taken"
            rows={rows}
            columns={columns}
            subColumns={subColumns}
            className="damage-taken max-w-full overflow-x-auto text-sm!"
            hideTotal
        />
    ) : (
        <></>
    )
}

type CritData = TallyTableProps<{
    count: number
}>
function CritTable({ combat }: AllSummaryStats) {
    const totalCrits = sum(combat.critMults.map((x) => x.count))
    const rows: CritData["rows"] = combat.critMults.map(({ count }, idx) => ({
        label: `${idx + 1}-Crit`,
        value: {
            count,
        },
    }))
    const columns: CritData["columns"] = [
        {
            label: "Count",
            get: (v) => v.count,
        },
        {
            label: "Frequency",
            get: (v) => v.count / totalCrits,
            format: fmtPercentage,
        },
    ]
    return (
        <TallyTable
            label="Melee Crits"
            rows={rows}
            columns={columns}
            className="crits max-w-[20em]"
            hideTotal
        />
    )
}
