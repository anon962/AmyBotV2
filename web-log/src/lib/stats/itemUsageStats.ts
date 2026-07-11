import { CompleteLog } from "../logDb/schema"
import { BaseHvEvent } from "../eventParser"
import { EventSummary, EventSummaryData } from "../ui/hvlog/eventSummary"
import { enumerate } from "../utils/miscUtils"

export function summarizeItemUsage<T extends BaseHvEvent>(
    log: CompleteLog<T>,
    count: (ev: T) => null | { name: string; count: number },
    categories: Array<{
        name: string
        items: Set<string>
    }>,
): ItemUsageSummary {
    const usage = extractItemUsage(log, count)

    const summary: ItemUsageSummary = {
        data: usage,
        groups: categories.map(({ name, items }) => ({
            label: name,
            has: (key) => items.has(key as any),
        })),
        miscGroup: null,
    }

    return summary
}

function extractItemUsage<T extends BaseHvEvent>(
    log: CompleteLog<T>,
    count: (ev: T) => null | { name: string; count: number },
) {
    let usage: Record<string, Array<EventSummaryData<ItemUsageEvent>>> = {}

    for (const [idx, entry] of enumerate(log.entries)) {
        if (entry.type !== "event") {
            continue
        }

        const ev = entry.event
        const countResult = count(ev)
        if (!countResult) {
            continue
        }

        usage[countResult.name] = usage[countResult.name] ?? []
        usage[countResult.name].push({
            key: countResult.name,
            count: countResult.count,
            logIdx: idx,
        })
    }

    return usage
}

export type ItemUsageEvent = {
    count: number
}

export type ItemUsageSummary = EventSummary<
    ItemUsageEvent,
    Array<{
        label: string
        has: (key: string) => boolean
    }>
>
