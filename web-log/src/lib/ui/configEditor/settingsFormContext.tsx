import {
    App,
    APP_CONFIG_KEY,
    APP_CONFIG_VERSION,
    AppConfig,
} from "@/lib/app/app"
import { clone } from "radash"
import { createContext, ReactNode, useContext, useState } from "react"
import { GM_setValue } from "vite-plugin-monkey/dist/client"

const ctx = createContext<ReturnType<typeof initContext>>(null as any)

export function SettingsFormProvider(props: {
    app: App
    children: ReactNode
}) {
    const value = initContext(props.app)
    return <ctx.Provider value={value}>{props.children}</ctx.Provider>
}

function initContext(app: App) {
    const [settings, setSettings] = useState<FormValue>({
        equipFilters: ["", ""],
        prices: {},
        storageStrategy: "auto",
        ...clone(app.userConfig),
    })

    return {
        settings,
        setSettings,
        clearSettings: () => {
            setSettings({
                equipFilters: ["", ""],
                prices: {},
                storageStrategy: "auto",
            })
        },
        submit: () => {
            const userConfig = resolveSettings(settings)

            const withVersion = {
                version: APP_CONFIG_VERSION,
                config: userConfig,
            }
            console.debug("Saving config", withVersion)

            GM_setValue(APP_CONFIG_KEY, withVersion)
        },
    }
}

export function useSettingsForm() {
    return useContext(ctx)
}

function resolveSettings(settings: FormValue): Partial<AppConfig> {
    const userConfig: Partial<AppConfig> = {}

    const equipFilters = settings.equipFilters
        .map((patt) => patt.trim())
        .filter((patt) => patt.length)
    if (equipFilters.length) {
        userConfig.equipFilters = equipFilters
    }

    const entries = Object.entries(settings.prices).filter(
        (kv): kv is [string, number] => kv[1] !== undefined
    )
    if (entries.length > 0) {
        userConfig.prices = Object.fromEntries(entries)
    }

    userConfig.storageStrategy = settings.storageStrategy

    return userConfig
}

type FormValue = Omit<AppConfig, "prices"> & {
    prices: Record<string, number | undefined>
}
