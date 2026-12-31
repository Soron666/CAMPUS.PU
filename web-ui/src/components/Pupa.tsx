import React, { useEffect, useRef, useState, useCallback } from 'react'

export type PupaState =
  | 'idle' | 'walking' | 'thinking' | 'searching' | 'reading' | 'talking'
  | 'happy' | 'licking' | 'sitting' | 'sleeping' | 'dancing' | 'waving'
  | 'jumping' | 'pointing' | 'curious' | 'sleepy' | 'proud' | 'surprised'
  | 'playful' | 'stretch' | 'held' | 'shake' | 'petted'

export type PupaCostume =
  | 'everyday' | 'teacher' | 'engineer' | 'accountant' | 'librarian'
  | 'reader' | 'welcome' | 'sweater' | 'raincoat' | 'nightcap'

interface Lanes {
  floor: { x0: number; x1: number; y: number } | null
  left: { x: number; y0: number; y1: number } | null
  right: { x: number; y0: number; y1: number } | null
}

const FREE_STATES = [
  'idle', 'sitting', 'happy', 'curious', 'playful', 'sleepy',
  'proud', 'surprised', 'licking',
]

const IDLE_ACTS = ['stroll', 'stroll', 'stroll', 'sit', 'sit', 'lick', 'sleep']

export function outfitForTheDay(): PupaCostume {
  const date = new Date()
  const month = date.getMonth() + 1 // 1-12
  const hour = date.getHours()
  if (hour >= 22 || hour < 5) return 'nightcap'
  if (month >= 6 && month <= 9) return 'sweater'
  if (month === 12 || month <= 2) return 'raincoat'
  return 'everyday'
}

const BADGE_LETTER: Record<PupaCostume, string> = {
  everyday: '', welcome: '', sweater: '', raincoat: '', nightcap: '',
  teacher: 'T', engineer: 'E', accountant: 'A', librarian: 'L', reader: 'R',
}

interface PupaProps {
  /** The state the conversation asks her to be in. */
  state?: PupaState
  costume?: PupaCostume
  message?: string
  /** Bump this number to make her re-measure the room. */
  remeasure?: number
  /** Whether the gate opening is in progress (she arrives in the party hat). */
  gateOpening?: boolean
}

