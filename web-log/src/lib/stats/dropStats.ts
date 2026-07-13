import { sum } from "myutils"
import { CompleteLog } from "../logDb/schema"
import { BaseHvEvent } from "../eventParser"
import { MetaSummary } from "./summaryStats"
import { EventSummary, EventSummaryData } from "../ui/hvlog/eventSummary"
import { enumerate } from "../utils/miscUtils"
import { ItemUsageSummary } from "./itemUsageStats"

type DropEvent = {
    name: string
    priceKey?: string
    count: number
    isEquip: boolean
}
export type DropSummary = EventSummary<
    DropEvent,
    Array<{
        label: string
        has: (x: DropEvent) => boolean
    }>
>

// Classify drops
export function summarizeItemDrops<T extends BaseHvEvent>(
    log: CompleteLog<T>,
    count: (ev: T) => Array<Omit<DropEvent, "value">>,
    categories: Array<{
        name: string
        items: Set<string> | ((x: DropEvent) => boolean)
    }>,
    miscGroupName: string,
): DropSummary {
    const drops = extractDrops(log, count)

    const summary: DropSummary = {
        data: drops,
        groups: categories.map(({ name, items }) => ({
            label: name,
            has: (x) => (items instanceof Set ? items.has(x.name) : items(x)),
        })),
        miscGroup: {
            label: miscGroupName,
        },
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
        Object.values(drops.data)
            .flatMap((xs) => xs)
            .map(
                (x) =>
                    x.count * (prices[x.priceKey ?? ""] ?? prices[x.name] ?? 0),
            ),
    )

    const expenses =
        sum(
            Object.values(usage.data)
                .flatMap((xs) => xs)
                .map((x) => x.count * (prices[x.key] ?? 0)),
        ) +
        (staminaUsage * prices["Energy Drink"]) / 10

    const profit = income - expenses

    return { income, expenses, profit }
}

function extractDrops<T extends BaseHvEvent>(
    log: CompleteLog<T>,
    count: (ev: T) => Array<Omit<DropEvent, "value">>,
) {
    const drops: Record<string, Array<EventSummaryData<DropEvent>>> = {}

    for (const [idx, entry] of enumerate(log.entries)) {
        if (entry.type !== "event") {
            continue
        }

        const ev = entry.event
        const countResult = count(ev)
        if (!countResult) {
            continue
        }

        for (const { name, count, isEquip, priceKey } of countResult) {
            drops[name] = drops[name] ?? []
            drops[name].push({
                key: name,
                priceKey,
                name,
                count: count,
                logIdx: idx,
                isEquip,
            })
        }
    }

    return drops
}
