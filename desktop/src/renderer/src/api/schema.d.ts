// Создано командой npm run api:types. Не редактируйте вручную.

export interface paths {
    "/api/dashboard": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Dashboard */
        get: operations["dashboard_api_dashboard_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_api_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Settings */
        get: operations["read_settings_api_settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Change Settings */
        patch: operations["change_settings_api_settings_patch"];
        trace?: never;
    };
    "/api/settings/reset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reset Settings */
        post: operations["reset_settings_api_settings_reset_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/storage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Storage State */
        get: operations["storage_state_api_storage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/storage/{key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Folder
         * @description Создаёт выбранную ранее папку, если она пропала.
         */
        post: operations["create_folder_api_storage__key__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/system": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** System Info */
        get: operations["system_info_api_system_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/system/checks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** System Checks */
        get: operations["system_checks_api_system_checks_get"];
        put?: never;
        /** Rerun System Checks */
        post: operations["rerun_system_checks_api_system_checks_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AiSettings */
        AiSettings: {
            /**
             * Laughter Sensitivity
             * @default 50
             */
            laughter_sensitivity: number;
            /**
             * Merge Window Seconds
             * @default 8
             */
            merge_window_seconds: number;
            /**
             * Min Clip Score
             * @default 60
             */
            min_clip_score: number;
            /**
             * Min Event Seconds
             * @default 1
             */
            min_event_seconds: number;
            /**
             * Speech Language
             * @default auto
             * @enum {string}
             */
            speech_language: "auto" | "ru" | "en";
            /**
             * Speech Model
             * @default auto
             * @enum {string}
             */
            speech_model: "auto" | "base" | "small" | "medium" | "large-v3-turbo";
            /**
             * Visual Sensitivity
             * @default 50
             */
            visual_sensitivity: number;
            weights: components["schemas"]["SignalWeights"];
        };
        /** Check */
        Check: {
            /** Code */
            code: string;
            /** Details */
            details: {
                [key: string]: string | number | null;
            };
            /**
             * Id
             * @enum {string}
             */
            id: "os" | "memory" | "gpu" | "ffmpeg" | "nvenc" | "storage";
            /**
             * Status
             * @enum {string}
             */
            status: "ok" | "warning" | "error";
        };
        /** Dashboard */
        Dashboard: {
            /** Active Jobs */
            active_jobs: number;
            /** Analyzed Ms */
            analyzed_ms: number;
            /** Clips Found */
            clips_found: number;
            /** Clips Ready */
            clips_ready: number;
            /** Exports Completed */
            exports_completed: number;
            /** Projects */
            projects: number;
            /** Recent Exports */
            recent_exports: components["schemas"]["RecentExport"][];
            /** Recent Projects */
            recent_projects: components["schemas"]["RecentProject"][];
        };
        /** ErrorField */
        ErrorField: {
            /** Code */
            code: string;
            /** Message */
            message: string;
            /** Params */
            params: {
                [key: string]: string | number | boolean;
            };
            /** Path */
            path: string;
        };
        /** ErrorInfo */
        ErrorInfo: {
            /** Code */
            code: string;
            /** Details */
            details: {
                [key: string]: string | number | boolean | null;
            };
            /** Fields */
            fields: components["schemas"]["ErrorField"][];
            /** Message */
            message: string;
        };
        /** ErrorResponse */
        ErrorResponse: {
            error: components["schemas"]["ErrorInfo"];
        };
        /** FolderState */
        FolderState: {
            /** Free Bytes */
            free_bytes: number | null;
            /**
             * Path
             * Format: path
             */
            path: string;
            /**
             * Status
             * @enum {string}
             */
            status: "ready" | "missing" | "drive_missing" | "not_a_folder" | "not_writable";
            /** Total Bytes */
            total_bytes: number | null;
        };
        /** GpuInfo */
        GpuInfo: {
            /** Driver Version */
            driver_version: string | null;
            /** Memory Bytes */
            memory_bytes: number | null;
            /** Name */
            name: string;
            /**
             * Vendor
             * @enum {string}
             */
            vendor: "nvidia" | "amd" | "intel" | "other";
        };
        /** Health */
        Health: {
            /** Uptime Seconds */
            uptime_seconds: number;
            /** Version */
            version: string;
        };
        /** InterfaceSettings */
        InterfaceSettings: {
            /**
             * Language
             * @default ru
             * @enum {string}
             */
            language: "ru" | "en";
        };
        /** LiveSettings */
        LiveSettings: {
            /** Audio Source */
            audio_source: string | null;
            /**
             * Automation
             * @default detect_only
             * @enum {string}
             */
            automation: "detect_only" | "create" | "create_and_style";
            /**
             * Autostart
             * @default false
             */
            autostart: boolean;
            /**
             * Buffer Seconds
             * @default 120
             */
            buffer_seconds: number;
            /**
             * Chat Min Messages
             * @default 2
             */
            chat_min_messages: number;
            /**
             * Chat Min Users
             * @default 2
             */
            chat_min_users: number;
            /**
             * Chat Window Seconds
             * @default 5
             */
            chat_window_seconds: number;
            /**
             * Post Event Seconds
             * @default 45
             */
            post_event_seconds: number;
            /**
             * Pre Event Seconds
             * @default 15
             */
            pre_event_seconds: number;
            /**
             * Score Threshold
             * @default 60
             */
            score_threshold: number;
            /** Video Source */
            video_source: string | null;
        };
        /** PerformanceSettings */
        PerformanceSettings: {
            /**
             * Cpu Limit Percent
             * @default 75
             */
            cpu_limit_percent: number;
            /**
             * Low Resource Mode
             * @default false
             */
            low_resource_mode: boolean;
            /** Max Memory Gb */
            max_memory_gb: number | null;
            /**
             * Max Parallel Jobs
             * @default 1
             */
            max_parallel_jobs: number;
            /**
             * Nvenc Preset
             * @default p5
             * @enum {string}
             */
            nvenc_preset: "p1" | "p2" | "p3" | "p4" | "p5" | "p6" | "p7";
            /**
             * Use Gpu
             * @default true
             */
            use_gpu: boolean;
        };
        /** RecentExport */
        RecentExport: {
            /**
             * Finished At
             * Format: date-time
             */
            finished_at: string;
            /** Id */
            id: number;
            /** Path */
            path: string;
            /** Title */
            title: string;
        };
        /** RecentProject */
        RecentProject: {
            /** Clips */
            clips: number;
            /** Id */
            id: number;
            /** Name */
            name: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** ResetRequest */
        ResetRequest: {
            /** Section */
            section?: ("interface" | "storage" | "video" | "ai" | "live" | "performance") | null;
        };
        /** Settings */
        Settings: {
            ai: components["schemas"]["AiSettings"];
            interface: components["schemas"]["InterfaceSettings"];
            live: components["schemas"]["LiveSettings"];
            performance: components["schemas"]["PerformanceSettings"];
            storage: components["schemas"]["StorageSettings"];
            video: components["schemas"]["VideoSettings"];
        };
        /** SettingsView */
        SettingsView: {
            defaults: components["schemas"]["Settings"];
            values: components["schemas"]["Settings"];
        };
        /**
         * SignalWeights
         * @description Начальные веса из раздела 5.5 ТЗ. При расчёте нормируются, поэтому сумма может быть любой.
         */
        SignalWeights: {
            /**
             * Chat
             * @default 20
             */
            chat: number;
            /**
             * Laughter
             * @default 25
             */
            laughter: number;
            /**
             * Other Audio
             * @default 10
             */
            other_audio: number;
            /**
             * Speech
             * @default 15
             */
            speech: number;
            /**
             * Streamer Reaction
             * @default 20
             */
            streamer_reaction: number;
            /**
             * Visual
             * @default 10
             */
            visual: number;
        };
        /** StorageSettings */
        StorageSettings: {
            /**
             * Clips Dir
             * Format: path
             */
            clips_dir: string;
            /**
             * Exports Dir
             * Format: path
             */
            exports_dir: string;
            /**
             * Images Dir
             * Format: path
             */
            images_dir: string;
            /**
             * Models Dir
             * Format: path
             */
            models_dir: string;
            /**
             * Originals Dir
             * Format: path
             */
            originals_dir: string;
            /**
             * Projects Dir
             * Format: path
             */
            projects_dir: string;
        };
        /** StorageState */
        StorageState: {
            clips_dir: components["schemas"]["FolderState"];
            exports_dir: components["schemas"]["FolderState"];
            images_dir: components["schemas"]["FolderState"];
            models_dir: components["schemas"]["FolderState"];
            originals_dir: components["schemas"]["FolderState"];
            projects_dir: components["schemas"]["FolderState"];
        };
        /** SystemInfo */
        SystemInfo: {
            /** Cpu Cores */
            cpu_cores: number;
            /** Cpu Name */
            cpu_name: string;
            /** Cpu Threads */
            cpu_threads: number;
            /** Gpus */
            gpus: components["schemas"]["GpuInfo"][];
            /** Memory Bytes */
            memory_bytes: number;
            /** Os Build */
            os_build: number | null;
            /** Os Name */
            os_name: string;
        };
        /** SystemMetrics */
        SystemMetrics: {
            /** Cpu Percent */
            cpu_percent: number;
            /** Gpu Percent */
            gpu_percent: number | null;
            /** Memory Percent */
            memory_percent: number;
        };
        /** VideoSettings */
        VideoSettings: {
            /** Bitrate Mbps */
            bitrate_mbps: number | null;
            /**
             * Codec
             * @default h264
             * @constant
             */
            codec: "h264";
            /**
             * Container
             * @default mp4
             * @constant
             */
            container: "mp4";
            /**
             * Encoder
             * @default auto
             * @enum {string}
             */
            encoder: "auto" | "nvenc" | "cpu";
            /**
             * Export Mode
             * @default balanced
             * @enum {string}
             */
            export_mode: "fast" | "balanced" | "best";
            /**
             * Fps
             * @default 60
             * @enum {integer}
             */
            fps: 30 | 60;
            /**
             * Quality
             * @default high
             * @enum {string}
             */
            quality: "standard" | "high" | "max";
            /**
             * Resolution
             * @default 1080x1920
             * @enum {string}
             */
            resolution: "1080x1920" | "720x1280";
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    dashboard_api_dashboard_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Dashboard"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    health_api_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Health"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    read_settings_api_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SettingsView"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    change_settings_api_settings_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    [key: string]: {
                        [key: string]: unknown;
                    };
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SettingsView"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reset_settings_api_settings_reset_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResetRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SettingsView"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    storage_state_api_storage_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StorageState"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_folder_api_storage__key__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                key: "projects_dir" | "originals_dir" | "clips_dir" | "exports_dir" | "images_dir" | "models_dir";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FolderState"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    system_info_api_system_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SystemInfo"];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    system_checks_api_system_checks_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Check"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    rerun_system_checks_api_system_checks_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Check"][];
                };
            };
            /** @description Client Error */
            "4XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Server Error */
            "5XX": {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
}
