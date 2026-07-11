import { CompleteLog, LogEntry } from "./logDb/schema"
import { BaseHvEvent } from "./parserSchema"

// @todo: Replace with https://chevrotain.io/docs/tutorial/step2_parsing.html#complete-parser

export function takeEvents<T extends BaseHvEvent>(
    entries: CompleteLog<T>["entries"],
    startIdx: number,
    root: GrammarRule<T["event_type"]>,
    grammar: EventGrammar<T["event_type"]>,
): T[] | null {
    let toCheck = [{ rule: root, result: [] as T[], numErrors: 0 }]

    while (toCheck.length) {
        const toCheckUpdate: typeof toCheck = []
        for (const { rule, result, numErrors } of toCheck) {
            if (result.length === rule.length) {
                return result
            }

            const entry = entries[startIdx + result.length + numErrors]
            if (!entry) {
                return null
            }
            if (entry.type === "error") {
                // return null
                toCheckUpdate.push({ rule, result, numErrors: numErrors + 1 })
                continue
            }
            const ev = entry.event

            const termIdx = result.length

            const head = rule.slice(0, termIdx)
            const [term, ...tail] = rule.slice(termIdx)

            if (term.keys?.includes(ev.event_type)) {
                toCheckUpdate.push({
                    rule,
                    result: [...result, ev],
                    numErrors,
                })
            }

            for (const ref of term.refs ?? []) {
                const otherRule = grammar[ref]
                toCheckUpdate.push({
                    rule: [...head, ...otherRule, ...tail],
                    result: [...result],
                    numErrors,
                })
            }

            if (term.optional) {
                toCheckUpdate.push({
                    rule: [...head, ...tail],
                    result: [...result],
                    numErrors,
                })
            }
        }

        toCheck = toCheckUpdate
    }

    return null
}

/**
 * Searches for a sequnce of events that matches root grammar followed by effect grammar
 * Then checks the following events for more groups that match the effect grammar
 * so this returns a 2d array (or null) where...
 *   - first entry is seq of events that matched the root grammar
 *   - following entries (at least one) are each a seq of events matching effect grammar
 */
export function takeEffectsWithRoot<
    TEvent extends BaseHvEvent,
    TGrammar extends EventGrammar<any>,
>(
    grammar: TGrammar,
    entries: LogEntry<TEvent>[],
    startIdx: number,
    rootRef: keyof TGrammar & string,
    effectRef: null | (keyof TGrammar & string),
): { root: TEvent; effects: TEvent[][] } | null {
    const firstRule = effectRef
        ? [{ refs: [rootRef] }, { refs: [effectRef] }]
        : [{ refs: [rootRef] }]
    const evs = takeEvents(entries, startIdx, firstRule, grammar)
    if (!evs) {
        return null
    }

    if (!effectRef) {
        return { root: evs[0], effects: [] }
    }

    const [root, ...firstEffects] = evs
    if (!firstEffects.length) {
        return null
    }

    const effects = firstEffects.length ? [firstEffects] : []
    effects.push(
        ...takeEffects(
            grammar,
            entries,
            startIdx + 1 + firstEffects.length,
            effectRef,
        ),
    )

    return {
        root,
        effects,
    }
}

function takeEffects<
    TEvent extends BaseHvEvent,
    TGrammar extends EventGrammar<any>,
>(
    grammar: TGrammar,
    entries: LogEntry<TEvent>[],
    startIdx: number,
    effectRef: keyof TGrammar & string,
): TEvent[][] {
    const effects = []
    let offset = 0

    while (true) {
        const nextEffects = takeEvents(
            entries,
            startIdx + offset,
            [{ refs: [effectRef] }],
            grammar,
        )

        if (nextEffects) {
            effects.push(nextEffects)
            offset += nextEffects.length
        } else {
            return effects
        }
    }
}

export type EventGrammar<T extends string = string> = Record<
    string,
    GrammarRule<T>
>

interface IGrammarTerm<T extends string> {
    keys?: Readonly<Array<T>>
    refs?: Readonly<string[]>
    optional?: boolean
}

type GrammarRule<T extends string> = Array<IGrammarTerm<T>>

export function filterEvents<
    TEvent extends BaseHvEvent,
    TFilter extends string,
>(
    log: CompleteLog<TEvent>,
    eventTypes: Array<TFilter> | null,
): Array<TEvent & { event_type: TFilter } & { logIndex: number }> {
    const evs = log.entries.flatMap((entry, idx) =>
        entry.type === "event" ? [{ ...entry.event, logIndex: idx }] : [],
    )

    if (eventTypes === null) {
        return evs as any[]
    } else {
        const s = new Set(eventTypes)
        return evs.filter((ev) => s.has(ev.event_type as any)) as any[]
    }
}
