import { FinanceSummary } from "../stats/dropStats"
import { MetaSummary } from "../stats/metaStats"
import { AllSummaryStats } from "../summary"
import { LogMeta } from "../logDb/schema"
import { CombatSummary } from "../stats/combatStats"

export interface SearchStats {
    superMeta: LogMeta
    meta: MetaSummary
    finances: FinanceSummary
    equips: string[]
    style: CombatSummary["style"]
}

const EQUIP_SUMMARY_PATT = /^(?:Magnificent|Legendary|Peerless).*$/

export function summarizeSearchStats(
    superMeta: LogMeta,
    summary: AllSummaryStats,
): SearchStats {
    const equips: SearchStats["equips"] = []

    for (const x of Object.values(summary.drops)) {
        if (x.isEquip && EQUIP_SUMMARY_PATT.test(x.key)) {
            equips.push(x.key)
        }
    }

    return {
        superMeta,
        meta: summary.meta,
        finances: summary.finances,
        equips,
        style: summary.combat.style,
    }
}
