import { useEffect, useRef } from 'react'
import { cn } from '@/lib/utils'

import { drawRefraction } from './drawRefraction'

function readIsDark(): boolean {
  return (
    document.documentElement.getAttribute('data-theme') === 'dark' ||
    document.documentElement.classList.contains('dark')
  )
}

export function AsciiRefraction({
  className,
  interactive = true,
}: {
  className?: string
  interactive?: boolean
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const pointerRef = useRef<{ targetTilt: number; currentTilt: number }>({
    targetTilt: 0,
    currentTilt: 0,
  })

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let reduced = motion.matches
    let isDark = readIsDark()
    let width = 0
    let height = 0
    let rafId = 0
    let lastFrameTime = 0
    const frameIntervalMs = 1000 / 36

    const resize = () => {
      const rect = canvas.getBoundingClientRect()
      const dpr = Math.min(2, window.devicePixelRatio || 1)
      width = Math.max(1, rect.width)
      height = Math.max(1, rect.height)
      canvas.width = Math.round(width * dpr)
      canvas.height = Math.round(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    const draw = (timeSec: number) => {
      ctx.clearRect(0, 0, width, height)
      if (width < 60 || height < 40) return

      const ptr = pointerRef.current
      ptr.currentTilt = reduced ? 0 : ptr.currentTilt + (ptr.targetTilt - ptr.currentTilt) * 0.08
      const tilt = ptr.currentTilt

      drawRefraction(ctx, width, height, reduced ? 0 : timeSec, isDark, reduced, tilt)
    }

    const obs = new MutationObserver(() => {
      const nextDark = readIsDark()
      if (nextDark !== isDark) {
        isDark = nextDark
        draw(performance.now() / 1000)
      }
    })
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class'] })

    resize()

    const resizeObs = new ResizeObserver(() => {
      resize()
      draw(performance.now() / 1000)
    })
    resizeObs.observe(canvas)

    const loop = (now: number) => {
      rafId = window.requestAnimationFrame(loop)
      if (document.hidden) return
      if (now - lastFrameTime < frameIntervalMs) return
      lastFrameTime = now
      draw(now / 1000)
    }

    const syncMotion = () => {
      reduced = motion.matches
      window.cancelAnimationFrame(rafId)
      draw(0)
      if (!reduced) rafId = window.requestAnimationFrame(loop)
    }
    motion.addEventListener('change', syncMotion)
    syncMotion()
    return () => {
      motion.removeEventListener('change', syncMotion)
      obs.disconnect()
      resizeObs.disconnect()
      window.cancelAnimationFrame(rafId)
    }
  }, [])

  return (
    <div
      className={cn('relative select-none', className)}
      onMouseMove={
        interactive
          ? (e) => {
              const rect = e.currentTarget.getBoundingClientRect()
              const ny = (e.clientY - rect.top) / Math.max(1, rect.height)
              pointerRef.current.targetTilt = Math.max(-1, Math.min(1, (ny - 0.5) * 2))
            }
          : undefined
      }
      onMouseLeave={
        interactive
          ? () => {
              pointerRef.current.targetTilt = 0
            }
          : undefined
      }
    >
      <canvas ref={canvasRef} aria-hidden="true" className="block h-full w-full" />
    </div>
  )
}
