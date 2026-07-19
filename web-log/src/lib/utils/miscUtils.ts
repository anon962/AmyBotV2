import { sum } from "myutils"
import React, { useContext, useEffect, useState } from "react"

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

export function newContext<T>(init: () => T) {
    const ctx = React.createContext<T>(null as any)

    const Provider = React.memo(
        (
            props: {
                children: React.ReactNode
            } & {},
        ) => {
            const value = init()
            return ctx.Provider({ value, children: props.children })
        },
    )

    return {
        ctx,
        Provider,
        useContext: () => useContext(ctx),
    }
}

export function useAsync<TReq, TRes>(
    getter: (req: TReq) => Promise<TRes>,
    init: TReq,
) {
    const [request, setRequest] = useState<TReq>(init)
    const [data, setData] = React.useState<TRes | null>(null)
    const [isPending, setIsPending] = React.useState(true)
    const [isStale, setIsStale] = React.useState(true)

    useEffect(() => {
        let isCancelled = false

        const req = request
        ;(async () => {
            const d = await getter(req)
            if (!isCancelled) {
                setData(d)
                setIsPending(false)
                setIsStale(false)
            }
        })()

        setIsPending(true)
        setIsStale(true)

        return () => {
            isCancelled = true
        }
    }, [request])

    return {
        data,
        isPending,
        isStale,
        request,
        setRequest,
    }
}
