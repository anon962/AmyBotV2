import { BaseHvEvent, ParserSchema, t } from "./parserSchema"
import { Result } from "./utils/typeUtils"

export function parseLine<TSchema extends ParserSchema, TName extends string>(
    line: string,
    parsers: Array<EventParser<TSchema, TName>>,
): Result<BaseHvEvent<TSchema, TName>, string[]> {
    const errors: string[] = []

    for (const parser of parsers) {
        const [result, err] = parser.parse(line)
        if (result !== null) {
            // console.debug(line, result)
            return [result, null]
        } else if (err) {
            errors.push(err.detail)
        }
    }

    return [null, errors]
}

export class EventParser<
    TSchema extends ParserSchema = any,
    TName extends string = string,
> {
    patt: RegExp

    constructor(
        public name: TName,
        raw_patt: string,
        public schema: TSchema,
    ) {
        this.patt = new RegExp(raw_patt)

        // @todo: move to test
        // this.groupCount =
        //     new RegExp(this.patt.toString() + "|").exec("")!.length -
        //     1
        // if (this.groupCount !== this.types.length)
        //     throw Error(this.name)
    }

    parse(
        line: string,
    ): Result<BaseHvEvent<TSchema, TName> | null, ParseError> {
        const match = this.patt.exec(line)
        if (match === null) {
            return [null, null]
        }

        try {
            const result = Object.entries(this.schema).reduce(
                (ev, [k, term]) => {
                    const d = match.groups?.[k]

                    if (d === undefined) {
                        if (!term.isOptional) {
                            throw new Error(
                                `Schema property ${k} for event ${this.name} was not captured in ${this.patt}. Line ${line}`,
                            )
                        }

                        // @ts-ignore
                        ev[k] = d
                    } else {
                        let converter
                        switch (term.type) {
                            case "string":
                                converter = String
                                break
                            case "number":
                                converter = Number
                                break
                            case "boolean":
                                converter = Boolean
                                break
                        }

                        // @ts-ignore
                        ev[k] = converter(d)
                        if (converter === Number && isNaN(ev[k] as any)) {
                            throw new Error(
                                `NaN for ${k} in event ${this.name} from raw value ${d}. Source ${this.patt.source}. Line ${line}`,
                            )
                        }
                    }

                    return ev
                },
                { event_type: this.name } as BaseHvEvent<TSchema, TName>,
            )

            return [result, null]
        } catch (e) {
            return [null, { detail: String(e) }]
        }
    }
}

export interface ParseError {
    detail: string
}
