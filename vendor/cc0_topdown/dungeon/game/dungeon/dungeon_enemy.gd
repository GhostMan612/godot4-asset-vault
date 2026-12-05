# Vault-added stub (not upstream): the vendored SELODEV Dungeon Starter
# ships without game/dungeon/*.gd, so the scene cannot load as vendored.
# This stub preserves only the interface the scene needs — the exported
# properties the scene sets on each enemy (enemy_id, loot_table) — and
# implements no gameplay. Added by the vault to make the vendored demo
# loadable; not upstream.
extends CharacterBody2D


@export var enemy_id: String = ""
@export var loot_table: Resource = null
