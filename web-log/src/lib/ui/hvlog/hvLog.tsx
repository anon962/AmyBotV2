import "@/lib/ui/global.css"
import { RootComponent } from "@/lib/utils/userscriptUtils"
import { StrictMode } from "react"
import { LogDetailsPane } from "./logDetailsPane"
import { LogStatsProvider } from "./logStatsContext"
import { SummaryDbProvider } from "./summaryDbContext"

export const HvLog: RootComponent = ({}) => {
    return (
        <StrictMode>
            <SummaryDbProvider>
                <LogStatsProvider>
                    <HvLogInner />
                </LogStatsProvider>
            </SummaryDbProvider>
        </StrictMode>
    )
}

function HvLogInner() {
    return (
        <div className="w-full h-full flex flex-col overflow-auto gap-4 p-4 pb-8">
            <a href="/logs" className="max-w-1/4">
                Back
            </a>

            <div className="w-full max-w-[60rem] h-full mx-auto">
                <LogDetailsPane log={window.web_log} />
            </div>
        </div>
    )
}
