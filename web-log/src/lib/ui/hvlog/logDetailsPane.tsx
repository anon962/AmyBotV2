import { BaseHvEvent } from "@/lib/eventParser"
import { CompleteLog } from "@/lib/logDb/schema"
import { AllSummaryStats } from "@/lib/summary"
import React, { useMemo } from "react"
import { Card, CardContent } from "../shadcn/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../shadcn/tabs"
import { CombatInfo } from "./combat/combatInfo"
import { DropInfo } from "./drop/dropInfo"
import { LogEventList } from "./logEventList"

export const LogDetailsPane = React.memo(
    <T extends BaseHvEvent>({
        log,
        prices,
        stats,
    }: {
        log: CompleteLog<T> | null
        prices: Record<string, number>
        stats: AllSummaryStats | null
    }) => {
        return useMemo(
            () => (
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
                            <TabsTrigger
                                value="stats"
                                className="font-bold py-1"
                            >
                                Drops
                            </TabsTrigger>

                            <TabsTrigger
                                value="combat"
                                className="font-bold py-1"
                            >
                                Combat
                            </TabsTrigger>

                            <TabsTrigger
                                value="events"
                                className="font-bold py-1"
                            >
                                Log
                            </TabsTrigger>
                        </TabsList>

                        <TabsContent value="stats" className="h-full min-h-0">
                            <Card className="min-h-full py-0 h-full">
                                <CardContent className="h-full p-8">
                                    {stats ? (
                                        <DropInfo
                                            prices={prices}
                                            stats={stats}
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
                                    {stats ? <CombatInfo stats={stats} /> : ""}
                                </CardContent>
                            </Card>
                        </TabsContent>

                        <TabsContent value="events" className="h-full min-h-0">
                            <Card className="min-h-0 h-full py-0">
                                <CardContent className="p-0 min-h-0">
                                    {log && stats ? (
                                        <LogEventList log={log} stats={stats} />
                                    ) : (
                                        ""
                                    )}
                                </CardContent>
                            </Card>
                        </TabsContent>
                    </Tabs>
                </div>
            ),
            [log, prices, stats],
        )
    },
)
