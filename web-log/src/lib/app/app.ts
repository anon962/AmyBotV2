import { clone } from "radash"
import { getCrossDomain } from "../crossDomainDb"
import { LogDb } from "../logDb/logDb"
import { DEFAULT_CONFIG } from "../ui/constants"
import { isChrome } from "../utils/userscriptUtils"

export const APP_CONFIG_KEY = "config"
export const APP_CONFIG_VERSION = 1

export interface AppConfig {
    storageStrategy:
        | "auto"
        | "syncToAlt"
        | "syncToMain"
        | "separate"
        | "flushToAlt"
        | "flushToMain"
    equipFilters: string[]
    prices: Record<string, number>
}

export class App {
    public constructor(
        public config: AppConfig,
        public userConfig: Partial<AppConfig>,
        public db: LogDb
    ) {}

    public static async ainit(): Promise<App> {
        const { config, userConfig } = await App.loadConfig()
        console.debug("Using config", config)

        const db = new LogDb()

        const app = new App(config, userConfig, db)

        return app
    }

    private static async loadConfig() {
        let userConfig: Partial<AppConfig> = {}

        const defaultConfig: AppConfig = clone(DEFAULT_CONFIG)

        // Load string
        const raw = await getCrossDomain(APP_CONFIG_KEY)
        if (raw === null) {
            return { config: defaultConfig, userConfig }
        }

        // Parse json
        let version: number
        try {
            ;({ config: userConfig, version } = raw)
        } catch (e) {
            console.error(e)
            console.error("Invalid config", raw)
            // alert(
            //     `Invalid HvLog config. Config has been reset. See developer console (F12) for the now-deleted config.`
            // )
            userConfig = defaultConfig
            version = APP_CONFIG_VERSION
        }

        // Check version
        // @todo: validate?
        if (version !== APP_CONFIG_VERSION) {
            console.error("Invalid config version", userConfig)
            // alert(
            //     `Invalid HvLog config. Config has been reset. See developer console (F12) for the now-deleted config.`
            // )
            userConfig = defaultConfig
        }

        const config = {
            ...defaultConfig,
            ...userConfig,

            prices: {
                ...defaultConfig.prices,
                ...userConfig.prices,
            },
        }

        if (
            (config.storageStrategy === "syncToAlt" ||
                config.storageStrategy === "syncToMain") &&
            isChrome()
        ) {
            console.error(
                `Config has storageStrategy: ${config.storageStrategy} but current browser is chrome`,
                config
            )
            config.storageStrategy = defaultConfig.storageStrategy
        }

        return { config, userConfig }
    }
}
