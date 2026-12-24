const BEAM_GLYPHS = ['─', '═', '━', '›', '·', '─']
const DISPERSION_GLYPHS = ['·', ':', '+', '=', '*', '~', '░', '▒']

const SPECTRUM_DARK: [number, number, number][] = [
  [248, 113, 113],
  [251, 146, 60],
  [250, 204, 21],
  [52, 211, 153],
  [34, 211, 238],
  [96, 165, 250],
  [167, 139, 250],
]

const SPECTRUM_LIGHT: [number, number, number][] = [
  [225, 29, 72],
  [234, 88, 12],
  [202, 138, 4],
  [5, 150, 105],
  [8, 145, 178],
  [37, 99, 235],
  [124, 58, 237],
]

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0 || 1)))
  return t * t * (3 - 2 * t)
}

function hash(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453123
  return x - Math.floor(x)
}

export function drawRefraction(
  ctx: CanvasRenderingContext2D, width: number, height: number, timeSec: number,
  isDark: boolean, reduced: boolean, tilt: number,
) {
  const compact = height < 170
  const spectrum = isDark ? SPECTRUM_DARK : SPECTRUM_LIGHT
  const inkRgb = isDark ? '248, 250, 252' : '15, 23, 42'
  const subtleRgb = isDark ? '148, 163, 184' : '100, 116, 139'

  const triSize = compact
    ? Math.min(width * 0.24, height * 0.74)
    : Math.min(width * 0.36, height * 0.66)
  const triHeight = triSize * 0.866
  const cx = width * 0.43
  const apexY = height * 0.5 - triHeight * 0.52
  const baseY = apexY + triHeight
  const leftX = cx - triSize * 0.5
  const rightX = cx + triSize * 0.5

  const entryFrac = 0.56 + tilt * 0.06
  const entryX = cx + (leftX - cx) * entryFrac
  const entryY = apexY + (baseY - apexY) * entryFrac

  const exitTopFrac = 0.48 - tilt * 0.05
  const exitBotFrac = 0.64 - tilt * 0.05
  const exitTopX = cx + (rightX - cx) * exitTopFrac
  const exitTopY = apexY + (baseY - apexY) * exitTopFrac
  const exitBotX = cx + (rightX - cx) * exitBotFrac
  const exitBotY = apexY + (baseY - apexY) * exitBotFrac
  const exitMidX = (exitTopX + exitBotX) * 0.5
  const exitMidY = (exitTopY + exitBotY) * 0.5

  // Ambient spectral aura
  const auraGrad = ctx.createRadialGradient(
    exitMidX + triSize * 0.42,
    exitMidY,
    4,
    exitMidX + triSize * 0.36,
    exitMidY,
    Math.max(width * 0.42, triSize * 1.4),
  )
  if (isDark) {
    auraGrad.addColorStop(0, 'rgba(99, 102, 241, 0.16)')
    auraGrad.addColorStop(0.45, 'rgba(34, 211, 238, 0.07)')
    auraGrad.addColorStop(1, 'rgba(0, 0, 0, 0)')
  } else {
    auraGrad.addColorStop(0, 'rgba(99, 102, 241, 0.09)')
    auraGrad.addColorStop(0.45, 'rgba(14, 165, 233, 0.05)')
    auraGrad.addColorStop(1, 'rgba(255, 255, 255, 0)')
  }
  ctx.fillStyle = auraGrad
  ctx.fillRect(0, 0, width, height)

  // Incoming collimated beam
  const beamStartX = width * 0.03
  const beamStartY = entryY + triHeight * (0.14 + tilt * 0.24)
  const inGrad = ctx.createLinearGradient(beamStartX, beamStartY, entryX, entryY)
  inGrad.addColorStop(0, `rgba(${inkRgb}, 0)`)
  inGrad.addColorStop(0.35, `rgba(${inkRgb}, ${isDark ? 0.28 : 0.2})`)
  inGrad.addColorStop(1, `rgba(${inkRgb}, ${isDark ? 0.85 : 0.72})`)

  ctx.save()
  ctx.strokeStyle = inGrad
  ctx.lineWidth = compact ? 1.5 : 2
  ctx.beginPath()
  ctx.moveTo(beamStartX, beamStartY)
  ctx.lineTo(entryX, entryY)
  ctx.stroke()

  ctx.globalAlpha = 0.22
  ctx.lineWidth = compact ? 5 : 7
  ctx.beginPath()
  ctx.moveTo(beamStartX, beamStartY)
  ctx.lineTo(entryX, entryY)
  ctx.stroke()
  ctx.restore()

  // Incoming ASCII beam particles
  ctx.textBaseline = 'middle'
  ctx.textAlign = 'center'
  ctx.font = compact
    ? '500 9.5px "JetBrains Mono", ui-monospace, SFMono-Regular, monospace'
    : '500 10.5px "JetBrains Mono", ui-monospace, SFMono-Regular, monospace'

  const inSteps = compact ? 18 : 26
  for (let s = 0; s < inSteps; s += 1) {
    const u = s / (inSteps - 1)
    const bx = beamStartX + (entryX - 5 - beamStartX) * u
    const by = beamStartY + (entryY - beamStartY) * u
    const edgeFade = smoothstep(0.0, 0.25, u)
    const pulse = reduced ? 0.85 : 0.55 + 0.45 * Math.sin(u * 14 - timeSec * 5.2)
    const gIdx =
      ((Math.floor(s - timeSec * 10) % BEAM_GLYPHS.length) + BEAM_GLYPHS.length) %
      BEAM_GLYPHS.length
    ctx.fillStyle = `rgba(${inkRgb}, ${(edgeFade * pulse * (isDark ? 0.78 : 0.65)).toFixed(3)})`
    ctx.fillText(BEAM_GLYPHS[gIdx], bx, by - (compact ? 6 : 8))
    if (!compact && s % 2 === 0) {
      ctx.fillStyle = `rgba(${subtleRgb}, ${(edgeFade * pulse * 0.42).toFixed(3)})`
      ctx.fillText('·', bx, by + 8)
    }
  }

  // 7-band chromatic dispersion fan
  const fanEndX = width * 0.985
  const fanSpan = fanEndX - exitMidX
  const fanTopY = height * (compact ? 0.14 : 0.16) - tilt * height * 0.08
  const fanBotY = height * (compact ? 0.86 : 0.84) - tilt * height * 0.08
  const bandCount = spectrum.length

  for (let b = 0; b < bandCount; b += 1) {
    const t0 = b / bandCount
    const t1 = (b + 1) / bandCount
    const [r, g, bl] = spectrum[b]

    const sx0 = exitTopX + (exitBotX - exitTopX) * t0
    const sy0 = exitTopY + (exitBotY - exitTopY) * t0
    const sx1 = exitTopX + (exitBotX - exitTopX) * t1
    const sy1 = exitTopY + (exitBotY - exitTopY) * t1
    const sxMid = (sx0 + sx1) * 0.5
    const syMid = (sy0 + sy1) * 0.5

    const ey0 = fanTopY + (fanBotY - fanTopY) * t0
    const ey1 = fanTopY + (fanBotY - fanTopY) * t1
    const eyMid = (ey0 + ey1) * 0.5

    const ribbonGrad = ctx.createLinearGradient(sxMid, syMid, fanEndX, eyMid)
    ribbonGrad.addColorStop(0, `rgba(${r}, ${g}, ${bl}, ${isDark ? 0.24 : 0.16})`)
    ribbonGrad.addColorStop(0.55, `rgba(${r}, ${g}, ${bl}, ${isDark ? 0.12 : 0.09})`)
    ribbonGrad.addColorStop(1, `rgba(${r}, ${g}, ${bl}, 0)`)

    ctx.fillStyle = ribbonGrad
    ctx.beginPath()
    ctx.moveTo(sx0, sy0)
    ctx.lineTo(fanEndX, ey0)
    ctx.lineTo(fanEndX, ey1)
    ctx.lineTo(sx1, sy1)
    ctx.closePath()
    ctx.fill()

    const glyphSteps = compact ? 18 : 28
    const subRows = compact ? 1 : 2
    for (let sr = 0; sr < subRows; sr += 1) {
      const bandOffset = subRows === 1 ? 0.5 : sr === 0 ? 0.3 : 0.72
      const localT = t0 + (t1 - t0) * bandOffset
      const startX = exitTopX + (exitBotX - exitTopX) * localT + 4
      const startY = exitTopY + (exitBotY - exitTopY) * localT
      const endY = fanTopY + (fanBotY - fanTopY) * localT

      for (let s = 0; s < glyphSteps; s += 1) {
        const k = s / (glyphSteps - 1)
        const x = startX + k * (fanSpan - 8)
        const curve = Math.pow(k, 0.94)
        const waveOffset = reduced
          ? 0
          : Math.sin(k * 9 - timeSec * 3.4 + b * 0.65 + sr) * (1.2 + k * 1.4)
        const y = startY + (endY - startY) * curve + waveOffset

        const fadeIn = smoothstep(0.0, 0.12, k)
        const fadeOut = 1 - smoothstep(0.62, 1.0, k)
        const shimmer = reduced
          ? 0.82
          : 0.62 + 0.38 * Math.sin(k * 12 - timeSec * 4.2 + b * 0.9 + sr * 1.7)
        const alpha = fadeIn * fadeOut * shimmer * (isDark ? 0.92 : 0.82)
        if (alpha < 0.03) continue

        const gIdx = Math.min(
          DISPERSION_GLYPHS.length - 1,
          Math.floor((1 - k * 0.55) * (DISPERSION_GLYPHS.length - 2) + ((b + s + sr) % 3) * 0.5),
        )
        ctx.fillStyle = `rgba(${r}, ${g}, ${bl}, ${alpha.toFixed(3)})`
        ctx.fillText(DISPERSION_GLYPHS[gIdx], x, y)
      }
    }
  }

  // Precision glass prism triangle
  ctx.save()
  ctx.beginPath()
  ctx.moveTo(cx, apexY)
  ctx.lineTo(rightX, baseY)
  ctx.lineTo(leftX, baseY)
  ctx.closePath()

  const glassGrad = ctx.createLinearGradient(leftX, apexY, rightX, baseY)
  if (isDark) {
    glassGrad.addColorStop(0, 'rgba(255, 255, 255, 0.12)')
    glassGrad.addColorStop(0.45, 'rgba(148, 163, 184, 0.05)')
    glassGrad.addColorStop(1, 'rgba(255, 255, 255, 0.09)')
  } else {
    glassGrad.addColorStop(0, 'rgba(255, 255, 255, 0.85)')
    glassGrad.addColorStop(0.5, 'rgba(241, 245, 249, 0.42)')
    glassGrad.addColorStop(1, 'rgba(255, 255, 255, 0.72)')
  }
  ctx.fillStyle = glassGrad
  ctx.fill()

  ctx.save()
  ctx.clip()

  const internalGrad = ctx.createLinearGradient(entryX, entryY, exitMidX, exitMidY)
  internalGrad.addColorStop(0, `rgba(${inkRgb}, ${isDark ? 0.42 : 0.22})`)
  internalGrad.addColorStop(0.55, `rgba(${inkRgb}, ${isDark ? 0.18 : 0.1})`)
  internalGrad.addColorStop(1, `rgba(${inkRgb}, ${isDark ? 0.28 : 0.14})`)

  ctx.fillStyle = internalGrad
  ctx.beginPath()
  ctx.moveTo(entryX, entryY - 1.5)
  ctx.lineTo(exitTopX, exitTopY)
  ctx.lineTo(exitBotX, exitBotY)
  ctx.lineTo(entryX, entryY + 1.5)
  ctx.closePath()
  ctx.fill()

  if (!compact) {
    for (let i = 0; i < 18; i += 1) {
      const ry = 0.24 + hash(i * 4.3) * 0.66
      const rx = (hash(i * 9.1) - 0.5) * 1.55 * ry
      const px = cx + rx * (triSize * 0.5)
      const py = apexY + ry * triHeight
      const a = reduced ? 0.18 : 0.08 + 0.18 * Math.abs(Math.sin(timeSec * 1.6 + i * 1.3))
      ctx.fillStyle = `rgba(${inkRgb}, ${a.toFixed(3)})`
      ctx.fillText(i % 5 === 0 ? 'Δ' : '·', px, py)
    }
  }

  ctx.strokeStyle = isDark ? 'rgba(255, 255, 255, 0.14)' : 'rgba(255, 255, 255, 0.85)'
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(cx + 2, apexY + 8)
  ctx.lineTo(rightX - 10, baseY - 6)
  ctx.stroke()

  ctx.restore()

  const edgeGrad = ctx.createLinearGradient(cx, apexY, rightX, baseY)
  if (isDark) {
    edgeGrad.addColorStop(0, 'rgba(255, 255, 255, 0.72)')
    edgeGrad.addColorStop(0.55, 'rgba(255, 255, 255, 0.28)')
    edgeGrad.addColorStop(1, 'rgba(255, 255, 255, 0.45)')
  } else {
    edgeGrad.addColorStop(0, 'rgba(15, 23, 42, 0.52)')
    edgeGrad.addColorStop(0.55, 'rgba(15, 23, 42, 0.22)')
    edgeGrad.addColorStop(1, 'rgba(15, 23, 42, 0.34)')
  }
  ctx.strokeStyle = edgeGrad
  ctx.lineWidth = 1.4
  ctx.lineJoin = 'round'
  ctx.beginPath()
  ctx.moveTo(cx, apexY)
  ctx.lineTo(rightX, baseY)
  ctx.lineTo(leftX, baseY)
  ctx.closePath()
  ctx.stroke()

  const sparkGrad = ctx.createRadialGradient(entryX, entryY, 0, entryX, entryY, compact ? 10 : 14)
  sparkGrad.addColorStop(0, `rgba(${inkRgb}, ${isDark ? 0.9 : 0.55})`)
  sparkGrad.addColorStop(0.4, `rgba(${inkRgb}, ${isDark ? 0.25 : 0.14})`)
  sparkGrad.addColorStop(1, `rgba(${inkRgb}, 0)`)
  ctx.fillStyle = sparkGrad
  ctx.beginPath()
  ctx.arc(entryX, entryY, compact ? 10 : 14, 0, Math.PI * 2)
  ctx.fill()

  ctx.restore()
}
