"""Projeto de mod NeoForge compilável (Gradle + ModDevGradle), no formato do MDK oficial.

Gera: wrapper do Gradle, build.gradle, gradle.properties, neoforge.mods.toml, classe
principal, registro de itens (simples, comida e habilidades), aba criativa, traduções,
modelos/texturas dos itens e funções de datapack embutidas no mod.

Também sabe:
* ``install``: copiar o ``.jar`` compilado para ``.minecraft/mods`` (com aprovação);
* ``build``: rodar ``gradlew build`` com um JDK 25 (quem decide rodar é a pessoa, via
  aprovação; o Gradle baixa NeoForge/Minecraft na primeira vez);
* ``setup_java``: baixar um JDK 25 portátil (Temurin) conferindo o SHA-256;
* ``versions``: consultar no Maven do NeoForge se há versão mais nova.

Nada aqui instala nada no sistema nem roda sem ``confirmed``.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import subprocess
import urllib.request
import zipfile
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WRAPPER_DIR = ROOT / "assets" / "neoforge_wrapper"
WRAPPER_JAR_SHA256 = "7d3a4ac4de1c32b59bc6a4eb8ecb8e612ccd0cf1ae1e99f66902da64df296172"
TOOLS_DIR = Path.home() / ".rafael" / "tools"

# Versões conferidas no MDK oficial (NeoForgeMDKs/MDK-26.3-ModDevGradle) em 2026-10-23.
TARGETS: dict[str, dict[str, Any]] = {
    "26.3": {
        "neo_version": "26.3.0.95",
        "moddev_version": "2.0.148",
        "gradle_version": "9.2.1",
        "foojay_version": "1.0.0",
        "java": 25,
        "data_pack_format": 121,
    },
}
LATEST = "26.3"

NEOFORGE_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml"
ADOPTIUM_ASSETS = (
    "https://api.adoptium.net/v3/assets/latest/{java}/hotspot"
    "?architecture=x64&image_type=jdk&os=windows&vendor=eclipse"
)

MOD_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
ITEM_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
ABILITIES = {"dash", "fire_burst", "heal", "frost", "lightning", "teleport"}
MAX_ITEMS = 24
MAX_BLOCKS = 12
BUILD_TIMEOUT_S = 1800


# ── utilidades ────────────────────────────────────────────────────────────────

def _slug(value: object, fallback: str = "rafael_mod") -> str:
    text = re.sub(r"[^a-z0-9_]+", "_", str(value or "").lower()).strip("_")
    if not text or not text[0].isalpha():
        text = fallback
    return text[:64]


def _class_name(mod_id: str) -> str:
    return "".join(part.title() for part in mod_id.split("_") if part) + "Mod"


def _clean(value: object, limit: int = 120) -> str:
    return " ".join(str(value or "").split())[:limit]


def _target(version: object) -> tuple[str, dict[str, Any]]:
    wanted = str(version or "").strip().lower()
    if wanted in {"", "latest", "ultima", "última"}:
        wanted = LATEST
    if wanted not in TARGETS:
        raise ValueError(
            f"Minecraft {wanted} não suportado. Versões com modelo conferido: {', '.join(sorted(TARGETS))}."
        )
    return wanted, TARGETS[wanted]


# ── itens ─────────────────────────────────────────────────────────────────────

def default_items(mod_id: str) -> list[dict[str, Any]]:
    return [
        {"id": f"{mod_id}_core", "name": "Núcleo Arcano"},
        {"id": "mana_berry", "name": "Fruta de Mana", "food": {"nutrition": 4, "saturation": 0.6}},
        {"id": "dash_feather", "name": "Pena do Impulso", "ability": "dash", "cooldown": 20},
        {"id": "fire_wand", "name": "Varinha de Fogo", "ability": "fire_burst", "cooldown": 60},
        {"id": "heal_crystal", "name": "Cristal de Cura", "ability": "heal", "cooldown": 200},
        {"id": "frost_shard", "name": "Fragmento de Gelo", "ability": "frost", "cooldown": 80},
        {"id": "storm_rod", "name": "Bastão da Tempestade", "ability": "lightning", "cooldown": 100},
        {"id": "ender_charm", "name": "Amuleto do Teleporte", "ability": "teleport", "cooldown": 60},
    ]


def default_blocks(mod_id: str) -> list[dict[str, Any]]:
    return [{"id": f"{mod_id}_crystal_block", "name": "Bloco de Cristal Arcano", "light": 10, "hardness": 3.0}]


def normalize_blocks(raw: object, mod_id: str, taken: set[str]) -> list[dict[str, Any]]:
    """Blocos simples (cubo com textura, luz e dureza); ids não podem colidir com itens."""
    if raw is None:
        return default_blocks(mod_id)
    if not isinstance(raw, list):
        raise ValueError("blocks deve ser uma lista.")
    blocks: list[dict[str, Any]] = []
    for entry in raw[:MAX_BLOCKS]:
        if not isinstance(entry, dict):
            raise ValueError("Cada bloco deve ser um objeto com id e name.")
        block_id = _slug(entry.get("id") or entry.get("name"), fallback="")
        if not ITEM_ID_RE.match(block_id) or block_id in taken:
            raise ValueError(f"id de bloco inválido ou repetido: {entry.get('id')!r}")
        taken.add(block_id)
        blocks.append({
            "id": block_id,
            "name": _clean(entry.get("name") or block_id, 60),
            "light": max(0, min(15, int(entry.get("light") or 0))),
            # 0 explícito vira o mínimo (0.3), não o padrão.
            "hardness": round(max(0.3, min(50.0, float(2.0 if entry.get("hardness") is None else entry["hardness"]))), 1),
        })
    return blocks


def normalize_items(raw: object, mod_id: str) -> list[dict[str, Any]]:
    """Valida a lista de itens vinda do modelo; nada fora do formato passa."""
    if not raw:
        return default_items(mod_id)
    if not isinstance(raw, list):
        raise ValueError("items deve ser uma lista.")
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in raw[:MAX_ITEMS]:
        if not isinstance(entry, dict):
            raise ValueError("Cada item deve ser um objeto com id e name.")
        item_id = _slug(entry.get("id") or entry.get("name"), fallback="")
        if not ITEM_ID_RE.match(item_id) or item_id in seen:
            raise ValueError(f"id de item inválido ou repetido: {entry.get('id')!r}")
        seen.add(item_id)
        item: dict[str, Any] = {"id": item_id, "name": _clean(entry.get("name") or item_id, 60)}
        ability = str(entry.get("ability") or "").strip().lower()
        if ability:
            if ability not in ABILITIES:
                raise ValueError(f"Habilidade {ability!r} não existe. Use: {', '.join(sorted(ABILITIES))}.")
            item["ability"] = ability
            item["cooldown"] = max(5, min(1200, int(entry.get("cooldown", 40) or 40)))
        food = entry.get("food")
        if isinstance(food, dict) and not ability:
            item["food"] = {
                "nutrition": max(1, min(20, int(food.get("nutrition", 4) or 4))),
                "saturation": max(0.1, min(2.0, float(food.get("saturation", 0.6) or 0.6))),
            }
        items.append(item)
    return items


def _const(item_id: str) -> str:
    return item_id.upper()


# ── texturas 16x16 (PNG gerado sem dependências) ─────────────────────────────

_ABILITY_COLORS = {
    "dash": ((235, 245, 255), (120, 170, 230)),
    "fire_burst": ((255, 200, 60), (210, 60, 20)),
    "heal": ((190, 255, 200), (40, 170, 90)),
    "frost": ((225, 250, 255), (70, 150, 220)),
    "lightning": ((255, 250, 170), (200, 160, 30)),
    "teleport": ((120, 240, 200), (30, 90, 110)),
    None: ((200, 150, 255), (110, 60, 190)),
}


def _png(pixels: list[list[tuple[int, int, int, int]]]) -> bytes:
    height, width = len(pixels), len(pixels[0])
    raw = b"".join(b"\x00" + b"".join(bytes(px) for px in row) for row in pixels)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def item_texture(item: dict[str, Any]) -> bytes:
    """Gema/fruta 16x16 com contorno escuro e brilho; cor pela habilidade."""
    light, dark = _ABILITY_COLORS.get(item.get("ability"), _ABILITY_COLORS[None])
    if "food" in item:
        light, dark = (255, 120, 150), (170, 30, 70)
    pixels = []
    for y in range(16):
        row = []
        for x in range(16):
            d = abs(x - 7.5) + abs(y - 7.5)
            if d <= 5.5:
                shade = 1 - (x + y) / 30
                color = tuple(int(dark[i] + (light[i] - dark[i]) * shade) for i in range(3))
                if (x, y) in {(6, 5), (6, 6), (7, 5)}:
                    color = (255, 255, 255)
                row.append((*color, 255))
            elif d <= 6.5:
                row.append((*tuple(c // 3 for c in dark), 255))
            else:
                row.append((0, 0, 0, 0))
        pixels.append(row)
    return _png(pixels)


def block_texture(block: dict[str, Any]) -> bytes:
    """Bloco 16x16 em mosaico com borda; mais claro quanto mais luz emite."""
    glow = block.get("light", 0) / 15
    base = (int(90 + 120 * glow), int(70 + 90 * glow), int(150 + 90 * glow))
    pixels = []
    for y in range(16):
        row = []
        for x in range(16):
            edge = x in (0, 15) or y in (0, 15)
            seam = (x % 8 == 0) or (y % 8 == 0)
            factor = 0.45 if edge else 0.75 if seam else 1.0 - ((x * 7 + y * 13) % 5) * 0.04
            row.append((*tuple(min(255, int(c * factor)) for c in base), 255))
        pixels.append(row)
    return _png(pixels)


# ── arquivos do projeto ──────────────────────────────────────────────────────

def _build_gradle(target: dict[str, Any]) -> str:
    return f"""plugins {{
    id 'java-library'
    id 'net.neoforged.moddev' version '{target["moddev_version"]}'
    id 'idea'
}}

