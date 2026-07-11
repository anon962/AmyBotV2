import { CompleteLog } from "@/lib/logDb/schema"
import { BaseHvEvent } from "@/lib/parserSchema"
import { CombatSummary } from "@/lib/stats/combatStats"
import { DropSummary, FinanceSummary } from "@/lib/stats/dropStats"
import { ItemUsageSummary } from "@/lib/stats/itemUsageStats"
import { MetaSummary } from "@/lib/stats/summaryStats"
import React from "react"
import { Card, CardContent } from "../shadcn/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../shadcn/tabs"
import { CombatInfo } from "./combat/combatInfo"
import { DropInfo } from "./drop/dropInfo"
import { LogEventList } from "./logEventList"
import { IndexMap } from "@/lib/stats/indexMap"

export const LogDetailsPane = React.memo(
    <T extends BaseHvEvent>({
        log,
        prices,
        meta,
        drops,
        usage,
        combat,
        finances,
        indexMap,
    }: {
        log: CompleteLog<T> | null
        prices: Record<string, number>
        meta: MetaSummary | null
        drops: DropSummary | null
        usage: ItemUsageSummary | null
        combat: CombatSummary | null
        finances: FinanceSummary | null
        indexMap: IndexMap | null
    }) => {
        return (
            <div
                className="details-pane-root w-full h-full"
                style={{
                    containerType: "inline-size",
                }}
            >
                <Tabs
                    defaultValue="stats"
                    className="details-pane h-full w-full"
                >
                    <TabsList className="grid grid-cols-3 w-full mb-2">
                        <TabsTrigger value="stats" className="font-bold py-1">
                            Drops
                        </TabsTrigger>

                        <TabsTrigger value="combat" className="font-bold py-1">
                            Combat
                        </TabsTrigger>

                        <TabsTrigger value="events" className="font-bold py-1">
                            Log
                        </TabsTrigger>
                    </TabsList>

                    <TabsContent value="stats" className="h-full min-h-0">
                        <Card className="min-h-full py-0 h-full">
                            <CardContent className="h-full p-8">
                                {meta && drops && usage && finances ? (
                                    <DropInfo
                                        prices={prices}
                                        meta={meta}
                                        drops={drops}
                                        usage={usage}
                                        finances={finances}
                                    />
                                ) : (
                                    ""
                                )}
                            </CardContent>
                        </Card>
                    </TabsContent>

                    <TabsContent value="combat" className="h-full min-h-0">
                        <Card className="min-h-0 h-full py-0 overflow-auto">
                            <CardContent className="p-0">
                                {combat && meta && indexMap ? (
                                    <CombatInfo
                                        combat={combat}
                                        meta={meta}
                                        indexMap={indexMap}
                                    />
                                ) : (
                                    ""
                                )}
                            </CardContent>
                        </Card>
                    </TabsContent>

                    <TabsContent value="events" className="h-full min-h-0">
                        <Card className="min-h-0 h-full py-0">
                            <CardContent className="p-0 min-h-0">
                                {log && indexMap ? (
                                    <LogEventList
                                        log={log}
                                        indexMap={indexMap}
                                    />
                                ) : (
                                    ""
                                )}
                            </CardContent>
                        </Card>
                    </TabsContent>
                </Tabs>
            </div>
        )
    },
)
