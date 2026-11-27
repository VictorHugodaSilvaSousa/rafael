// Bot de Minecraft do Rafael (mineflayer). Fala JSON por linha: stdin = comandos, stdout = eventos.
// Só obedece ao dono (RAFAEL_MC_OWNER). Roda com o node_modules instalado em ~/.rafael/mcbot.
'use strict'
const readline = require('readline')
const mineflayer = require('mineflayer')
const { pathfinder, Movements, goals } = require('mineflayer-pathfinder')

const cfg = {
  host: process.env.RAFAEL_MC_HOST || '127.0.0.1',
  port: parseInt(process.env.RAFAEL_MC_PORT || '25565', 10),
  username: process.env.RAFAEL_MC_NAME || 'Rafael',
  version: process.env.RAFAEL_MC_VERSION || false,
  owner: process.env.RAFAEL_MC_OWNER || '',
}
const out = (event) => process.stdout.write(JSON.stringify(event) + '\n')
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
let mode = 'idle'
let token = 0

const bot = mineflayer.createBot({
  host: cfg.host, port: cfg.port, username: cfg.username, version: cfg.version,
  auth: 'offline', hideErrors: true,
})
bot.loadPlugin(pathfinder)

const say = (text) => { try { bot.chat(String(text).slice(0, 250)) } catch (e) { /* desconectado */ } }
const ownerEntity = () => bot.players[cfg.owner] && bot.players[cfg.owner].entity
const stop = () => {
  token++
  mode = 'idle'
  try { bot.pathfinder.setGoal(null); bot.clearControlStates() } catch (e) { /* ok */ }
}

function pos() {
  const p = bot.entity && bot.entity.position
  return p ? { x: Math.round(p.x), y: Math.round(p.y), z: Math.round(p.z) } : null
}

function status() {
  const items = {}
  bot.inventory.items().forEach((i) => { items[i.name] = (items[i.name] || 0) + i.count })
  return { health: bot.health, food: bot.food, position: pos(), mode, items }
}

bot.once('spawn', () => {
  const movements = new Movements(bot)
  movements.canDig = true
  bot.pathfinder.setMovements(movements)
  out({ event: 'spawn', version: bot.version, position: pos() })
  say('Rafael online. No chat: !companheiro, !vem, !segue, !minera <bloco> <qtd>, !pega, !ataca, !da <item>, !para')
})
bot.on('error', (e) => out({ event: 'error', message: String((e && e.message) || e) }))
bot.on('kicked', (reason) => out({ event: 'kicked', reason: String(reason).slice(0, 300) }))
bot.on('end', (reason) => {
  out({ event: 'end', reason: String(reason) })
  setTimeout(() => process.exit(0), 100)
})
bot.on('death', () => { stop(); out({ event: 'death', position: pos() }) })
bot.on('health', () => { if (bot.health <= 6) out({ event: 'low_health', health: bot.health, food: bot.food }) })

async function goTo(x, y, z, range) {
  await bot.pathfinder.goto(new goals.GoalNear(x, y, z, range || 1))
}

async function come() {
  const e = ownerEntity()
  if (!e) { say('Não te vejo por perto.'); return }
  await goTo(e.position.x, e.position.y, e.position.z, 2)
}

function follow() {
  const e = ownerEntity()
  if (!e) { say('Não te vejo por perto.'); return }
  stop()
  mode = 'follow'
  bot.pathfinder.setGoal(new goals.GoalFollow(e, 3), true)
}