tasks.named('wrapper', Wrapper).configure {{
    distributionType = Wrapper.DistributionType.BIN
}}

version = mod_version
group = mod_group_id

base {{
    archivesName = mod_id
}}

// O Minecraft {LATEST} roda em Java {target["java"]}; o mod precisa mirar a mesma versão.
java.toolchain.languageVersion = JavaLanguageVersion.of({target["java"]})

neoForge {{
    version = project.neo_version

    runs {{
        client {{
            client()
        }}
        server {{
            server()
            programArgument '--nogui'
        }}
        configureEach {{
            logLevel = org.slf4j.event.Level.INFO
        }}
    }}

    mods {{
        "${{mod_id}}" {{
            sourceSet(sourceSets.main)
        }}
    }}
}}

// Preenche ${{...}} do neoforge.mods.toml com os valores do gradle.properties.
var generateModMetadata = tasks.register("generateModMetadata", ProcessResources) {{
    var replaceProperties = [
            minecraft_version      : minecraft_version,
            minecraft_version_range: minecraft_version_range,
            neo_version            : neo_version,
            mod_id                 : mod_id,
            mod_name               : mod_name,
            mod_license            : mod_license,
            mod_version            : mod_version,
            mod_authors            : mod_authors,
            mod_description        : mod_description,
    ]
    inputs.properties replaceProperties
    expand replaceProperties
    from "src/main/templates"
    into "build/generated/sources/modMetadata"
}}
sourceSets.main.resources.srcDir generateModMetadata
neoForge.ideSyncTask generateModMetadata

