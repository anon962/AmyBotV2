import { DropSummary, FinanceSummary } from "@/lib/stats/dropStats"
import { ItemUsageSummary } from "@/lib/stats/itemUsageStats"
import { MetaSummary } from "@/lib/stats/summaryStats"
import { formatNumber, sortBy } from "@/lib/utils/miscUtils"
import { range, sort, sum } from "myutils"
import { useEffect, useRef, useState } from "react"
import { TallyTable, TallyTableProps } from "../tallyTable"
import { IncomeChart } from "./incomeChart"

export function DropInfo(props: {
    drops: DropSummary
    usage: ItemUsageSummary
    finances: FinanceSummary
    meta: MetaSummary
    prices: Record<string, number>
}) {
    let staminaUsage = (props.meta.round?.end ?? 1) / 50
    if (props.meta.battleType?.name === "Grindfest") {
        staminaUsage += 1
    }

    return (
        <div className="drop-stats h-full overflow-auto flex flex-col">
            <div className="overview">
                <CalculationPreview finances={props.finances} />
                <EquipSummary drops={props.drops} />
            </div>

            <hr className="my-12" />

            <div className="income-expense">
                <IncomeSummaryTable drops={props.drops} prices={props.prices} />
                <UsageSummaryTable
                    usage={props.usage}
                    staminaUsage={staminaUsage}
                    prices={props.prices}
                />
            </div>

            <hr className="my-12" />

            <DropChart
                meta={props.meta}
                drops={props.drops}
                usage={props.usage}
                prices={props.prices}
            />
        </div>
    )
}

function CalculationPreview({ finances }: { finances: FinanceSummary }) {
    const { profit, income, expenses } = finances

    const profitClass = profit > 0 ? "text-green-300" : "text-red-300"
    const profitStr = (profit > 0 ? "+" : "") + formatNumber(profit) + "c"

    const incomeStr = "+" + formatNumber(income) + "c"
    const expenseStr = "-" + formatNumber(expenses) + "c"
    const maxLength = Math.max(
        profitStr.length,
        incomeStr.length,
        expenseStr.length,
    )

    const divider =
        [...range(maxLength)].map(() => "=").join("") + "==========="

    return (
        <pre
            className="w-max px-2 grid gap-x-4 text-right"
            style={{
                gridTemplateColumns: "max-content max-content",
                gridTemplateRows: "repeat(4, max-content)",
            }}
        >
            <span className="">Income:</span>
            <span className="text-green-300">{incomeStr}</span>

            <span className="">Expenses:</span>
            <span className="text-red-300">{expenseStr}</span>

            {/* <span></span> */}
            <span className="col-span-2">{divider}</span>

            <span className="">Profit:</span>
            <span className={profitClass}>{profitStr}</span>
        </pre>
    )
}

type IncomeTable = TallyTableProps<
    { count: number; value: number },
    { count: number; value: number; label: string }
>

function IncomeSummaryTable({
    drops,
    prices,
}: {
    drops: DropSummary
    prices: Record<string, number>
}) {
    const rowMap = Object.values(drops.data).reduce(
        (acc, xs) => {
            const count = sum(xs.map((x) => x.count))
            const value = sum(xs.map((x) => x.count * (prices[x.name] ?? 0)))

            const group = drops.groups.find((grp) => grp.has(xs[0]))
            if (!group) {
                return acc
            }

            acc[group.label].value.count += count
            acc[group.label].value.value += value
            acc[group.label].subValues!.push({
                label: xs[0].key,
                count,
                value,
            })

            return acc
        },
        Object.fromEntries(
            drops.groups.map((g) => [
                g.label,
                {
                    label: g.label,
                    value: {
                        count: 0,
                        value: 0,
                    },
                    subValues: [] as Array<{
                        label: string
                        count: number
                        value: number
                    }>,
                    disabled: true,
                    selectable: true,
                },
            ]),
        ),
    )

    const columns: IncomeTable["columns"] = [
        { label: "Value", get: (x) => x.value },
        { label: "Count", get: (x) => x.count },
    ]

    const subColumns: IncomeTable["subColumns"] = [
        { label: "Item", get: (x) => x.label, align: "left" },
        { label: "Value", get: (x) => x.value },
        { label: "Count", get: (x) => x.count },
    ]

    const rows = sortBy(Object.values(rowMap), [
        { fn: (x) => x.value.value },
        { fn: (x) => x.value.count },
        { fn: (x) => x.label, reverse: true },
    ]).reverse()

    for (const row of rows) {
        row.subValues = sortBy(row.subValues ?? [], [
            { fn: (x) => x.value },
            { fn: (x) => x.count },
            { fn: (x) => x.label, reverse: true },
        ]).reverse()

        row.disabled = row.value.count === 0
        row.selectable = row.value.count > 0
    }

    return (
        <TallyTable
            label="Income"
            rows={rows}
            columns={columns}
            subColumns={subColumns}
            className="income"
        />
    )
}

