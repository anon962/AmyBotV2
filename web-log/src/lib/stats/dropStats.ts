import { sum } from "myutils"
import { CompleteLog } from "../logDb/schema"
import { BaseHvEvent } from "../eventParser"
import { MetaSummary } from "./metaStats"
import { enumerate } from "myutils"
import { ItemUsageSummary } from "./itemUsageStats"

export const DROP_CATEGORIES = {
    Artifacts: "Artifacts",
    Consumables: "Consumables",
    Credits: "Credits",
    Materials: "Materials",
    Shards: "Shards",
    Trophies: "Trophies",
    Crystals: "Crystals",
    Figurine: "Figurine",
    Equips: "Equips",
} as const
type DropCategory = keyof typeof DROP_CATEGORIES

type DropInfo = {
    key: string
    name: string
    priceKey: string
    isEquip: boolean
}
export type DropSummary = Record<
    string,
    DropInfo & {
        category: DropCategory | null
        events: {
            logIdx: number[]
            count: number[]
        }
    }
>

// Classify drops
export function summarizeItemDrops<T extends BaseHvEvent>(
    log: CompleteLog<T>,
    count: (ev: T) => Array<{
        key: string
        name?: string
        priceKey?: string
        count: number
        isEquip?: boolean
    }>,
    groups: Record<DropCategory, Set<string> | ((info: DropInfo) => boolean)>,
): DropSummary {
    const summary: DropSummary = {}

    for (const [logIdx, entry] of enumerate(log.entries)) {
        if (entry.type !== "event") {
            continue
        }

        const ev = entry.event
        const countResult = count(ev)
        if (!countResult) {
            continue
        }

        for (const x of countResult) {
            if (!(x.key in summary)) {
                summary[x.key] = {
                    key: x.key,
                    name: x.name ?? x.key,
                    priceKey: x.priceKey ?? x.key,
                    isEquip: x.isEquip ?? false,
                    category: null,
                    events: {
                        logIdx: [],
                        count: [],
                    },
                }
                const info = summary[x.key]

                summary[x.key].category =
                    ((Object.entries(groups).find(([grpKey, cond]) =>
                        cond instanceof Set ? cond.has(info.name) : cond(info),
                    )?.[0] as DropCategory) ||
                        undefined) ??
                    null
            }

            summary[x.key].events.logIdx.push(logIdx)
            summary[x.key].events.count.push(x.count)
        }
    }

    return summary
}

export type FinanceSummary = ReturnType<typeof summarizeFinances>

export function summarizeFinances(
    summary: MetaSummary,
    drops: DropSummary,
    usage: ItemUsageSummary,
    prices: Record<string, number>,
) {
    let staminaUsage = (summary.round?.end ?? 1) / 50
    if (summary.battleType?.name === "Grindfest") {
        staminaUsage += 1
    }

    const income = sum(
        Object.values(drops).map(
            ({ priceKey, events }) => prices[priceKey] * sum(events.count),
        ),
    )

    const expenses = sum(
        Object.values(usage).map(
            ({ priceKey, events }) => prices[priceKey] * sum(events.count),
        ),
    )

    const profit = income - expenses

    return { income, expenses, profit }
}