tasks.withType(JavaCompile).configureEach {{
    options.encoding = 'UTF-8'
}}
"""


def _settings_gradle(target: dict[str, Any], mod_id: str) -> str:
    return f"""pluginManagement {{
    repositories {{
        gradlePluginPortal()
    }}
}}

plugins {{
    // Baixa o JDK {target["java"]} automaticamente se o Gradle não achar um instalado.
    id 'org.gradle.toolchains.foojay-resolver-convention' version '{target["foojay_version"]}'
}}

rootProject.name = '{mod_id}'
"""


def _gradle_properties(version: str, target: dict[str, Any], mod_id: str, name: str,
                       license_name: str, authors: str, description: str) -> str:
    return f"""org.gradle.jvmargs=-Xmx2G
org.gradle.daemon=false
org.gradle.parallel=true
org.gradle.caching=true
org.gradle.configuration-cache=true

minecraft_version={version}
minecraft_version_range=[{version}]
neo_version={target["neo_version"]}

mod_id={mod_id}
mod_name={name}
mod_license={license_name}
mod_version=1.0.0
mod_group_id=com.rafael.{mod_id}
mod_authors={authors}
mod_description={description}
"""


def _wrapper_properties(target: dict[str, Any]) -> str:
    return (
        "distributionBase=GRADLE_USER_HOME\n"
        "distributionPath=wrapper/dists\n"
        f"distributionUrl=https\\://services.gradle.org/distributions/gradle-{target['gradle_version']}-bin.zip\n"
        "networkTimeout=10000\n"
        "validateDistributionUrl=true\n"
        "zipStoreBase=GRADLE_USER_HOME\n"
        "zipStorePath=wrapper/dists\n"
    )


_MODS_TOML = """modLoader="javafml"
loaderVersion="[1,)"
license="${mod_license}"

[[mods]]
modId="${mod_id}"
version="${mod_version}"
displayName="${mod_name}"
authors="${mod_authors}"
description='''${mod_description}'''

[[dependencies.${mod_id}]]
    modId="neoforge"
    type="required"
    versionRange="[${neo_version},)"
    ordering="NONE"
    side="BOTH"

[[dependencies.${mod_id}]]
    modId="minecraft"
    type="required"
    versionRange="${minecraft_version_range}"
    ordering="NONE"
    side="BOTH"
"""


def _main_java(package: str, cls: str, mod_id: str) -> str:
    return f"""package {package};

import com.mojang.logging.LogUtils;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.ModContainer;
import net.neoforged.fml.common.Mod;
import org.slf4j.Logger;

/** Ponto de entrada do mod gerado pelo Rafael. */
@Mod({cls}.MODID)
public final class {cls} {{
    public static final String MODID = "{mod_id}";
    public static final Logger LOGGER = LogUtils.getLogger();

    public {cls}(IEventBus modEventBus, ModContainer modContainer) {{
        ModItems.BLOCKS.register(modEventBus);
        ModItems.ITEMS.register(modEventBus);
        ModItems.CREATIVE_TABS.register(modEventBus);
        LOGGER.info("{{}} carregado", MODID);
    }}
}}
"""


def _items_java(package: str, cls: str, items: list[dict[str, Any]], blocks: list[dict[str, Any]]) -> str:
    lines = []
    for block in blocks:
        const, block_id = _const(block["id"]), block["id"]
        lines.append(
            f'    public static final DeferredBlock<Block> {const} = BLOCKS.registerSimpleBlock("{block_id}",\n'
            f"            props -> props.mapColor(MapColor.COLOR_PURPLE).strength({block['hardness']}f)"
            f".lightLevel(state -> {block['light']}).sound(SoundType.AMETHYST).requiresCorrectToolForDrops());"
        )
        lines.append(f'    public static final DeferredItem<BlockItem> {const}_ITEM = ITEMS.registerSimpleBlockItem("{block_id}", {const});')
    for item in items:
        const, item_id = _const(item["id"]), item["id"]
        if "ability" in item:
            ability = item["ability"].upper()
            lines.append(
                f'    public static final DeferredItem<AbilityItem> {const} = ITEMS.registerItem("{item_id}",\n'
                f"            props -> new AbilityItem(props, Ability.{ability}, {item['cooldown']}), props -> props.stacksTo(1));"
            )
        elif "food" in item:
            food = item["food"]
            lines.append(
                f'    public static final DeferredItem<Item> {const} = ITEMS.registerSimpleItem("{item_id}",\n'
                f"            props -> props.food(new FoodProperties.Builder().nutrition({food['nutrition']})"
                f".saturationModifier({food['saturation']}f).alwaysEdible().build()));"
            )
        else:
            lines.append(f'    public static final DeferredItem<Item> {const} = ITEMS.registerSimpleItem("{item_id}", props -> props);')
    first = _const(items[0]["id"])
    accepts = "\n".join(
        [f"                output.accept({_const(item['id'])}.get());" for item in items]
        + [f"                output.accept({_const(block['id'])}_ITEM.get());" for block in blocks]
    )
    return f"""package {package};