async function mine(name, count) {
  stop()
  const id = token
  mode = 'mine:' + name
  const byName = bot.registry.blocksByName
  name = ALIASES[name] || name
  // Blocos de mods que esta versão não conhece não aparecem no registro: só acho o que o mineflayer sabe.
  const matches = Object.keys(byName).filter((n) => n === name || n.includes(name))
  if (!matches.length) { mode = 'idle'; say('Não conheço o bloco ' + name + ' (pode ser de mod).'); return }
  const ids = matches.map((n) => byName[n].id)
  let got = 0
  while (token === id && got < count) {
    const block = bot.findBlock({ matching: ids, maxDistance: 48 })
    if (!block) { say('Não achei ' + name + ' por perto. Peguei ' + got + '.'); break }
    try {
      await bot.pathfinder.goto(new goals.GoalLookAtBlock(block.position, bot.world))
      if (token !== id) break
      const tool = bot.pathfinder.bestHarvestTool(block)
      if (tool) await bot.equip(tool, 'hand')
      await bot.dig(block)
      got++
      await collectDrops(id, 6)
    } catch (e) { out({ event: 'warn', message: 'mineração: ' + e.message }); break }
  }
  if (token === id) { mode = 'idle'; say('Terminei: ' + got + ' x ' + name) }
}

const ALIASES = {
  madeira: 'log', tronco: 'log', pedra: 'stone', ferro: 'iron_ore', ouro: 'gold_ore', diamante: 'diamond_ore',
  carvao: 'coal_ore', 'carvão': 'coal_ore', cobre: 'copper_ore', areia: 'sand', terra: 'dirt', minerio: 'ore',
  'minério': 'ore', esmeralda: 'emerald_ore', redstone: 'redstone_ore', lapis: 'lapis_ore',
}

// Item solto no chão: o nome da entidade mudou entre versões (Item / item).
const isDrop = (e) => e && (e.name === 'item' || e.objectType === 'Item' || e.displayName === 'Item')

function nearestDrop(radius) {
  return bot.nearestEntity((e) => isDrop(e) && bot.entity.position.distanceTo(e.position) <= radius)
}

// Anda até os itens soltos por perto (ao chegar o jogo os coloca no inventário).
async function collectDrops(id, radius) {
  let tries = 0
  while (token === id && tries < 12) {
    const drop = nearestDrop(radius)
    if (!drop) return
    tries++
    try { await goTo(drop.position.x, drop.position.y, drop.position.z, 0) } catch (e) { return }
    await sleep(150)
  }
}

async function collect(radius) {
  stop()
  const id = token
  mode = 'collect'
  await collectDrops(id, Math.min(radius || 16, 32))
  if (token === id) { mode = 'idle'; say('Peguei o que havia por perto.') }
}

// Companheiro: segue o dono, come quando precisa, luta contra monstros perto e pega os drops.
async function companion() {
  stop()
  const id = token
  mode = 'companion'
  say('Modo companheiro ligado. !para desliga.')
  while (token === id) {
    try {
      if (bot.food !== undefined && bot.food < 14 && bot.inventory.items().some((i) => bot.registry.foodsByName[i.name])) {
        bot.pathfinder.setGoal(null)
        await eat()
      }
      const enemy = bot.nearestEntity((e) => e.type === 'hostile' && bot.entity.position.distanceTo(e.position) < 8)
      if (enemy) {
        const sword = bot.inventory.items().find((i) => /sword|axe/.test(i.name))
        if (sword) await bot.equip(sword, 'hand')
        bot.pathfinder.setGoal(new goals.GoalFollow(enemy, 2), true)
        if (bot.entity.position.distanceTo(enemy.position) < 3.5) {
          await bot.lookAt(enemy.position.offset(0, enemy.height * 0.9, 0))
          bot.attack(enemy)
        }
      } else if (nearestDrop(10)) {
        await collectDrops(id, 10)
      } else {
        const e = ownerEntity()
        if (e) bot.pathfinder.setGoal(new goals.GoalFollow(e, 3), true)
      }
    } catch (e) { /* alvo sumiu ou caminho bloqueado: tenta de novo */ }
    await sleep(500)
  }
}

// O que há ao redor, pelos nomes que esta versão conhece (bloco de mod desconhecido vira "desconhecido").
function scan() {
  const counts = {}
  const found = bot.findBlocks({ matching: (b) => b && b.name !== 'air', maxDistance: 6, count: 300 })
  found.forEach((p) => {
    const b = bot.blockAt(p)
    const n = (b && b.name) || 'desconhecido'
    counts[n] = (counts[n] || 0) + 1
  })
  const drops = Object.values(bot.entities).filter(isDrop).length
  const mobs = Object.values(bot.entities).filter((e) => e.type === 'hostile').map((e) => e.name || e.displayName)
  out({ event: 'scan', position: pos(), blocks: counts, dropped_items: drops, hostile: mobs.slice(0, 10) })
}