export const Pupa: React.FC<PupaProps> = ({
  state = 'idle',
  costume,
  message,
  remeasure = 0,
  gateOpening = false,
}) => {
  const catRef = useRef<HTMLButtonElement>(null)
  const bubbleRef = useRef<HTMLDivElement>(null)
  const floorRef = useRef<HTMLDivElement>(null)

  // The cat's own state.  It is real React state, so every pose she
  // takes on her own account — a stroll, a sit, a sleep — actually
  // repaints her, and the walking animation plays while she walks.
  const [catState, setCatState] = useState<PupaState>('idle')
  const [facing, setFacing] = useState<'left' | 'right'>('right')
  const [bubbleOn, setBubbleOn] = useState(false)
  const [entering, setEntering] = useState(false)
  const [walking, setWalking] = useState(false)
  const [gaze, setGaze] = useState({ x: 0, y: 0 })
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null)
  const [sayText, setSayText] = useState('')

  const posRef = useRef<{ x: number; y: number }>({ x: 266, y: 300 })
  const lanesRef = useRef<Lanes>({ floor: null, left: null, right: null })
  const walkTimer = useRef<number | null>(null)
  const walkToken = useRef(0)
  const idleTimer = useRef<number | null>(null)
  const bubbleTimer = useRef<number | null>(null)
  const stateRef = useRef<PupaState>('idle')
  const walkingRef = useRef(false)
  const pointingRef = useRef(false)

  const WIDTH = 78
  const HEIGHT = 132

  // The conversation's state is a request: she obeys it.
  useEffect(() => {
    if (state) setCatState(state)
  }, [state])

  // Keep the ref honest for the timers.
  useEffect(() => {
    stateRef.current = catState
  }, [catState])

  // ── the lanes: measure the room ─────────────────────────────
  const measure = useCallback(() => {
    const main = document.querySelector('main.main') as HTMLElement | null
    if (!main) return
    const mr = main.getBoundingClientRect()
    const colW = Math.min(780, mr.width)
    const margin = (mr.width - colW) / 2
    const tight = margin < WIDTH + 12
    // The floor: the edge of the composer — the line where the
    // conversation ends and the input begins.  Her FEET are on it.
    let floorTop = mr.bottom - HEIGHT
    if (floorRef.current) {
      floorTop = floorRef.current.getBoundingClientRect().top
    }
    const floorY = floorTop - HEIGHT
    const colLeft = mr.left + margin + (tight ? 48 : 0)
    const colRight = colLeft + colW
    let top = mr.top
    const bar = document.querySelector('.topbar')
    if (bar) top = (bar as HTMLElement).getBoundingClientRect().bottom
    top = Math.min(top + 8, floorY)
    const next: Lanes = {
      floor: { y: floorY, x0: mr.left + 6, x1: mr.right - 6 },
      left: colLeft - mr.left > WIDTH + 12 ? { x: mr.left + margin / 2, y0: top, y1: floorY } : null,
      right: mr.right - colRight > WIDTH + 12 ? { x: colRight + (mr.right - colRight) / 2, y0: top, y1: floorY } : null,
    }
    lanesRef.current = next
    // Put her where she belongs if she has never been placed;
    // otherwise clamp her onto a lane, because the room moved.
    if (!posRef.current.x && !posRef.current.y) {
      const p = next.floor
        ? { x: next.floor.x0, y: next.floor.y }
        : { x: 266, y: Math.round(mr.top + mr.height * 0.6) }
      posRef.current = p
      setPos(p)
    } else {
      const clamped = clampToLanes(next, posRef.current.x, posRef.current.y)
      posRef.current = clamped
      setPos(clamped)
    }
  }, [])

  function clampToLanes(L: Lanes, x: number, y: number) {
    let best: { x: number; y: number; d: number } | null = null
    const consider = (px: number, py: number) => {
      const d = Math.abs(px - x) + Math.abs(py - y)
      if (!best || d < best.d) best = { x: px, y: py, d }
    }
    if (L.floor) consider(Math.max(L.floor.x0, Math.min(L.floor.x1, x)), L.floor.y)
    if (L.left) consider(L.left.x, Math.max(L.left.y0, Math.min(L.left.y1, y)))
    if (L.right) consider(L.right.x, Math.max(L.right.y0, Math.min(L.right.y1, y)))
    return best ? { x: best.x, y: best.y } : { x, y }
  }

  function onLane(L: Lanes, x: number, y: number) {
    if (L.floor && Math.abs(y - L.floor.y) < 3 && x >= L.floor.x0 - 1 && x <= L.floor.x1 + 1) return true
    if (L.left && Math.abs(x - L.left.x) < 3 && y >= L.left.y0 - 1 && y <= L.left.y1 + 1) return true
    if (L.right && Math.abs(x - L.right.x) < 3 && y >= L.right.y0 - 1 && y <= L.right.y1 + 1) return true
    return false
  }

  function laneOf(L: Lanes, x: number, y: number) {
    if (L.floor && Math.abs(y - L.floor.y) < 3) return 'floor'
    if (L.left && Math.abs(x - L.left.x) < 3) return 'left'
    if (L.right && Math.abs(x - L.right.x) < 3) return 'right'
    return 'floor'
  }

  function meeting(L: Lanes, from: string, to: string) {
    const points: Array<{ x: number; y: number }> = []
    if (from === to || !L.floor) return points
    const via: Array<{ x: number; y: number }> = []
    if (from === 'left' || to === 'left') {
      if (L.left) via.push({ x: L.left.x, y: L.floor.y })
    }
    if (from === 'right' || to === 'right') {
      if (L.right) via.push({ x: L.right.x, y: L.floor.y })
    }
    if (!via.length && L.floor) via.push({ x: L.floor.x0, y: L.floor.y })
    return via
  }

  // ── walking ─────────────────────────────────────────────────
  const place = useCallback((x: number, y: number) => {
    posRef.current = { x, y }
    setPos({ x, y })
    positionBubble(x, y)
  }, [])

  function positionBubble(x: number, y: number) {
    const bubble = bubbleRef.current
    if (!bubble) return
    const width = bubble.offsetWidth || 200
    const height = bubble.offsetHeight || 40
    const centre = x + WIDTH / 2
    const max = Math.max(0, window.innerWidth - width)
    const left = Math.max(0, Math.min(max, centre - width / 2))
    bubble.style.left = left + 'px'
    const above = y - height - 10
    bubble.classList.toggle('below', above < 6)
    const top = above >= 6 ? above : y + HEIGHT + 10
    const highest = Math.max(6, window.innerHeight - height - 6)
    bubble.style.top = Math.max(6, Math.min(highest, top)) + 'px'
    const tail = Math.round(Math.max(10, Math.min(width - 10, centre - left)))
    bubble.style.setProperty('--tail-x', tail + 'px')
  }

  const pace = useCallback((distance: number, seconds: number | null | undefined) => {
    if (seconds) return seconds
    return Math.max(0.8, Math.min(3.2, 0.5 + distance / 180))
  }, [])

  const walkTo = useCallback((tx: number, ty: number, seconds?: number | null, done?: () => void) => {
    walkToken.current += 1
    const token = walkToken.current
    if (walkTimer.current) {
      clearTimeout(walkTimer.current)
      walkTimer.current = null
    }
    setWalking(false)
    walkingRef.current = false
    measure()
    const target = onLane(lanesRef.current, tx, ty === undefined ? posRef.current.y : ty)
      ? { x: tx, y: ty === undefined ? posRef.current.y : ty }
      : clampToLanes(lanesRef.current, tx, ty === undefined ? posRef.current.y : ty)
    const here = laneOf(lanesRef.current, posRef.current.x, posRef.current.y)
    const there = laneOf(lanesRef.current, target.x, target.y)
    let points = [target]
    if (here !== there) points = meeting(lanesRef.current, here, there).concat([target])

    const self = { index: 0 }
    let px = posRef.current.x
    let py = posRef.current.y
    function next() {
      // A walk that has been stopped stops here.
      if (token !== walkToken.current) return
      if (self.index >= points.length) {
        if (walkTimer.current) clearTimeout(walkTimer.current)
        setWalking(false)
        walkingRef.current = false
        if (done) done()
        else walkTimer.current = window.setTimeout(() => {
          if (stateRef.current === 'walking') setCatState('idle')
        }, 220)
        return
      }
      const p = points[self.index++]
      const dx = p.x - px
      const dy = p.y - py
      const dist = Math.sqrt(dx * dx + dy * dy)
      const secs = pace(dist, seconds)
      px = p.x
      py = p.y
      if (Math.abs(dx) > 6) setFacing(dx < 0 ? 'left' : 'right')
      if (secs < 0.05) {
        place(p.x, p.y)
        walkTimer.current = window.setTimeout(next, 60)
        return
      }
      setWalking(true)
      walkingRef.current = true
      setCatState('walking')
      const cat = catRef.current
      if (cat) {
        cat.style.transitionDuration = secs.toFixed(2) + 's'
        // The stride animation keeps time with the walk: a long walk
        // takes longer steps, the way the old script set it.
        cat.style.setProperty('--stride-seconds', Math.max(0.4, secs / 3).toFixed(2) + 's')
        cat.style.left = Math.round(p.x) + 'px'
        cat.style.top = Math.round(p.y) + 'px'
      }
      place(p.x, p.y)
      walkTimer.current = window.setTimeout(next, secs * 1000)
    }
    next()
  }, [measure, pace, place])

  const stroll = useCallback(() => {
    const L = lanesRef.current
    const options: string[] = []
    if (L.floor) options.push('floor')
    if (L.left) options.push('left')
    if (L.right) options.push('right')
    if (!options.length) return
    const name = options[Math.floor(Math.random() * options.length)]
    if (name === 'floor' && L.floor) {
      const span = Math.max(20, L.floor.x1 - L.floor.x0)
      walkTo(L.floor.x0 + Math.random() * span, L.floor.y)
    } else if (name === 'left' && L.left) {
      const reach = Math.max(20, L.left.y1 - L.left.y0)
      walkTo(L.left.x, L.left.y0 + Math.random() * reach)
    } else if (name === 'right' && L.right) {
      const reach = Math.max(20, L.right.y1 - L.right.y0)
      walkTo(L.right.x, L.right.y0 + Math.random() * reach)
    }
  }, [walkTo])

  // One pose of her own, then back to idle so the roll can start again.
  const doPose = useCallback((pose: PupaState, ms: number) => {
    setCatState(pose)
    window.setTimeout(() => {
      if (stateRef.current === pose) setCatState('idle')
    }, ms)
  }, [])

  const scheduleWalk = useCallback((delay: number) => {
    if (idleTimer.current) clearTimeout(idleTimer.current)
    idleTimer.current = window.setTimeout(() => {
      const wait = 5200 + Math.random() * 6000
      // She only does something of her own accord when she is free:
      // not while she is showing you where the answer is, not in the
      // middle of a walk, and not while she is busy with the question.
      if (!pointingRef.current && !walkingRef.current && stateRef.current === 'idle') {
        const act = IDLE_ACTS[Math.floor(Math.random() * IDLE_ACTS.length)]
        if (act === 'sleep') {
          // A cat that has just gone to sleep stays asleep a while.
          setCatState('sleeping')
          window.setTimeout(() => {
            if (stateRef.current === 'sleeping') setCatState('idle')
          }, 9000 + Math.random() * 9000)
        } else if (act === 'stroll') {
          stroll()
        } else if (act === 'sit') {
          doPose('sitting', 5000 + Math.random() * 5000)
        } else if (act === 'lick') {
          doPose('licking', 3000 + Math.random() * 2500)
        }
      }
      scheduleWalk(wait)
    }, delay || 5200)
  }, [stroll, doPose])

  const say = useCallback((text: string, ms?: number) => {
    setSayText(text)
    setBubbleOn(true)
    if (bubbleTimer.current) clearTimeout(bubbleTimer.current)
    bubbleTimer.current = window.setTimeout(() => {
      setBubbleOn(false)
      setSayText('')
    }, ms || 3400)
  }, [])

  // Mount: measure, place her, start the idle roll.
  useEffect(() => {
    measure()
    // She starts at the left end of her floor, the way a cat that has
    // just walked into a room stands.  The first placement is not a
    // walk: she is already standing where she belongs.
    const L = lanesRef.current
    if (L.floor) {
      const cat = catRef.current
      if (cat) cat.style.transition = 'none'
      place(L.floor.x0, L.floor.y)
      requestAnimationFrame(() => {
        if (cat) cat.style.transition = ''
      })
    }
    scheduleWalk(4600)
    const onResize = () => { measure() }
    window.addEventListener('resize', onResize)
    return () => {
      window.removeEventListener('resize', onResize)
      if (idleTimer.current) clearTimeout(idleTimer.current)
      if (walkTimer.current) clearTimeout(walkTimer.current)
      if (bubbleTimer.current) clearTimeout(bubbleTimer.current)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Re-measure when the room moves (a message arrived, the page grew).
  useEffect(() => {
    if (remeasure > 0) {
      measure()
      // A walk in progress is left alone: it measures the room when it starts.
      if (!walkingRef.current && lanesRef.current.floor) {
        const cat = catRef.current
        if (cat) cat.style.transition = 'none'
        place(posRef.current.x, posRef.current.y)
        requestAnimationFrame(() => { if (cat) cat.style.transition = '' })
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [remeasure])

  // Gate opening: she arrives in the party hat, waves, says hello,
  // and then the wave ends — the old app waved for a moment and went
  // back to standing on her floor.
  useEffect(() => {
    if (gateOpening) {
      setEntering(true)
      setCatState('waving')
      say('Hello. I am PUPA — sign in and I will answer for you.', 5200)
      const t = window.setTimeout(() => setEntering(false), 1100)
      // The wave-end timer is deliberately NOT cleared when the gate
      // opening flag flips: the opening ends long before the wave
      // does, and clearing it here would leave her waving forever.
      window.setTimeout(() => {
        if (stateRef.current === 'waving') setCatState('idle')
      }, 4000)
      return () => clearTimeout(t)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gateOpening])

  // The eyes follow the mouse, once a frame, not once per move.
  useEffect(() => {
    let frame: number | null = null
    let pending: { x: number; y: number } | null = null
    const onMove = (e: PointerEvent) => {
      pending = { x: e.clientX, y: e.clientY }
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = null
        if (!pending) return
        const { x, y } = pending
        const cat = catRef.current
        if (!cat) return
        const box = cat.getBoundingClientRect()
        const headX = box.left + box.width * 0.5
        const headY = box.top + box.height * 0.22
        const dx = x - headX
        const dy = y - headY
        const distance = Math.sqrt(dx * dx + dy * dy) || 1
        const reach = Math.max(0, Math.min(1, 300 / distance))
        setGaze({
          x: (dx / distance) * 2.6 * reach,
          y: (dy / distance) * 1.8 * reach,
        })
      })
    }
    document.addEventListener('pointermove', onMove)
    return () => {
      document.removeEventListener('pointermove', onMove)
      if (frame) cancelAnimationFrame(frame)
    }
  }, [])

  // Sleep when the page is hidden, wake with a stretch.
  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden) {
        if (FREE_STATES.includes(stateRef.current)) setCatState('sleeping')
      } else if (stateRef.current === 'sleeping') {
        setCatState('stretch')
        say('I was dozing. Hello.', 3000)
        window.setTimeout(() => {
          if (stateRef.current === 'stretch') setCatState('idle')
        }, 2400)
      }
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Tap her: she says hello, exactly as the old app did.
  const onTap = () => {
    if (!FREE_STATES.includes(stateRef.current)) return
    setCatState('happy')
    say('Hello, I am PUPA. How can I help you?', 4200)
    window.setTimeout(() => { if (stateRef.current === 'happy') setCatState('idle') }, 4200)
  }

  // Drag her: held pose, then she is put down.  Matches the old HTML
  // exactly: 0s transition during drag, 4px click-vs-drag threshold,
  // held nag speech, held-tilt lean, shake-and-walk-home on put down.
  const dragRef = useRef({
    startX: 0, startY: 0,
    originX: 0, originY: 0,
    moved: false,
    swing: 0,
    heldTimer: null,
  })
  const petLast = useRef<number | null>(null)
  const petDistance = useRef(0)
  const petStrokes = useRef(0)

  const nagAboutBeingHeld = () => {
    const lines = [
      'I am being carried. Say nothing.',
      'Put me down.',
      'Put me down.',
      'I want down.',
      'Down. Now.',
      'Put me down.',
      'I am being carried. Say nothing.',
    ]
    let index = 0
    say(lines[0], 2400)
    if (dragRef.current.heldTimer) clearInterval(dragRef.current.heldTimer)
    dragRef.current.heldTimer = window.setInterval(() => {
      index = (index + 1) % lines.length
      say(lines[index], 2400)
    }, 2300)
  }

  const stopNag = () => {
    if (dragRef.current.heldTimer) {
      clearInterval(dragRef.current.heldTimer)
      dragRef.current.heldTimer = null
    }
  }

  const onDragMove = (e: PointerEvent) => {
    const dx = e.clientX - dragRef.current.startX
    const dy = e.clientY - dragRef.current.startY
    if (!dragRef.current.moved && Math.abs(dx) + Math.abs(dy) > 4) {
      dragRef.current.moved = true
      setCatState('held')
      nagAboutBeingHeld()
    }
    if (!dragRef.current.moved) return
    dragRef.current.originX = dragRef.current.originX || posRef.current.x
    dragRef.current.originY = dragRef.current.originY || posRef.current.y
    const nx = dragRef.current.originX + dx
    const ny = dragRef.current.originY + dy
    posRef.current = { x: nx, y: ny }
    const cat = catRef.current
    if (cat) {
      cat.style.left = Math.round(nx) + 'px'
      cat.style.top = Math.round(ny) + 'px'
    }
    // Lean: she goes over with the hand that carries her, smoothing the tilt.
    const wanted = Math.max(-18, Math.min(18, dx * 0.16))
    dragRef.current.swing = dragRef.current.swing * 0.75 + wanted * 0.25
    if (cat) {
      cat.style.setProperty('--held-tilt', dragRef.current.swing.toFixed(1) + 'deg')
    }
    positionBubble(nx, ny)
  }

  const onDragUp = () => {
    document.removeEventListener('pointermove', onDragMove)
    document.removeEventListener('pointerup', onDragUp)
    dragRef.current.dragging = false
    stopNag()
    const cat = catRef.current
    if (cat) {
      cat.style.setProperty('--held-tilt', '0deg')
    }
    if (dragRef.current.moved) {
      // She shakes herself off before she goes anywhere.
      setCatState('shake')
      // requestAnimationFrame separates the shake render from the walk.
      requestAnimationFrame(() => {
        const home = clampToLanes(lanesRef.current, posRef.current.x, posRef.current.y)
        walkTo(home.x, home.y, 0.9)
        window.setTimeout(() => {
          if (stateRef.current === 'shake') setCatState('idle')
        }, 1800)
        say('There is where I belong.', 2400)
      })
    }
  }

  const onPointerDown = (e: React.PointerEvent) => {
    const cat = catRef.current
    if (!cat) return
    dragRef.current = {
      startX: e.clientX, startY: e.clientY,
      originX: posRef.current.x, originY: posRef.current.y,
      moved: false,
      swing: 0,
      heldTimer: null,
    }
    cat.style.transitionDuration = '0s'
    document.addEventListener('pointermove', onDragMove)
    document.addEventListener('pointerup', onDragUp)
    e.preventDefault()
  }

  const onCatPointerMove = (e: React.PointerEvent) => {
    // Petting: a short movement of the mouse over her. Fingers/touch must not count.
    if (e.nativeEvent.pointerType !== 'mouse') return
    const now = performance.now()
    if (petLast.current && now - petLast.current < 400) {
      petDistance.current += Math.abs(e.movementX) + Math.abs(e.movementY)
      if (petDistance.current > 120) {
        petDistance.current = 0
        petStrokes.current += 1
        if (petStrokes.current >= 3 && FREE_STATES.includes(stateRef.current)) {
          setCatState('petted')
          say('Purrrr. That is nice.', 2600)
          window.setTimeout(() => { if (stateRef.current === 'petted') setCatState('happy') }, 2600)
          petStrokes.current = 0
        }
      }
    } else {
      petDistance.current = 0
      petStrokes.current = 0
    }
    petLast.current = now
  }

  const onPointerUp = () => {
    // Handled by document-level onDragUp; React's own pointerup on the
    // element fires too, but the document listener already cleaned up.
  }

  const costumeClass = costume || outfitForTheDay()
  const classes = [
    'pupa',
    'is-' + catState,
    'is-' + costumeClass,
    facing === 'left' ? 'is-facing-left' : '',
    entering ? 'is-entering' : '',
    walking ? 'is-walking-live' : '',
  ].filter(Boolean).join(' ')

  const bubbleText = sayText || message || ''

  return (
    <>
      <div className="pupa-stage" id="pupaStage">
        <div className="pupa-pointer" id="pupaPointer" aria-hidden="true"></div>
        <div
          ref={bubbleRef}
          className={'pupa-bubble' + (bubbleOn && bubbleText ? ' on' : '')}
          id="pupaBubble"
          aria-hidden="true"
        >
          <span id="pupaBubbleText">{bubbleText}</span>
        </div>
        <button
          ref={catRef}
          className={classes}
          id="pupa"
          type="button"
          draggable={false}
          style={pos ? { left: Math.round(pos.x) + 'px', top: Math.round(pos.y) + 'px' } : undefined}
          title="PUPA — drag her anywhere, pet her with the mouse, or click to hear what she can do"
          aria-label="PUPA, the assistant. Drag her anywhere, pet her with the mouse, or click to hear what she can do."
          onClick={onTap}
          onPointerDown={onPointerDown}
          onPointerMove={onCatPointerMove}
          onPointerUp={onPointerUp}
        >
          <span className="pupa-kit" id="pupaKit">
            <span className="pupa-hop" id="pupaHop">
              <svg
                className="pupa-art"
                viewBox="14 0 72 122"
                preserveAspectRatio="xMidYMax meet"
                xmlns="http://www.w3.org/2000/svg"
                aria-hidden="true"
                focusable="false"
              >
                <g
                  className="pupa-stand"
                  style={{
                    ['--j-torso' as string]: '50px 68px',
                    ['--j-head' as string]: '50px 44px',
                    ['--j-tail' as string]: '38px 84px',
                    ['--j-ears' as string]: '50px 20px',
                    ['--j-eyes' as string]: '50px 26px',
                    ['--j-tongue' as string]: '50px 36px',
                    ['--j-mouth' as string]: '50px 35px',
                    ['--j-forepaw' as string]: '69px 72px',
                    ['--gaze-x' as string]: gaze.x.toFixed(2) + 'px',
                    ['--gaze-y' as string]: gaze.y.toFixed(2) + 'px',
                    ['--held-tilt' as string]: '0deg',
                  }}
                >
                  <g className="pupa-tail">
                    <path className="cat-tail-outline" d="M38 84 C 25 90 17 78 24 68" />
                    <path className="cat-tail-stem" d="M38 84 C 25 90 17 78 24 68" />
                    <circle className="cat-tail-tip" cx="24" cy="66" r="3.4" />
                  </g>
                  <g className="pupa-leg pupa-leg-back">
                    <path className="cat-limb-outline" d="M40 88 L38 112" />
                    <path className="cat-limb cat-limb-back" d="M40 88 L38 112" />
                    <ellipse className="cat-foot" cx="38" cy="115" rx="6" ry="3.4" />
                  </g>
                  <g className="pupa-carried-leg pupa-carried-leg-back">
                    <path className="cat-limb-outline" d="M41 87 Q34 93 35 101" />
                    <path className="cat-limb cat-limb-back" d="M41 87 Q34 93 35 101" />
                    <ellipse className="cat-foot cat-paw-back" cx="33.8" cy="103" rx="5.2" ry="3.1" transform="rotate(-30 33.8 103)" />
                  </g>
                  <g className="pupa-torso">
                    <path className="cat-body" d="M38 44 Q50 40 62 44 Q67 66 63 92 Q50 97 37 92 Q33 66 38 44 Z" />
                    <ellipse className="cat-belly" cx="50" cy="72" rx="10.5" ry="13" />
                  </g>
                  <g className="pupa-cloth pupa-cloth-coat">
                    <path className="cat-coat" d="M36.5 44 Q50 39 63.5 44 Q68.5 66 64 92.5 Q50 97.5 36 92.5 Q31.5 66 36.5 44 Z" />
                    <path className="cat-fur" d="M50 45 L44 60 L50 72 L56 60 Z" />
                    <path className="cat-coat-seam" d="M50 72 L50 94" />
                  </g>
                  <g className="pupa-cloth pupa-cloth-vest">
                    <path className="cat-vest" d="M36.5 44 Q50 39 63.5 44 Q68.5 66 64 92.5 Q50 97.5 36 92.5 Q31.5 66 36.5 44 Z" />
                    <path className="cat-fur" d="M50 45 L44 60 L50 72 L56 60 Z" />
                    <rect className="cat-vest-pocket" x="38" y="80" width="8" height="6" rx="1.5" />
                    <rect className="cat-vest-pocket" x="54" y="80" width="8" height="6" rx="1.5" />
                  </g>
                  <g className="pupa-cloth pupa-cloth-overalls">
                    <path className="cat-overalls" d="M36.5 44 Q50 39 63.5 44 Q68.5 66 64 92.5 Q50 97.5 36 92.5 Q31.5 66 36.5 44 Z" />
                    <path className="cat-overalls-strap" d="M43 46 L46 60" />
                    <path className="cat-overalls-strap" d="M57 46 L54 60" />
                    <path className="cat-overalls-bib" d="M43 58 L57 58 L59 74 L41 74 Z" />
                  </g>
                  <g className="pupa-arm pupa-arm-back">
                    <path className="cat-limb-outline" d="M37 52 Q29 60 30 70" />
                    <path className="cat-limb cat-limb-back" d="M37 52 Q29 60 30 70" />
                    <circle className="cat-paw-pad cat-paw-back" cx="29.5" cy="71.5" r="4.4" />
                  </g>
                  <g className="pupa-carried-arm-out">
                    <path className="cat-limb-outline cat-limb-outline-slim" d="M36 52 Q24 52 15 46" />
                    <path className="cat-limb cat-limb-arm cat-limb-slim" d="M36 52 Q24 52 15 46" />
                    <g className="pupa-carried-paw-out">
                      <ellipse className="cat-paw-pad" cx="13" cy="45" rx="5.6" ry="4.8" transform="rotate(-24 13 45)" />
                      <path className="cat-toe" d="M9.2 46.8 L7.9 48.4 M12.4 48.2 L11.4 50 M15.6 46.4 L15 48.4" />
                      <path className="cat-thumb" d="M17.8 43 Q20.6 42 20.8 44.4 Q19.8 46.4 17.6 46" />
                    </g>
                  </g>
                  <g className="pupa-badge">
                    <circle className="cat-badge-disc" cx="50" cy="60" r="5.6" />
                    <text className="cat-badge-letter" id="pupaBadge" x="50" y="62.8">{BADGE_LETTER[costumeClass] || 'T'}</text>
                  </g>
                  <g className="pupa-prop pupa-prop-wrench">
                    <path className="cat-wrench" d="M69 72 L76 65" />
                    <path className="cat-wrench-head" d="M74.4 66.4 a 3.4 3.4 0 1 0 4.2 4.2 l -2.6 -2.6" />
                  </g>
                  <g className="pupa-prop pupa-prop-calculator">
                    <rect className="cat-calc" x="63" y="58" width="15" height="20" rx="3" />
                    <rect className="cat-calc-screen" x="65.5" y="60.5" width="10" height="5" rx="1" />
                    <g className="cat-calc-keys">
                      <circle className="cat-calc-key" cx="66.8" cy="68.5" r="1.1" />
                      <circle className="cat-calc-key" cx="70.8" cy="68.5" r="1.1" />
                      <circle className="cat-calc-key" cx="74.8" cy="68.5" r="1.1" />
                      <circle className="cat-calc-key" cx="66.8" cy="72.5" r="1.1" />
                      <circle className="cat-calc-key" cx="70.8" cy="72.5" r="1.1" />
                      <circle className="cat-calc-key" cx="74.8" cy="72.5" r="1.1" />
                    </g>
                  </g>
                  <g className="pupa-prop pupa-prop-book">
                    <path className="cat-book-page" d="M50 68 Q42 63 33 66 L33 82 Q42 79 50 84 Z" />
                    <path className="cat-book-page" d="M50 68 Q58 63 67 66 L67 82 Q58 79 50 84 Z" />
                    <path className="cat-book-line" d="M50 68 L50 84" />
                  </g>
                  <g className="pupa-leg pupa-leg-front">
                    <path className="cat-limb" d="M62 88 L64 112" />
                    <ellipse className="cat-foot" cx="64" cy="115" rx="6" ry="3.4" />
                  </g>
                  <g className="pupa-carried-leg pupa-carried-leg-front">
                    <path className="cat-limb" d="M57 88 Q63 94 61 102" />
                    <ellipse className="cat-foot" cx="59" cy="104" rx="5.4" ry="3.2" transform="rotate(24 59 104)" />
                  </g>
                  <g className="pupa-arm pupa-arm-front">
                    <path className="cat-limb cat-limb-arm" d="M63 52 Q73 60 70 71" />
                    <g className="pupa-forepaw">
                      <circle className="cat-paw-pad" cx="69" cy="72.5" r="4.8" />
                      <path className="cat-toe" d="M66.6 74.8 L67 77 M69 75.4 L69 77.6 M71.4 74.8 L70.8 77" />
                    </g>
                  </g>
                  <g className="pupa-prop pupa-prop-magnifier">
                    <circle className="cat-lens-glass" cx="75" cy="55" r="8" />
                    <circle className="cat-lens-ring" cx="75" cy="55" r="8" />
                    <path className="cat-lens-handle" d="M72 62.4 L69.6 68.4" />
                  </g>
                  <g className="pupa-collar">
                    <path className="cat-collar" d="M37 40 Q50 48 63 40 L63 46 Q50 54 37 46 Z" />
                    <circle className="cat-bell" cx="50" cy="50" r="3.2" />
                  </g>
                  <g className="pupa-cloth pupa-cloth-welcome">
                    <path className="cat-bow-left" d="M50 45 L42 40.5 L42 49.5 Z" />
                    <path className="cat-bow-right" d="M50 45 L58 40.5 L58 49.5 Z" />
                    <circle className="cat-bow-knot" cx="50" cy="45" r="2.1" />
                  </g>
                  <g className="pupa-cloth pupa-cloth-sweater">
                    <path className="cat-sweater" d="M36.5 44 Q50 39 63.5 44 Q68.5 66 64 92.5 Q50 97.5 36 92.5 Q31.5 66 36.5 44 Z" />
                    <path className="cat-sweater-rib" d="M37 43 Q50 52 63 43 L63.5 49 Q50 58 36.5 49 Z" />
                    <path className="cat-sweater-knit" d="M42 58 L42 88 M50 56 L50 89 M58 58 L58 88" />
                    <path className="cat-sweater-knit" d="M39 68 L61 68 M39 78 L61 78" />
                  </g>
                  <g className="pupa-cloth pupa-cloth-raincoat">
                    <path className="cat-raincoat" d="M36.5 44 Q50 39 63.5 44 Q68.5 66 64 92.5 Q50 97.5 36 92.5 Q31.5 66 36.5 44 Z" />
                    <path className="cat-raincoat-flap" d="M43 45 L50 76 L57 45 L60 46 L53 80 L47 80 L40 46 Z" />
                    <circle className="cat-raindrop" cx="40" cy="64" r="1.2" />
                    <circle className="cat-raindrop" cx="60.5" cy="72" r="1.2" />
                    <circle className="cat-raindrop" cx="46" cy="86" r="1.2" />
                    <circle className="cat-raindrop" cx="56" cy="56" r="1.2" />
                  </g>
                  <g className="pupa-cloth pupa-cloth-scarf">
                    <path className="cat-scarf" d="M37 39 Q50 50 63 39 L64.5 49 Q50 60 35.5 49 Z" />
                    <path className="cat-scarf-tail" d="M57 47 L64 48 L62.5 66 L56 61 Z" />
                    <path className="cat-scarf-knit" d="M40 47 L60 47" />
                  </g>
                  <g className="pupa-head">
                    <g className="pupa-ears">
                      <path className="cat-ear" d="M32 20 L35 3 L47 12 Z" />
                      <path className="cat-ear-inner" d="M35.4 17.6 L37 8.4 L43.4 13.4 Z" />
                      <path className="cat-ear" d="M68 20 L65 3 L53 12 Z" />
                      <path className="cat-ear-inner" d="M64.6 17.6 L63 8.4 L56.6 13.4 Z" />
                    </g>
                    <ellipse className="cat-head" cx="50" cy="27" rx="18.5" ry="16.5" />
                    <ellipse className="cat-muzzle" cx="50" cy="33" rx="8" ry="5.5" />
                    <g className="pupa-gaze">
                      <g className="pupa-eyes">
                        <ellipse className="cat-eye" cx="43" cy="26" rx="3.3" ry="3.8" />
                        <ellipse className="cat-eye" cx="57" cy="26" rx="3.3" ry="3.8" />
                        <circle className="cat-glint" cx="44.2" cy="24.6" r="1.1" />
                        <circle className="cat-glint" cx="58.2" cy="24.6" r="1.1" />
                      </g>
                    </g>
                    <ellipse className="cat-cheek" cx="36.5" cy="32" rx="4.2" ry="2.6" />
                    <ellipse className="cat-cheek" cx="63.5" cy="32" rx="4.2" ry="2.6" />
                    <path className="cat-nose" d="M50 30 L46.8 33.4 L53.2 33.4 Z" />
                    <g className="pupa-mouth">
                      <path className="cat-mouth-line" d="M50 33.4 L50 36 M50 36 Q46.6 39 44 36.4 M50 36 Q53.4 39 56 36.4" />
                    </g>
                    <g className="pupa-mouth-open">
                      <ellipse className="cat-mouth-gap" cx="50" cy="35.6" rx="3.8" ry="2.6" />
                    </g>
                    <g className="pupa-tongue">
                      <path className="cat-tongue-shape" d="M46.8 36.4 Q50 44 53.2 36.4 Z" />
                    </g>
                    <g className="cat-whiskers">
                      <path className="cat-whisker" d="M35 30 L24 27 M35 33 L23 34" />
                      <path className="cat-whisker" d="M65 30 L76 27 M65 33 L77 34" />
                    </g>
                    <g className="pupa-glasses">
                      <circle className="cat-lens" cx="43" cy="26" r="5.6" />
                      <circle className="cat-lens" cx="57" cy="26" r="5.6" />
                      <path className="cat-bridge" d="M48.6 26 L51.4 26" />
                    </g>
                    <g className="pupa-visor">
                      <path className="cat-visor" d="M33 20 Q50 15 67 20 L67 28 Q50 23 33 28 Z" />
                      <path className="cat-visor-edge" d="M33 28 Q50 23 67 28" />
                    </g>
                    <g className="pupa-hat">
                      <path className="cat-hat-dome" d="M31 19 Q50 -4 69 19 Z" />
                      <rect className="cat-hat-brim" x="26" y="17" width="48" height="5" rx="2.5" />
                      <path className="cat-hat-ridge" d="M50 1 L50 17" />
                    </g>
                    <g className="pupa-hat-party">
                      <path className="cat-party-hat" d="M39 18 Q50 -8 61 18 Z" />
                      <path className="cat-party-band" d="M42.5 13 L57.5 13" />
                      <circle className="cat-party-pom" cx="50" cy="4.5" r="3.4" />
                    </g>
                    <g className="pupa-hat-nightcap">
                      <path className="cat-nightcap" d="M33 19 Q50 1 67 19 Q50 13 33 19 Z" />
                      <rect className="cat-nightcap-band" x="31" y="15" width="38" height="6" rx="3" />
                      <circle className="cat-nightcap-pom" cx="50" cy="3" r="3.6" />
                    </g>
                    <g className="pupa-carried-paw-up">
                      <path className="cat-limb-outline" d="M62 48 Q70 38 62 29" />
                      <path className="cat-limb cat-limb-arm" d="M62 48 Q70 38 62 29" />
                      <g className="pupa-carried-paw-face">
                        <ellipse className="cat-paw-pad" cx="56.5" cy="25" rx="6" ry="5.2" transform="rotate(16 56.5 25)" />
                        <path className="cat-toe" d="M52 22 L51 18.8 M55.6 20 L55.8 16.6 M59.2 21 L61 17.8" />
                        <path className="cat-thumb" d="M61.8 28 Q64.6 28.6 63.8 30.8 Q61 32 59.6 29.6" />
                      </g>
                    </g>
                  </g>
                </g>
                <g className="pupa-loaf">
                  <path className="cat-loaf-body" d="M20 112 C 20 84 29 69 45 68 C 61 69 70 84 70 112 C 57 117 33 117 20 112 Z" />
                  <ellipse className="cat-loaf-belly" cx="37" cy="105" rx="15" ry="6.5" />
                  <g className="pupa-loaf-tail">
                    <path className="cat-tail-outline" d="M22 102 C 24 113 38 117 55 113 C 65 110 67 103 61 100 C 59 98.8 57 99.6 56 101.4" />
                    <path className="cat-tail-stem" d="M22 102 C 24 113 38 117 55 113 C 65 110 67 103 61 100 C 59 98.8 57 99.6 56 101.4" />
                    <circle className="cat-tail-tip" cx="56" cy="101.4" r="2.8" />
                  </g>
                  <path className="cat-collar" d="M26 100 Q37 109 48 100 L49 104 Q37 113 25 104 Z" />
                  <circle className="cat-bell" cx="37" cy="109.5" r="2.4" />
                  <g className="pupa-loaf-head">
                    <g className="pupa-loaf-ears">
                      <path className="cat-ear" d="M26 85 L22.5 73 L34 79 Z" />
                      <path className="cat-ear-inner" d="M28.2 83 L26 76 L31.6 80 Z" />
                      <path className="cat-ear" d="M48 85 L51.5 73 L40 79 Z" />
                      <path className="cat-ear-inner" d="M45.8 83 L48 76 L42.4 80 Z" />
                    </g>
                    <ellipse className="cat-head" cx="37" cy="91" rx="13" ry="11" />
                    <ellipse className="cat-muzzle" cx="37" cy="96" rx="5.4" ry="3.6" />
                    <g className="pupa-loaf-eyes">
                      <path className="cat-eye-line" d="M30 88.5 Q33 91 36 88.5" />
                      <path className="cat-eye-line" d="M38 88.5 Q41 91 44 88.5" />
                    </g>
                    <ellipse className="cat-cheek" cx="25.5" cy="94" rx="3" ry="1.8" />
                    <ellipse className="cat-cheek" cx="48.5" cy="94" rx="3" ry="1.8" />
                    <path className="cat-nose" d="M37 93 L34.6 95.2 L39.4 95.2 Z" />
                    <path className="cat-mouth-line" d="M37 95.2 L37 97 M37 97 Q34.8 99 32.8 96.8 M37 97 Q39.2 99 41.2 96.8" />
                    <g className="cat-whiskers">
                      <path className="cat-whisker" d="M29 92.5 L23 91.5 M29 95 L23 96.5" />
                      <path className="cat-whisker" d="M45 92.5 L51 91.5 M45 95 L51 96.5" />
                    </g>
                  </g>
                  <ellipse className="cat-foot" cx="25" cy="104" rx="5" ry="2.6" />
                  <ellipse className="cat-foot" cx="49" cy="105" rx="5" ry="2.6" />
                  <path className="cat-toe" d="M23 103.4 L23 105.4 M27 103.4 L27 105.4 M47 104.4 L47 106.4 M51 104.4 L51 106.4" />
                </g>
                <g className="pupa-zzz">
                  <text className="cat-z" x="58" y="60">z</text>
                  <text className="cat-z cat-z-big" x="66" y="50">Z</text>
                </g>
                <g className="pupa-hearts">
                  <g transform="translate(76,16)">
                    <path className="cat-heart" d="M0 3 C -3.2 -1.4 -10 0.8 -10 6 C -10 11.4 -4.4 15.6 0 19.6 C 4.4 15.6 10 11.4 10 6 C 10 0.8 3.2 -1.4 0 3 Z" />
                  </g>
                  <g transform="translate(78,34)">
                    <path className="cat-heart cat-heart-small" d="M0 3 C -3.2 -1.4 -10 0.8 -10 6 C -10 11.4 -4.4 15.6 0 19.6 C 4.4 15.6 10 11.4 10 6 C 10 0.8 3.2 -1.4 0 3 Z" />
                  </g>
                </g>
              </svg>
            </span>
          </span>
        </button>
      </div>
      <div className="pupa-floor" id="pupaFloor" ref={floorRef} aria-hidden="true"></div>
    </>
  )
}