import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.food.FoodProperties;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.CreativeModeTabs;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/** Registro de blocos, itens e da aba criativa do mod. */
public final class ModItems {{
    public static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks({cls}.MODID);
    public static final DeferredRegister.Items ITEMS = DeferredRegister.createItems({cls}.MODID);
    public static final DeferredRegister<CreativeModeTab> CREATIVE_TABS =
            DeferredRegister.create(Registries.CREATIVE_MODE_TAB, {cls}.MODID);

{chr(10).join(lines)}

    public static final DeferredHolder<CreativeModeTab, CreativeModeTab> MAIN_TAB = CREATIVE_TABS.register("main",
            () -> CreativeModeTab.builder()
            .title(Component.translatable("itemGroup." + {cls}.MODID))
            .withTabsBefore(CreativeModeTabs.COMBAT)
            .icon(() -> {first}.get().getDefaultInstance())
            .displayItems((parameters, output) -> {{
{accepts}
            }})
            .build());

    private ModItems() {{
    }}
}}
"""


def _ability_java(package: str) -> str:
    return f"""package {package};

/** Habilidades disponíveis para itens; a lógica fica em {{@link AbilityItem}}. */
public enum Ability {{
    DASH,
    FIRE_BURST,
    HEAL,
    FROST,
    LIGHTNING,
    TELEPORT
}}
"""


def _ability_item_java(package: str) -> str:
    return f"""package {package};

import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.LightningBolt;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

/** Item que ativa uma habilidade com o botão direito e entra em recarga. */
public class AbilityItem extends Item {{
    private static final double FIRE_RADIUS = 5.0;
    private static final double FROST_RADIUS = 5.0;
    private static final double LIGHTNING_RANGE = 32.0;
    private static final double TELEPORT_RANGE = 16.0;

    private final Ability ability;
    private final int cooldownTicks;

    public AbilityItem(Item.Properties properties, Ability ability, int cooldownTicks) {{
        super(properties);
        this.ability = ability;
        this.cooldownTicks = cooldownTicks;
    }}

    @Override
    public InteractionResult use(Level level, Player player, InteractionHand hand) {{
        ItemStack stack = player.getItemInHand(hand);
        if (player.getCooldowns().isOnCooldown(stack)) {{
            return InteractionResult.FAIL;
        }}
        if (level instanceof ServerLevel serverLevel) {{
            switch (ability) {{
                case DASH -> dash(serverLevel, player);
                case FIRE_BURST -> fireBurst(serverLevel, player);
                case HEAL -> heal(serverLevel, player);
                case FROST -> frost(serverLevel, player);
                case LIGHTNING -> lightning(serverLevel, player);
                case TELEPORT -> teleport(serverLevel, player);
            }}
            player.getCooldowns().addCooldown(stack, cooldownTicks);
        }}
        return InteractionResult.SUCCESS;
    }}

    private static void dash(ServerLevel level, Player player) {{
        Vec3 look = player.getLookAngle();
        player.setDeltaMovement(look.x * 1.6, Math.max(0.25, look.y * 0.8), look.z * 1.6);
        player.needsSync = true;  // envia o novo movimento ao cliente (era hurtMarked antes do 26.x)
        player.fallDistance = 0;
        level.sendParticles(ParticleTypes.CLOUD, player.getX(), player.getY() + 0.5, player.getZ(), 12, 0.3, 0.2, 0.3, 0.02);
        level.playSound(null, player.getX(), player.getY(), player.getZ(), SoundEvents.BREEZE_JUMP, SoundSource.PLAYERS, 0.8f, 1.2f);
    }}

    private static void fireBurst(ServerLevel level, Player player) {{
        for (LivingEntity target : level.getEntitiesOfClass(LivingEntity.class,
                player.getBoundingBox().inflate(FIRE_RADIUS), entity -> entity != player && entity.isAlive())) {{
            target.igniteForSeconds(4.0f);
        }}
        level.sendParticles(ParticleTypes.FLAME, player.getX(), player.getY() + 1.0, player.getZ(), 40, 1.5, 0.6, 1.5, 0.05);
        level.playSound(null, player.getX(), player.getY(), player.getZ(), SoundEvents.BLAZE_SHOOT, SoundSource.PLAYERS, 0.9f, 1.0f);
    }}

    private static void heal(ServerLevel level, Player player) {{
        player.heal(6.0f);
        player.addEffect(new MobEffectInstance(MobEffects.REGENERATION, 100, 0));
        level.sendParticles(ParticleTypes.HEART, player.getX(), player.getY() + 1.2, player.getZ(), 6, 0.4, 0.3, 0.4, 0.0);
        level.playSound(null, player.getX(), player.getY(), player.getZ(), SoundEvents.AMETHYST_BLOCK_CHIME, SoundSource.PLAYERS, 1.0f, 1.3f);
    }}

