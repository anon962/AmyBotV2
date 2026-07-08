import { User } from "./registerSettingsCommand"

const DEFAULT_CONFIG = () => ({
    publish_at_dawn: false,
    hide_user: false,
    users: [] as User[],
    activeUserId: "",
})

export const STORAGE_PREFIX = "hvdata_uploader_"

export type Config = ReturnType<typeof DEFAULT_CONFIG>

export function loadConfig(): Config {
    const key = STORAGE_PREFIX + "config"

    let config = DEFAULT_CONFIG()

    try {
        const configRaw = localStorage.getItem(key)
        if (configRaw) {
            const fromStorage = JSON.parse(configRaw)

            const fromStorageSafe = validateObject(fromStorage, (k, v) => {
                switch (k) {
                    case "publish_at_dawn":
                    case "hide_user":
                        return { value: !!v }
                    case "activeUserId":
                        return { value: String(v) }
                    case "users":
                        if (!Array.isArray(v)) {
                            break
                        }

                        const us: User[] = []
                        for (const u of v) {
                            const uSafe = validateObject(u, (k2, v2) => {
                                switch (k2) {
                                    case "id":
                                    case "key":
                                    case "name":
                                        return { value: String(v2) }
                                }

                                return null
                            })

                            const dummyUser: User = {
                                id: "",
                                key: "",
                                name: "",
                            }
                            if (
                                Object.keys(dummyUser).every(
                                    (k2) => k2 in uSafe,
                                )
                            ) {
                                us.push(uSafe as User)
                            }
                        }
                        return { value: us }
                }

                return null
            })

            Object.assign(config, fromStorageSafe)

            if (
                config.users.length > 0 &&
                !config.users.some((u) => u.id === config.activeUserId)
            ) {
                config.activeUserId = config.users[0].id
            }

            saveConfig(config)
        }
    } catch (e) {
        alert("Invalid HvData Uploader config")
        console.error(e)
    }

    return config
}

function validateObject<T>(
    x: any,
    fn: <K extends keyof T>(k: K, v: any) => null | { value: T[K] },
): Partial<T> {
    const safe = {} as Partial<T>
    if (x === null || x === undefined) {
        return safe
    }

    for (let kv of Object.entries(x)) {
        const k = kv[0] as keyof T
        const v = kv[1]

        const result = fn(k, v)
        if (result !== null) {
            safe[k] = result.value
        }
    }

    return safe
}

export function saveConfig(update: Config): void {
    localStorage.setItem(
        STORAGE_PREFIX + "config",
        JSON.stringify(update, null, 2),
    )
}
