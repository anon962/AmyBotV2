import { CompleteLog, LogEntry } from "./logDb/schema"
import { BaseHvEvent } from "./eventParser"
import { sort } from "myutils"

// @todo: Replace with https://chevrotain.io/docs/tutorial/step2_parsing.html#complete-parser

export function takeEvents<TEvent extends BaseHvEvent>(
    grammar: EventGrammar<TEvent["event_type"]>,
    entries: CompleteLog<TEvent>["entries"],
    startIdx: number,
    root: GrammarRule<TEvent["event_type"]>,
    greedy = true,
): [TEvent[], number[]] | [null, null] {
    let toCheck = [{ rule: root, result: [] as number[], numErrors: 0 }]
    let matches: number[][] = []

    while (toCheck.length) {
        const toCheckUpdate: typeof toCheck = []
        for (const { rule, result, numErrors } of toCheck) {
            // console.log(
            //     "---",
            //     rule,
            //     result,
            //     startIdx + result.length + numErrors,
            //     entries.slice(startIdx + result.length + numErrors),
            // )
            if (result.length === rule.length) {
                matches.push(result)
                continue
            }

            const entryIdx = startIdx + result.length + numErrors
            const entry = entries[entryIdx]
            if (!entry) {
                continue
            }
            if (entry.type === "error") {
                toCheckUpdate.push({ rule, result, numErrors: numErrors + 1 })
                continue
            }
            const ev = entry.event

            const termIdx = result.length

            const head = rule.slice(0, termIdx)
            const [term, ...tail] = rule.slice(termIdx)

            let isMatch = term.keys?.includes(ev.event_type)
            if (term.repeat) {
                const bareMiss = {
                    rule: [...head, ...tail],
                    result: [...result],
                    numErrors,
                }
                const bareMatch = {
                    rule: [...head, { ...term, repeat: undefined }, ...tail],
                    result: [...result, entryIdx],
                    numErrors,
                }
                const repeatMatch = {
                    rule: [
                        ...head,
                        { ...term, repeat: undefined },
                        {
                            ...term,
                            repeat: {
                                min: Math.max(term.repeat.min - 1, 0),
                                max: Math.max(term.repeat.max - 1, 0),
                            },
                        },
                        ...tail,
                    ],
                    result: [...result, entryIdx],
                    numErrors,
                }

                if (term.repeat.min === 0) {
                    if (!isMatch) {
                        toCheckUpdate.push(bareMiss)
                    } else if (isMatch) {
                        toCheckUpdate.push(bareMatch)
                        if (term.repeat.max > 1) {
                            toCheckUpdate.push(repeatMatch)
                        }
                    }
                } else if (isMatch) {
                    toCheckUpdate.push(repeatMatch)
                }
            } else if (isMatch) {
                toCheckUpdate.push({
                    rule,
                    result: [...result, entryIdx],
                    numErrors,
                })
            }

            for (const ref of term.refs ?? []) {
                const otherRule = grammar[ref]
                if (!otherRule) {
                    throw new Error(`Invalid ref ${ref} ${term}`)
                }

                if (term.repeat) {
                    for (
                        let i = term.repeat.min;
                        i <= term.repeat.max;
                        i += 1
                    ) {
                        const otherRuleRepeated = []
                        for (let j = 0; j < i; j += 1) {
                            otherRuleRepeated.push(...otherRule)
                        }

                        toCheckUpdate.push({
                            rule: [...head, ...otherRuleRepeated, ...tail],
                            result: [...result],
                            numErrors,
                        })
                    }
                } else {
                    toCheckUpdate.push({
                        rule: [...head, ...otherRule, ...tail],
                        result: [...result],
                        numErrors,
                    })
                }
            }
        }

        toCheck = toCheckUpdate
    }

    // console.log("matches", matches)
    if (!matches.length) {
        return [null, null]
    }

    matches = sort(matches, (xs) => xs.length, greedy)
    const best = matches[0]

    return [
        best.map(
            (idx) =>
                (entries[idx] as LogEntry<TEvent> & { type: "event" })["event"],
        ),
        best,
    ]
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
    const [evs] = takeEvents(grammar, entries, startIdx, firstRule)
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
        const [nextEffects] = takeEvents(grammar, entries, startIdx + offset, [
            { refs: [effectRef] },
        ])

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
    repeat?: {
        min: number
        max: number
    }
}

type GrammarRule<T extends string> = Array<IGrammarTerm<T>>

export function filterEvents<
    TEvent extends BaseHvEvent,
    TFilter extends string,
>(
    entries: CompleteLog<TEvent>["entries"],
    eventTypes: Array<TFilter> | null,
): Array<TEvent & { event_type: TFilter } & { logIndex: number }> {
    const evs = entries.flatMap((entry, idx) =>
        entry.type === "event" ? [{ ...entry.event, logIndex: idx }] : [],
    )

    if (eventTypes === null) {
        return evs as any[]
    } else {
        const s = new Set(eventTypes)
        return evs.filter((ev) => s.has(ev.event_type as any)) as any[]
    }
}