    private static void frost(ServerLevel level, Player player) {{
        for (LivingEntity target : level.getEntitiesOfClass(LivingEntity.class,
                player.getBoundingBox().inflate(FROST_RADIUS), entity -> entity != player && entity.isAlive())) {{
            target.setTicksFrozen(target.getTicksRequiredToFreeze() + 100);
            target.addEffect(new MobEffectInstance(MobEffects.SLOWNESS, 100, 2));
        }}
        level.sendParticles(ParticleTypes.SNOWFLAKE, player.getX(), player.getY() + 1.0, player.getZ(), 60, 2.0, 0.8, 2.0, 0.02);
        level.playSound(null, player.getX(), player.getY(), player.getZ(), SoundEvents.GLASS_BREAK, SoundSource.PLAYERS, 0.9f, 0.7f);
    }}

    private static void lightning(ServerLevel level, Player player) {{
        HitResult hit = player.pick(LIGHTNING_RANGE, 1.0f, false);
        Vec3 pos = hit.getLocation();
        LightningBolt bolt = EntityTypes.LIGHTNING_BOLT.create(level, EntitySpawnReason.TRIGGERED);  // 26.x: constantes em EntityTypes
        if (bolt == null) {{
            return;
        }}
        bolt.snapTo(pos.x, pos.y, pos.z);
        if (player instanceof ServerPlayer serverPlayer) {{
            bolt.setCause(serverPlayer);
        }}
        level.addFreshEntity(bolt);
    }}

    private static void teleport(ServerLevel level, Player player) {{
        HitResult hit = player.pick(TELEPORT_RANGE, 1.0f, false);
        // Recua meio bloco da superfície atingida para não entrar dentro da parede.
        Vec3 target = hit.getLocation().subtract(player.getLookAngle().scale(0.5));
        level.sendParticles(ParticleTypes.PORTAL, player.getX(), player.getY() + 1.0, player.getZ(), 30, 0.4, 0.8, 0.4, 0.3);
        player.teleportTo(target.x, target.y, target.z);
        player.fallDistance = 0;
        level.sendParticles(ParticleTypes.PORTAL, target.x, target.y + 1.0, target.z, 30, 0.4, 0.8, 0.4, 0.3);
        level.playSound(null, target.x, target.y, target.z, SoundEvents.ENDERMAN_TELEPORT, SoundSource.PLAYERS, 1.0f, 1.0f);
    }}
}}
"""


def _lang(mod_id: str, name: str, items: list[dict[str, Any]], blocks: list[dict[str, Any]], english: bool) -> str:
    data = {f"itemGroup.{mod_id}": name}
    for item in items:
        data[f"item.{mod_id}.{item['id']}"] = item["name"] if not english else item["id"].replace("_", " ").title()
    for block in blocks:
        data[f"block.{mod_id}.{block['id']}"] = block["name"] if not english else block["id"].replace("_", " ").title()
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _functions(mod_id: str) -> dict[str, str]:
    return {
        f"src/main/resources/data/{mod_id}/function/load.mcfunction":
            f'tellraw @a {{"text":"[{mod_id}] mod carregado","color":"light_purple"}}\n',
        "src/main/resources/data/minecraft/tags/function/load.json":
            json.dumps({"values": [f"{mod_id}:load"]}, indent=2) + "\n",
    }


_ABILITY_RECIPES = {
    "dash": (["F", "C"], {"F": "minecraft:feather"}),
    "fire_burst": (["B", "C", "S"], {"B": "minecraft:blaze_powder", "S": "minecraft:stick"}),
    "heal": (["G", "C"], {"G": "minecraft:glistering_melon_slice"}),
    "frost": (["I", "C", "I"], {"I": "minecraft:blue_ice"}),
    "lightning": (["L", "C", "S"], {"L": "minecraft:lightning_rod", "S": "minecraft:stick"}),
    "teleport": (["E", "C"], {"E": "minecraft:ender_pearl"}),
}


def recipes(mod_id: str, items: list[dict[str, Any]]) -> dict[str, str]:
    """Receitas de bancada (formato 1.21.2+): sem elas os itens só existem no criativo."""
    simple = [item for item in items if "ability" not in item and "food" not in item]
    core = f"{mod_id}:{simple[0]['id']}" if simple else "minecraft:amethyst_shard"
    out: dict[str, str] = {}
    for item in items:
        result = {"id": f"{mod_id}:{item['id']}", "count": 1}
        if "ability" in item:
            pattern, key = _ABILITY_RECIPES[item["ability"]]
            recipe = {"type": "minecraft:crafting_shaped", "category": "equipment",
                      "pattern": pattern, "key": {**key, "C": core}, "result": result}
        elif "food" in item:
            recipe = {"type": "minecraft:crafting_shapeless", "category": "misc",
                      "ingredients": ["minecraft:sweet_berries", "minecraft:glow_berries"],
                      "result": {**result, "count": 2}}
        elif f"{mod_id}:{item['id']}" == core:
            recipe = {"type": "minecraft:crafting_shaped", "category": "misc",
                      "pattern": ["AAA", "ADA", "AAA"],
                      "key": {"A": "minecraft:amethyst_shard", "D": "minecraft:diamond"}, "result": result}
        else:
            recipe = {"type": "minecraft:crafting_shapeless", "category": "misc",
                      "ingredients": [core, "minecraft:amethyst_shard"], "result": result}
        out[f"src/main/resources/data/{mod_id}/recipe/{item['id']}.json"] = json.dumps(recipe, indent=2) + "\n"
    return out


def block_files(mod_id: str, blocks: list[dict[str, Any]]) -> dict[str, str | bytes]:
    """Estado, modelo, item, textura, drop, receita e tag de picareta de cada bloco."""
    assets = f"src/main/resources/assets/{mod_id}"
    data = f"src/main/resources/data/{mod_id}"
    files: dict[str, str | bytes] = {}
    for block in blocks:
        ref = f"{mod_id}:{block['id']}"
        files[f"{assets}/blockstates/{block['id']}.json"] = json.dumps(
            {"variants": {"": {"model": f"{mod_id}:block/{block['id']}"}}}, indent=2) + "\n"
        files[f"{assets}/models/block/{block['id']}.json"] = json.dumps(
            {"parent": "minecraft:block/cube_all", "textures": {"all": f"{mod_id}:block/{block['id']}"}}, indent=2) + "\n"
        files[f"{assets}/items/{block['id']}.json"] = json.dumps(
            {"model": {"type": "minecraft:model", "model": f"{mod_id}:block/{block['id']}"}}, indent=2) + "\n"
        files[f"{assets}/textures/block/{block['id']}.png"] = block_texture(block)
        files[f"{data}/loot_table/blocks/{block['id']}.json"] = json.dumps({
            "type": "minecraft:block",
            "pools": [{"rolls": 1, "entries": [{"type": "minecraft:item", "name": ref}],
                       "conditions": [{"condition": "minecraft:survives_explosion"}]}],
        }, indent=2) + "\n"
        files[f"{data}/recipe/{block['id']}.json"] = json.dumps({
            "type": "minecraft:crafting_shaped", "category": "building",
            "pattern": ["AA", "AA"], "key": {"A": "minecraft:amethyst_block"},
            "result": {"id": ref, "count": 2},
        }, indent=2) + "\n"
    if blocks:
        files["src/main/resources/data/minecraft/tags/block/mineable/pickaxe.json"] = json.dumps(
            {"replace": False, "values": [f"{mod_id}:{block['id']}" for block in blocks]}, indent=2) + "\n"
    return files


def _readme(name: str, mod_id: str, version: str, target: dict[str, Any], items: list[dict[str, Any]],
            blocks: list[dict[str, Any]]) -> str:
    rows = "\n".join(
        f"| `{item['id']}` | {item['name']} | {item.get('ability', 'comida' if 'food' in item else '-')} |"
        for item in items
    )
    return f"""# {name}

