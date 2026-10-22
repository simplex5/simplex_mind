/**
 * interactions.ts — Boss interaction definitions for clickable furniture
 *
 * Each interaction defines what happens when the user clicks a furniture item
 * (the boss walks over; nothing is posted to the activity log):
 * - walkTo: position to walk to (near the item)
 * - effect: sprite to show above boss on arrival
 * - duration: how long the effect lasts (ms)
 * - furnitureState: optional state change for the furniture item
 * - cooldown: minimum ms between interactions with this item
 */

export interface Interaction {
  walkTo: { x: number; y: number }
  effect: string
  duration: number
  furnitureState?: { id: string; state: string; revertAfter?: number }
  cooldown: number
  sound?: string
}

export function getInteraction(furnitureId: string): Interaction | null {
  switch (furnitureId) {
    // Plants — water them
    case 'plant-1':
      return { walkTo: { x: 90, y: 65 }, effect: '/sprites/effects/watering-can.png', duration: 3000, cooldown: 30000 }
    case 'plant-2':
      return { walkTo: { x: 41, y: 40 }, effect: '/sprites/effects/watering-can.png', duration: 3000, cooldown: 30000 }
    case 'plant-3':
      return { walkTo: { x: 30, y: 72 }, effect: '/sprites/effects/watering-can.png', duration: 3000, cooldown: 30000 }
    case 'plant-4':
      return { walkTo: { x: 87, y: 66 }, effect: '/sprites/effects/watering-can.png', duration: 3000, cooldown: 30000 }
    case 'plant-5':
      return { walkTo: { x: 58, y: 81 }, effect: '/sprites/effects/watering-can.png', duration: 3000, cooldown: 30000 }

    // Coffee machine
    case 'coffee':
      return {
        walkTo: { x: 76, y: 56 },
        effect: '/sprites/effects/need-coffee.png',
        duration: 4000,
        furnitureState: { id: 'coffee', state: 'on', revertAfter: 10000 },
        cooldown: 15000,
        sound: 'coffee',
      }

    // Filing cabinet
    case 'filing-1':
      return {
        walkTo: { x: 47, y: 58 },
        effect: '/sprites/effects/post-it.png',
        duration: 3000,
        furnitureState: { id: 'filing-1', state: 'open', revertAfter: 8000 },
        cooldown: 10000,
      }

    // Printer
    case 'printer-1':
      return {
        walkTo: { x: 83, y: 63 },
        effect: '/sprites/effects/post-it.png',
        duration: 3000,
        cooldown: 15000,
      }

    // Whiteboard / kanban board — use the board area
    case 'whiteboard':
      return {
        walkTo: { x: 88, y: 56 },
        effect: '/sprites/effects/post-it.png',
        duration: 4000,
        cooldown: 20000,
      }

    // Background hotspots
    case 'fire-extinguisher':
      return { walkTo: { x: 16, y: 66 }, effect: '/sprites/effects/fire.png', duration: 3000, cooldown: 30000 }

    case 'water-cooler':
      return { walkTo: { x: 53, y: 47 }, effect: '/sprites/effects/glass-water.png', duration: 3000, cooldown: 10000 }

    case 'bell':
      return { walkTo: { x: 63, y: 46 }, effect: '/sprites/effects/star.png', duration: 2000, cooldown: 20000, sound: 'bell' }

    case 'kanban-board':
      return { walkTo: { x: 78, y: 48 }, effect: '/sprites/effects/post-it.png', duration: 4000, cooldown: 15000 }

    case 'ship-it-poster':
      return { walkTo: { x: 16, y: 55 }, effect: '/sprites/effects/rocket.png', duration: 3000, cooldown: 30000 }

    case 'tv-monitor':
      return { walkTo: { x: 85, y: 50 }, effect: '/sprites/effects/typing.png', duration: 3000, cooldown: 15000 }

    default:
      return null
  }
}