async function attack() {
  stop()
  const id = token
  mode = 'defend'
  while (token === id) {
    const target = bot.nearestEntity((e) => e.type === 'hostile' && bot.entity.position.distanceTo(e.position) < 16)
    if (!target) { await sleep(400); continue }
    try {
      bot.pathfinder.setGoal(new goals.GoalFollow(target, 2), true)
      if (bot.entity.position.distanceTo(target.position) < 3.5) {
        await bot.lookAt(target.position.offset(0, target.height * 0.9, 0))
        bot.attack(target)
      }
    } catch (e) { /* alvo sumiu */ }
    await sleep(500)
  }
}

async function eat() {
  const food = bot.inventory.items().find((i) => bot.registry.foodsByName[i.name])
  if (!food) { say('Sem comida no inventário.'); return }
  await bot.equip(food, 'hand')
  await bot.consume()
}

async function give(name, count) {
  const e = ownerEntity()
  if (!e) { say('Não te vejo por perto.'); return }
  const item = bot.inventory.items().find((i) => i.name === name || i.name.includes(name))
  if (!item) { say('Não tenho ' + name); return }
  await goTo(e.position.x, e.position.y, e.position.z, 2)
  await bot.lookAt(e.position.offset(0, 1, 0))
  await bot.toss(item.type, null, Math.min(count || item.count, item.count))
}

async function run(cmd, args) {
  try {
    if (cmd === 'stop') { stop(); say('Parei.') }
    else if (cmd === 'come') { stop(); await come() }
    else if (cmd === 'follow') follow()
    else if (cmd === 'goto') { stop(); await goTo(+args.x, +args.y, +args.z, 1) }
    else if (cmd === 'mine') await mine(String(args.block || ''), Math.min(parseInt(args.count || 8, 10), 64))
    else if (cmd === 'attack') await attack()
    else if (cmd === 'eat') await eat()
    else if (cmd === 'collect') await collect(parseInt(args.radius || 16, 10))
    else if (cmd === 'companion') await companion()
    else if (cmd === 'scan') scan()
    else if (cmd === 'give') await give(String(args.item || ''), parseInt(args.count || 0, 10))
    else if (cmd === 'say') say(args.text || '')
    else if (cmd === 'status') out({ event: 'status', ...status() })
    else if (cmd === 'quit') { stop(); bot.quit() }
    else out({ event: 'warn', message: 'comando desconhecido: ' + cmd })
  } catch (e) { out({ event: 'warn', message: cmd + ': ' + e.message }) }
}

// Do chat do jogo: só o dono manda.
bot.on('chat', (user, message) => {
  if (user !== cfg.owner || !message.startsWith('!')) return
  const [word, ...rest] = message.slice(1).trim().split(/\s+/)
  if (word === 'minera') { run('mine', { block: rest[0] || '', count: rest[1] }); return }
  if (word === 'da') { run('give', { item: rest[0] || '', count: rest[1] }); return }
  if (word === 'status') {
    const s = status()
    say('Vida ' + Math.round(s.health) + ', fome ' + s.food + ', modo ' + s.mode)
    return
  }
  const map = { vem: 'come', segue: 'follow', para: 'stop', ataca: 'attack', come: 'eat', pega: 'collect',
    companheiro: 'companion', olha: 'scan' }
  if (map[word]) run(map[word], {})
})

// Do Rafael (stdin).
readline.createInterface({ input: process.stdin }).on('line', (line) => {
  let msg
  try { msg = JSON.parse(line) } catch (e) { out({ event: 'warn', message: 'json inválido' }); return }
  run(String(msg.cmd || ''), msg.args || {})
})
