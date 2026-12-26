const NAMES: Record<string, string> = {
  h264: 'H.264',
  hevc: 'H.265',
  mpeg4: 'MPEG-4',
  mpeg2video: 'MPEG-2',
  mjpeg: 'Motion JPEG',
  prores: 'ProRes',
  ac3: 'AC-3',
  eac3: 'E-AC-3',
  opus: 'Opus',
  vorbis: 'Vorbis',
  mp2: 'MP2',
}

/** Привычное название кодека: FFmpeg пишет их по-своему. */
export function codecName(codec: string): string {
  return codec.startsWith('pcm_') ? 'PCM' : (NAMES[codec] ?? codec.toUpperCase())
}
