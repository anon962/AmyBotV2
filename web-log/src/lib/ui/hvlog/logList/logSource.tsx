import { CompleteLog } from "@/lib/logDb/schema"
import { summarizeFinances } from "@/lib/stats/dropStats"
import { IndexMap } from "@/lib/stats/indexMap"
import { MetaSummary } from "@/lib/stats/metaStats"
import { AllSummaryStats, ListingStats } from "@/lib/summary"
import { newContext } from "@/lib/utils/miscUtils"

export interface TLogSource {
    search: (req: LogSearchRequest) => Promise<LogSearchResult>
    fetchLog: (id: string) => Promise<CompleteLog<any>>
    fetchStats: (id: string) => Promise<AllSummaryStats>
    fetchListingStats: (id: string) => Promise<ListingStats>
}

export interface LogSearchRequest {
    page: number

    battleType?: string[]
    style?: string[]
    start?: string
    end?: string
    errors?: {
        mode: "exclude" | "include"
        ids: Array<keyof MetaSummary["errors"]>
    }

    sort?: {
        type: "date" | "profit" | "turns"
    } & {
        order?: "asc" | "desc"
    }
}

export interface LogSearchResult {
    currPage: number
    lastPage: number
    resultCount: number
    pages: Record<number, any>
}

class LogSourceRemote {
    private logCache = new Map<string, CompleteLog>()
    private statCache = new Map<string, AllSummaryStats>()
    private pending = new Map<string, Promise<CompleteLog>>()

    constructor(d: Exclude<typeof window.HV_LOG.apiData, undefined>) {
        this.logCache.set(d.log.id, {
            id: d.log.id,
            meta: {
                start: "",
                lastUpdate: "",
                version: 0,
                world: "persistent",
            },
            entries: d.log.parsed.events,
        })

        const p = d.log.parsed
        this.statCache.set(d.log.id, {
            meta: p.meta,
            combat: p.combat,
            drops: p.drops,
            usage: p.usage,
            finances: summarizeFinances(p.meta, p.drops, p.usage, d.prices),
            indexMap: new IndexMap(
                p.meta.turnIndices,
                p.meta.roundIndices,
                p.meta.eventCount,
            ),
        })
    }

    async search(req: LogSearchRequest) {
        throw new Error("todo")
    }

    async fetchLog(id: string) {
        if (this.logCache.has(id)) {
            return this.logCache.get(id)!
        }
        throw new Error("not implemented")
    }

    async fetchStats(id: string) {
        if (this.statCache.has(id)) {
            return this.statCache.get(id)!
        }
        throw new Error("not implemented")
    }

    async fetchListingStats(id: string) {
        throw new Error("not implemented")
    }
}

export const LOG_SOURCE = newContext<TLogSource>(() =>
    window.HV_LOG.apiData
        ? new LogSourceRemote(window.HV_LOG.apiData)
        : (null as any),
)
