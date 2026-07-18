import { range, sum } from "myutils"

export function formatNumber(x: number, alwaysShowSign?: boolean) {
    // prettier-ignore
    const sgn =
        x < 0 ? "-" :
        alwaysShowSign ? "+" :
        ""

    const digits = [...Math.trunc(Math.abs(x)).toString()]
        .reverse()
        .reduce((acc, digit, idx) => {
            if (idx % 3 === 0 && idx > 0) {
                acc.push(",")
            }

            acc.push(digit)

            return acc
        }, [] as string[])

    return sgn + digits.reverse().join("")
}

export function setDefault<
    TKey extends string | number | symbol,
    TRecord extends Record<TKey, any>,
>(record: TRecord, key: TKey, value: TRecord[TKey]): TRecord[TKey] {
    record[key] = record[key] ?? value
    return record[key]
}

export function avg(xs: number[]) {
    if (xs.length === 0) {
        return 0
    }

    return sum(xs) / xs.length
}

export function indexes(xs: any[]): number[] {
    return [...range(xs.length - 1)]
}

export function concatArrays(xs: Uint8Array[]) {
    const totalSize = sum(xs.map((x) => x.length))
    const total = new Uint8Array(totalSize)

    let start = 0
    for (const arr of xs) {
        total.set(arr, start)
        start += arr.length
    }

    return total
}
