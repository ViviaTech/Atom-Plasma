.pragma library

// Shared geometry for Atom's launcher style: keeps the left Caption, right Atom / Games grid,
// TopBar, and bottom Hints algebraically separated at every screen resolution, aspect ratio,
// and launcher.size scale.

const DESIGN_UNIT = 0.836
const ATOM_DESIGN_REACH = 632      // outer ring + active dock lift + focused lens + glow/halo (design px)
const TOP_BAR_BOTTOM = 94          // TopBar y (30) + height (64) in design px
const HINTS_RESERVE = 74           // bottom Hints band (34 + 26) + breathing gap (14) in design px

function atomOuterReach(shells, dock, dockLift, dockFocus, dockMax, minReach, itemBoost) {
    const boost = Math.max(1, Number(itemBoost) || 1)
    let best = minReach || 0
    if (!shells || !shells.length) return best
    for (let i = 0; i < shells.length; i++) {
        const sh = shells[i] || {}
        const r = Number(sh.radius) || 300
        const baseSize = Number(sh.size) || 66
        const items = sh.items || []
        let maxSize = baseSize
        let hasLabels = false
        for (let j = 0; j < items.length; j++) {
            const it = items[j]
            if (!it) continue
            if (it.big && it.big > maxSize) maxSize = Number(it.big)
            if (it.label) hasLabels = true
        }
        const focusedSize = dock ? Math.min(dockMax || 116, maxSize * (dockFocus || 1.6)) : maxSize
        // Focused lens radius = (focusedSize * boost * 1.16 + 26) / 2, plus lens glow & orbiting electron halo (+12)
        const lensHalf = (focusedSize * boost * 1.16 + 26) / 2 + 12
        // Below-node category/action labels extend ~30 design px beneath the node edge
        const labelExtra = hasLabels ? Math.max(lensHalf, maxSize * boost / 2 + 30) : lensHalf
        const outer = r + (dock ? (dockLift || 22) : 0) + labelExtra
        if (outer > best) best = outer
    }
    return best
}

function stageLayout(width, height, standard, homeSize, page, searching) {
    const w = Math.max(320, Number(width) || 1440)
    const h = Math.max(240, Number(height) || 900)
    const std = Number(standard) || 1
    const hs = Math.max(0.5, Number(homeSize) || 1)
    // Monotonic launcher unit without legacy 1440x900 ceiling that stalled zoom on TV/laptop/compact screens
    const unit = Math.max(0.45, Math.min(2.2, 0.8 * std * hs))
    const dScale = unit / DESIGN_UNIT
    const d = px => px * dScale

    // Bounded chrome scale for TopBar & Hints so zooming in never collapses the Atom's vertical corridor
    const maxChromeScale = Math.max(0.55, Math.min(h * 0.105 / TOP_BAR_BOTTOM, w * 0.90 / 1180))
    const chromeScale = Math.min(dScale, maxChromeScale)
    const cd = px => px * chromeScale

    const side = Math.min(cd(72), w * 0.045)
    const topBarBottom = cd(TOP_BAR_BOTTOM)
    const hintsReserve = cd(HINTS_RESERVE)
    const capGap = Math.max(16, Math.min(cd(42), w * 0.028))
    const gamesGap = Math.max(24, Math.min(cd(56), w * 0.032))
    const atomRightPad = Math.max(16, Math.min(side, w * 0.04))

    // Reference corridor evaluated at maxChromeScale (independent of homeSize) so raising zoom never shrinks Atom
    const refTopY = TOP_BAR_BOTTOM * maxChromeScale + 18 * maxChromeScale
    const refBotY = Math.max(refTopY + 120, h - HINTS_RESERVE * maxChromeScale)
    const refMaxRV = Math.max(60, (refBotY - refTopY) / 2)

    const refSide = Math.min(72 * maxChromeScale, w * 0.045)
    const refGap = Math.max(16, Math.min(42 * maxChromeScale, w * 0.028))
    const refRightPad = Math.max(16, Math.min(refSide, w * 0.04))
    const refAvailW = Math.max(0, w - refSide - refRightPad - refGap)
    const refMinCapW = Math.min(Math.max(160, w * 0.34), refAvailW * 0.44)
    const refMaxRH = Math.max(60, (refAvailW - refMinCapW) / 2)
    const fitR = Math.min(refMaxRV, refMaxRH)

    // Actual vertical corridor between TopBar and bottom Hints (always >= reference corridor)
    const atomTopY = topBarBottom + cd(18)
    const atomBottomY = Math.max(atomTopY + 120, h - hintsReserve)

    // Monotonic Atom envelope: 1.0x sits comfortably inside the corridor so zooming out shrinks and zooming in expands
    const refDScale = Math.max(0.45, 0.8 * std) / DESIGN_UNIT
    const baseR = Math.min(ATOM_DESIGN_REACH * refDScale, fitR * 0.90)
    const zoomK = Math.pow(hs, 0.72)
    const desiredR = baseR * zoomK
    const atomRadius = Math.min(fitR, Math.max(70, desiredR))
    const atomK = atomRadius / Math.max(1, d(ATOM_DESIGN_REACH))

    // Once the outer ring reaches the viewport corridor, smoothly grow icons & core inside the bounded radius
    const overflow = Math.max(0, desiredR / Math.max(1, fitR) - 1)
    const atomItemBoost = Math.min(1.26, 1 + 0.42 * overflow)
    const atomCoreBoost = Math.min(1.16, 1 + 0.28 * overflow)

    const availW = Math.max(0, w - side - atomRightPad - capGap)
    const minCapW = Math.min(Math.max(160, w * 0.34), availW * 0.44)
    const cxMax = Math.max(w * 0.5, w - atomRightPad - atomRadius)
    const cxMin = Math.min(cxMax, side + minCapW + capGap + atomRadius)
    const targetCapW = Math.min(Math.max(420, w * 0.44), d(780))
    const cxForFullCap = side + targetCapW + capGap + atomRadius
    const atomCx = Math.max(cxMin, Math.min(cxMax, Math.max(w * 0.642, cxForFullCap)))
    const atomCy = Math.max(atomTopY + atomRadius, Math.min(atomBottomY - atomRadius, h * 0.53))

    const isGames = page === "games" && !searching
    const capWidth = isGames
        ? Math.min(d(560), Math.max(0, (w - 2 * side - gamesGap) * 0.36))
        : Math.min(d(780), Math.max(0, atomCx - atomRadius - capGap - side))

    // Monotonic caption scale (independent of transient capWidth narrowing so raising zoom never shrinks text)
    const refCapW = Math.max(160, w - refSide - refRightPad - refGap - 2 * fitR)
    const capFitRef = Math.min(1, Math.max(0.50, refCapW / Math.max(1, (isGames ? 560 : 740) * refDScale)))
    const capMaxScale = Math.max(0.55, Math.min(w / 1280, (refBotY - refTopY) / 520))
    const capScale = Math.min(capMaxScale, Math.max(0.45, refDScale * capFitRef * zoomK))

    return {
        unit: unit,
        dScale: dScale,
        chromeScale: chromeScale,
        capScale: capScale,
        side: side,
        topBarBottom: topBarBottom,
        hintsReserve: hintsReserve,
        capGap: capGap,
        gamesGap: gamesGap,
        atomTopY: atomTopY,
        atomBottomY: atomBottomY,
        atomRadius: atomRadius,
        atomK: atomK,
        atomItemBoost: atomItemBoost,
        atomCoreBoost: atomCoreBoost,
        atomX: atomCx,
        atomY: atomCy,
        capWidth: capWidth,
    }
}
