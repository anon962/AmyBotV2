import { sum } from "myutils"
import { CompleteLog } from "../logDb/schema"
import { BaseHvEvent } from "../parserSchema"
import { MetaSummary } from "./summaryStats"
import { EventSummary, EventSummaryData } from "../ui/hvlog/eventSummary"
import { enumerate } from "../utils/miscUtils"
import { ItemUsageSummary } from "./itemUsageStats"

type DropEvent = {
    name: string
    count: number
    value: number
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
    prices: Record<string, number>,
    count: (ev: T) => Array<Omit<DropEvent, "value">>,
    categories: Array<{
        name: string
        items: Set<string> | ((x: DropEvent) => boolean)
    }>,
    miscGroupName: string,
): DropSummary {
    const drops = extractDrops(log, count, prices)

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
            .map((x) => x.value),
    )

    const expenses =
        sum(
            Object.values(usage.data)
                .flatMap((xs) => xs)
                .map((x) => x.value),
        ) +
        (staminaUsage * prices["Energy Drink"]) / 10

    const profit = income - expenses

    return { income, expenses, profit }
}

function extractDrops<T extends BaseHvEvent>(
    log: CompleteLog<T>,
    count: (ev: T) => Array<Omit<DropEvent, "value">>,
    prices: Record<string, number>,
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

        for (const { name, count, isEquip } of countResult) {
            drops[name] = drops[name] ?? []
            drops[name].push({
                key: name,
                name,
                count: count,
                value: prices[name] ?? 0,
                logIdx: idx,
                isEquip,
            })
        }
    }

    return drops
}