type UsageTable = TallyTableProps<
    { count: number; value: number },
    { count: number; value: number; label: string }
>

function UsageSummaryTable({
    usage,
    staminaUsage,
    prices,
}: {
    usage: ItemUsageSummary
    staminaUsage: number
    prices: Record<string, number>
}) {
    const acc: Record<string, UsageTable["rows"][number]> = Object.fromEntries(
        usage.groups.map((grp) => [
            grp.label,
            {
                label: grp.label,
                value: {
                    count: 0,
                    value: 0,
                },
                subValues: [],
            },
        ]),
    )

    const rowMap = Object.values(usage.data).reduce((acc, xs) => {
        const count = sum(xs.map((x) => x.count))
        const value = sum(xs.map((x) => x.count * (prices[x.key] ?? 0)))

        const group = usage.groups.find((grp) => grp.has(xs[0].key))
        if (!group) {
            return acc
        }

        acc[group.label].value.count += count
        acc[group.label].value.value += value
        acc[group.label].subValues!.push({
            label: xs[0].key,
            count,
            value,
        })

        return acc
    }, acc)

    rowMap["stamina"] = {
        label: "Stamina",
        value: {
            count: staminaUsage,
            value: (staminaUsage * window.prices["Energy Drink"]) / 10,
        },
        subValues: [],
        selectable: false,
        disabled: true,
    }

    const columns: UsageTable["columns"] = [
        { label: "Value", get: (x) => x.value },
        { label: "Count", get: (x) => x.count },
    ]

    const subColumns: UsageTable["subColumns"] = [
        { label: "Item", get: (x) => x.label, align: "left" },
        { label: "Value", get: (x) => x.value },
        { label: "Count", get: (x) => x.count },
    ]

    const rows = sortBy(Object.values(rowMap), [
        { fn: (x) => x.value.value },
        { fn: (x) => x.value.count },
        { fn: (x) => x.label, reverse: true },
    ]).reverse()

    for (const row of rows) {
        row.subValues = sortBy(row.subValues ?? [], [
            { fn: (x) => x.value },
            { fn: (x) => x.count },
            { fn: (x) => x.label, reverse: true },
        ]).reverse()

        row.disabled = row.value.count === 0
        row.selectable = row.value.count > 0
    }

    return (
        <TallyTable
            label="Expenses"
            rows={rows}
            columns={columns}
            subColumns={subColumns}
            className="expenses"
        />
    )
}

function DropChart({
    meta,
    drops,
    usage,
    prices,
}: {
    meta: MetaSummary
    drops: DropSummary
    usage: ItemUsageSummary
    prices: Record<string, number>
}) {
    const [el, setEl] = useState<Element | null>(null)
    useEffect(() => {
        setEl(
            new IncomeChart(
                prices,
                drops,
                usage,
                meta.battleType?.name === "Grindfest",
                sort(Object.entries(meta.roundIndices), (x) =>
                    parseInt(x[0]),
                ).map((x) => ({ logIdx: x[1], roundIdx: parseInt(x[0]) })),
            ).render(),
        )
    }, [])

    const container = useRef<HTMLDivElement>(null)

    useEffect(() => {
        if (!el) return

        el.remove()
        container?.current?.appendChild(el)
        return () => el.remove()
    }, [el, container.current])

    return <div ref={container} className="w-full flex"></div>
}

function EquipSummary({ drops }: { drops: DropSummary }) {
    const patts = ["(?:magnificent|legendary|peerless)"].map(
        (patt) => new RegExp(patt, "i"),
    )

    const equips = sort(
        Object.values(drops.data)
            .flatMap((grp) => (grp[0].isEquip ? grp : []))
            .map((eq) => eq.name)
            .filter((name) => patts.some((patt) => patt.test(name))),
        (name) =>
            ["Magnificent", "Legendary", "Peerless"].findIndex((tier) =>
                new RegExp(tier, "i").test(name),
            ),
        true,
    )

    const els = equips.map((name, idx) => (
        <li key={idx} className="list-disc">
            {name}
        </li>
    ))

    return (
        <div className="equips">
            <h1 className="font-bold">Notable Equips:</h1>

            <ul className="pl-6 font-mono">
                {equips.length ? (
                    <>{...els}</>
                ) : (
                    <li className="list-disc">(none)</li>
                )}
            </ul>
        </div>
    )
}