Mod NeoForge para Minecraft {version} (NeoForge {target["neo_version"]}), gerado pelo Rafael.

## Itens

| id | nome | habilidade |
|---|---|---|
{rows}

Blocos: {", ".join(f"`{b['id']}` ({b['name']}, luz {b['light']})" for b in blocks) or "nenhum"}.

Use o item com o botão direito para ativar a habilidade (há recarga). Todos os itens têm
receita de bancada (veja `src/main/resources/data/{mod_id}/recipe/`).

## Compilar

Precisa de JDK {target["java"]}. Depois:

```
gradlew.bat build
```

O `.jar` fica em `build/libs/`. Coloque em `.minecraft/mods` com o NeoForge {target["neo_version"]}
instalado. Para testar direto: `gradlew.bat runClient`.

Na primeira vez o Gradle baixa o NeoForge e o Minecraft (alguns minutos, ~1 GB).
"""


_GITIGNORE = "build/\n.gradle/\nrun/\nrun-data/\nout/\n*.iml\n.idea/\nrepo/\n"


def project_files(args: dict[str, Any]) -> tuple[Path, dict[str, str | bytes], dict[str, Any]]:
    """Monta todos os arquivos do projeto (sem gravar nada)."""
    version, target = _target(args.get("minecraft_version"))
    name = _clean(args.get("project_name") or args.get("mod_name") or "Rafael Mod", 60) or "Rafael Mod"
    mod_id = _slug(args.get("mod_id") or args.get("namespace") or name)
    if not MOD_ID_RE.match(mod_id):
        raise ValueError(f"mod_id inválido: {mod_id!r} (use letras minúsculas, números e _)")
    items = normalize_items(args.get("items"), mod_id)
    blocks = normalize_blocks(args.get("blocks"), mod_id, {item["id"] for item in items})
    raw_path = _clean(args.get("project_path"), 500)
    root = (Path(raw_path).expanduser() if raw_path else ROOT / "memory" / "minecraft_studio" / mod_id).resolve()

    package = f"com.rafael.{mod_id}"
    java_dir = f"src/main/java/com/rafael/{mod_id}"
    cls = _class_name(mod_id)
    assets = f"src/main/resources/assets/{mod_id}"
    description = _clean(args.get("description") or f"Mod gerado pelo Rafael com {len(items)} itens.", 200)
    description = description.replace("'''", "")

    files: dict[str, str | bytes] = {
        "build.gradle": _build_gradle(target),
        "settings.gradle": _settings_gradle(target, mod_id),
        "gradle.properties": _gradle_properties(
            version, target, mod_id, name, _clean(args.get("license") or "All Rights Reserved", 60),
            _clean(args.get("authors") or "Rafael", 80), description,
        ),
        "gradle/wrapper/gradle-wrapper.properties": _wrapper_properties(target),
        ".gitignore": _GITIGNORE,
        "README.md": _readme(name, mod_id, version, target, items, blocks),
        "src/main/templates/META-INF/neoforge.mods.toml": _MODS_TOML,
        f"{java_dir}/{cls}.java": _main_java(package, cls, mod_id),
        f"{java_dir}/ModItems.java": _items_java(package, cls, items, blocks),
        f"{assets}/lang/pt_br.json": _lang(mod_id, name, items, blocks, english=False),
        f"{assets}/lang/en_us.json": _lang(mod_id, name, items, blocks, english=True),
        **_functions(mod_id),
        **recipes(mod_id, items),
        **block_files(mod_id, blocks),
    }
    if any("ability" in item for item in items):
        files[f"{java_dir}/Ability.java"] = _ability_java(package)
        files[f"{java_dir}/AbilityItem.java"] = _ability_item_java(package)
    for item in items:
        files[f"{assets}/items/{item['id']}.json"] = json.dumps(
            {"model": {"type": "minecraft:model", "model": f"{mod_id}:item/{item['id']}"}}, indent=2) + "\n"
        files[f"{assets}/models/item/{item['id']}.json"] = json.dumps(
            {"parent": "minecraft:item/generated", "textures": {"layer0": f"{mod_id}:item/{item['id']}"}}, indent=2) + "\n"
        files[f"{assets}/textures/item/{item['id']}.png"] = item_texture(item)

    info = {"mod_id": mod_id, "name": name, "minecraft_version": version, "neoforge_version": target["neo_version"],
            "java": target["java"], "items": items, "blocks": blocks, "main_class": f"{package}.{cls}"}
    return root, files, info


def _wrapper_files() -> dict[str, bytes]:
    jar = (WRAPPER_DIR / "gradle-wrapper.jar").read_bytes()
    if hashlib.sha256(jar).hexdigest() != WRAPPER_JAR_SHA256:
        raise RuntimeError("gradle-wrapper.jar do Rafael não confere com o SHA-256 oficial; não vou copiá-lo.")
    return {
        "gradlew": (WRAPPER_DIR / "gradlew").read_bytes(),
        "gradlew.bat": (WRAPPER_DIR / "gradlew.bat").read_bytes(),
        "gradle/wrapper/gradle-wrapper.jar": jar,
    }


def create_project(args: dict[str, Any]) -> dict[str, Any]:
    root, files, info = project_files(args)
    files.update(_wrapper_files())
    overwrite = bool(args.get("overwrite", False))
    created, preserved = [], []
    for relative, content in files.items():
        path = root / relative
        if path.exists() and not overwrite:
            preserved.append(relative)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode("utf-8") if isinstance(content, str) else content
        tmp = path.with_name(path.name + ".rafael_tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        created.append(relative)
    return {
        "ok": True, "project_path": str(root), **info,
        "created_count": len(created), "preserved_count": len(preserved), "preserved": preserved[:20],
        "message": "Projeto NeoForge criado. Para gerar o .jar: action=build (precisa de JDK "
                   f"{info['java']}; baixa ~1 GB na primeira vez).",
    }


# ── Java / build ──────────────────────────────────────────────────────────────

def _java_major(home: Path) -> int:
    release = home / "release"
    try:
        text = release.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    match = re.search(r'JAVA_VERSION="(\d+)', text)
    return int(match.group(1)) if match else 0


def find_java(required: int) -> Path | None:
    """Procura um JDK >= required: JAVA_HOME, ferramentas do Rafael e pastas usuais."""
    candidates: list[Path] = []
    if os.environ.get("JAVA_HOME"):
        candidates.append(Path(os.environ["JAVA_HOME"]))
    bases = [TOOLS_DIR]
    for env in ("ProgramFiles", "ProgramW6432"):
        if os.environ.get(env):
            base = Path(os.environ[env])
            bases += [base / "Eclipse Adoptium", base / "Java", base / "Microsoft", base / "Zulu", base / "Amazon Corretto"]
    for base in bases:
        if base.is_dir():
            candidates += sorted(base.glob("jdk*"), reverse=True)
    for home in candidates:
        if (home / "bin" / ("java.exe" if os.name == "nt" else "java")).is_file() and _java_major(home) >= required:
            return home
    return None


def setup_java(required: int = 25) -> dict[str, Any]:
    """Baixa um JDK Temurin portátil para ~/.rafael/tools, conferindo o SHA-256."""
    existing = find_java(required)
    if existing:
        return {"ok": True, "java_home": str(existing), "message": f"JDK {required}+ já disponível."}
    if os.name != "nt":
        return {"ok": False, "message": "O download automático do JDK só está pronto para Windows."}
    with urllib.request.urlopen(ADOPTIUM_ASSETS.format(java=required), timeout=30) as response:  # nosec B310 - URL fixa https
        assets = json.load(response)
    package = assets[0]["binary"]["package"]
    url, expected, filename = package["link"], package["checksum"], package["name"]
    if not url.startswith("https://") or not filename.endswith(".zip"):
        return {"ok": False, "message": "Resposta inesperada do Adoptium; download cancelado."}
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    archive = TOOLS_DIR / filename
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as response, archive.open("wb") as out:  # nosec B310 - link do Adoptium
        for block in iter(lambda: response.read(1 << 20), b""):
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != expected:
        archive.unlink(missing_ok=True)
        return {"ok": False, "message": "SHA-256 do JDK não confere; arquivo apagado."}
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.namelist():
            target = (TOOLS_DIR / member).resolve()
            if TOOLS_DIR.resolve() not in target.parents and target != TOOLS_DIR.resolve():
                return {"ok": False, "message": "Zip do JDK com caminho inválido; extração cancelada."}
        bundle.extractall(TOOLS_DIR)
    archive.unlink(missing_ok=True)
    home = find_java(required)
    if not home:
        return {"ok": False, "message": "JDK baixado, mas não encontrei o java dentro dele."}
    return {"ok": True, "java_home": str(home), "message": f"JDK {_java_major(home)} pronto em {home}."}


def build_project(project_path: str, task: str = "build") -> dict[str, Any]:
    root = Path(project_path).expanduser().resolve()
    gradlew = root / ("gradlew.bat" if os.name == "nt" else "gradlew")
    if not (root / "build.gradle").is_file() or not gradlew.is_file():
        return {"ok": False, "message": "Não é um projeto NeoForge do Rafael (falta build.gradle/gradlew)."}
    if task not in {"build", "compileJava"}:
        return {"ok": False, "message": "Tarefa não permitida. Use build ou compileJava."}
    properties = (root / "gradle.properties").read_text(encoding="utf-8")
    version = re.search(r"^minecraft_version=(\S+)", properties, re.M)
    required = TARGETS.get(version.group(1) if version else LATEST, TARGETS[LATEST])["java"]
    java_home = find_java(required)
    if not java_home:
        return {"ok": False, "needs_java": required,
                "message": f"Precisa de JDK {required}. Peça 'action=setup_java' para eu baixar um portátil."}
    env = {**os.environ, "JAVA_HOME": str(java_home)}
    env["PATH"] = str(java_home / "bin") + os.pathsep + env.get("PATH", "")
    # Sem daemon: o Gradle não fica ocupando ~2 GB de RAM depois do build.
    command = [str(gradlew), task, "--console=plain", "--no-daemon"]
    try:
        completed = subprocess.run(  # nosec B603 - gradlew do próprio projeto, sem shell, args fixos
            command, cwd=root, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=BUILD_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": f"Build passou de {BUILD_TIMEOUT_S // 60} minutos e foi interrompido."}
    output = (completed.stdout + "\n" + completed.stderr).strip()
    jars = sorted(str(p) for p in (root / "build" / "libs").glob("*.jar")) if completed.returncode == 0 else []
    errors = [line for line in output.splitlines() if ": error:" in line or "FAILURE" in line][:15]
    return {
        "ok": completed.returncode == 0, "task": task, "java_home": str(java_home), "jars": jars,
        "errors": errors, "log_tail": output[-2500:],
        "message": ("Build concluído: " + ", ".join(jars)) if completed.returncode == 0 else "Build falhou; veja errors/log_tail.",
    }


def minecraft_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    return (Path(appdata) / ".minecraft") if appdata else (Path.home() / ".minecraft")


def install_jar(project_path: str, mods_dir: str = "", overwrite: bool = False) -> dict[str, Any]:
    """Copia o .jar compilado para a pasta de mods (não apaga nada que já esteja lá)."""
    root = Path(project_path).expanduser().resolve()
    jars = sorted((root / "build" / "libs").glob("*.jar"), key=lambda p: p.stat().st_mtime, reverse=True)
    jars = [jar for jar in jars if not jar.name.endswith(("-sources.jar", "-javadoc.jar"))]
    if not jars:
        return {"ok": False, "message": "Nenhum .jar em build/libs. Rode action=build primeiro."}
    jar = jars[0]
    game_dir = minecraft_dir()
    target_dir = Path(mods_dir).expanduser().resolve() if mods_dir else game_dir / "mods"
    if target_dir.name.lower() != "mods":
        return {"ok": False, "message": "Por segurança, só copio para uma pasta chamada 'mods'."}
    destination = target_dir / jar.name
    if destination.exists() and not overwrite:
        return {"ok": False, "exists": str(destination),
                "message": "Já existe um .jar com esse nome na pasta de mods; use overwrite=true para substituir."}
    target_dir.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_name(destination.name + ".rafael_tmp")
    tmp.write_bytes(jar.read_bytes())
    tmp.replace(destination)
    props = (root / "gradle.properties").read_text(encoding="utf-8") if (root / "gradle.properties").is_file() else ""
    neo = re.search(r"^neo_version=(\S+)", props, re.M)
    neo_version = neo.group(1) if neo else ""
    neoforge_installed = bool(neo_version) and any((game_dir / "versions").glob(f"neoforge-{neo_version}*"))
    note = "" if neoforge_installed else (
        f" Atenção: não achei o NeoForge {neo_version} instalado em {game_dir / 'versions'}; "
        "instale-o pelo instalador oficial (neoforged.net) para o mod carregar."
    )
    return {"ok": True, "installed": str(destination), "neoforge_installed": neoforge_installed,
            "message": f"Mod copiado para {destination}.{note}"}


def check_versions() -> dict[str, Any]:
    """Consulta (só leitura) a versão mais nova do NeoForge para o Minecraft suportado."""
    with urllib.request.urlopen(NEOFORGE_MAVEN, timeout=20) as response:  # nosec B310 - URL fixa https
        xml = response.read().decode("utf-8", errors="replace")
    versions = re.findall(r"<version>([^<]+)</version>", xml)
    report = {}
    for mc, target in TARGETS.items():
        prefix = mc + "."
        same_line = [v for v in versions if v.startswith(prefix) and "beta" not in v and "alpha" not in v]
        newest = max(same_line, key=lambda v: [int(p) if p.isdigit() else 0 for p in v.split(".")], default=None)
        report[mc] = {"bundled": target["neo_version"], "latest": newest,
                      "update_available": bool(newest and newest != target["neo_version"])}
    return {"ok": True, "targets": report, "latest_overall": versions[-1] if versions else None}

