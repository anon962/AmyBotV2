import { CompleteLog, LogMeta } from "@/lib/logDb/schema"
import { SearchStats } from "@/lib/searchStats/searchStats"
import { summarizeFinances } from "@/lib/stats/dropStats"
import { IndexMap } from "@/lib/stats/indexMap"
import { MetaSummary } from "@/lib/stats/metaStats"
import { AllSummaryStats, ListingStats } from "@/lib/summary"
import { newContext } from "@/lib/utils/miscUtils"
import { CustomMap } from "myutils"

export interface TLogSource {
    search: (req: LogSearchRequest) => Promise<LogSearchResult>
    fetchLog: (id: string) => Promise<CompleteLog<any>>
    fetchStats: (id: string) => Promise<AllSummaryStats>
    fetchListingStats: (id: string) => Promise<ListingStats>
}

export interface LogSearchRequest {
    page: number

    battleType?: string[] | null
    primaryStyle?: string | null
    secondaryStyle?: string | null
    isImperil?: boolean | null
    startDate?: string | null
    endDate?: string | null
    errors?: Record<keyof MetaSummary["errors"], boolean | null> | null

    sort?:
        | ({
              type: "date" | "profit" | "turns"
          } & {
              order?: "asc" | "desc" | null
          })
        | null
}

export interface LogSearchResponse {
    currPage: number
    lastPage: number
    resultCount: number
    pageSize: number
    results: Array<LogSearchResult>
}

export interface LogSearchResult {
    id: string
    meta: LogMeta
    stats: SearchStats
}

class LogSourceRemote {
    private logCache = new Map<string, CompleteLog>()

    private summaryCache = new Map<string, AllSummaryStats>()
    private summaryPending = new Map<string, Promise<AllSummaryStats>>()

    private sep = "|LogSourceRemote|"
    private searchCache = new CustomMap<
        [LogSearchRequest, number],
        Array<LogSearchResult>,
        string
    >({
        toRaw: (k) => this.toSearchKey(k),
        fromRaw: (k) => this.fromSearchKey(k),
    })
    private searchPending = new CustomMap<
        [LogSearchRequest, number],
        Promise<Array<LogSearchResult>>,
        string
    >({
        toRaw: (k) => this.toSearchKey(k),
        fromRaw: (k) => this.fromSearchKey(k),
    })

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
        this.summaryCache.set(d.log.id, {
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
        if (this.searchCache.has([req, req.page])) {
        }
    }

    async fetchLog(id: string) {
        if (this.logCache.has(id)) {
            return this.logCache.get(id)!
        }
        throw new Error("not implemented")
    }

    async fetchStats(id: string) {
        if (this.summaryCache.has(id)) {
            return this.summaryCache.get(id)!
        }
        throw new Error("not implemented")
    }

    async fetchListingStats(id: string) {
        throw new Error("not implemented")
    }

    private toSearchKey(k: [LogSearchRequest, number]) {
        const req = {
            ...k[0],
            page: null,
        }

        return [JSON.stringify(req), String(k[1])].join(this.sep)
    }
    private fromSearchKey(raw: string): [LogSearchRequest, number] {
        const [reqRaw, pageRaw] = raw.split(this.sep)
        return [JSON.parse(reqRaw), parseInt(pageRaw)]
    }
}

export const LOG_SOURCE = newContext<TLogSource>(() =>
    window.HV_LOG.apiData
        ? new LogSourceRemote(window.HV_LOG.apiData)
        : (null as any),
)
