// Создано командой npm run api:types. Не редактируйте вручную.

export const LIMITS = {
  ai: {
    laughter_sensitivity: { min: 0, max: 100 },
    merge_window_seconds: { min: 0, max: 60 },
    min_clip_score: { min: 0, max: 100 },
    min_event_seconds: { min: 0.2, max: 10 },
    visual_sensitivity: { min: 0, max: 100 },
  },
  live: {
    buffer_seconds: { min: 30, max: 600 },
    chat_min_messages: { min: 1, max: 100 },
    chat_min_users: { min: 1, max: 100 },
    chat_window_seconds: { min: 1, max: 60 },
    post_event_seconds: { min: 5, max: 180 },
    pre_event_seconds: { min: 0, max: 120 },
    score_threshold: { min: 0, max: 100 },
  },
  performance: {
    cpu_limit_percent: { min: 10, max: 100 },
    max_memory_gb: { min: 2, max: 128 },
    max_parallel_jobs: { min: 1, max: 4 },
  },
  video: {
    bitrate_mbps: { min: 2, max: 80 },
  },
} as const
