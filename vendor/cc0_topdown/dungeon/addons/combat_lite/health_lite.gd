# Vault-added stub (not upstream): the vendored SELODEV Dungeon Starter
# ships without addons/, so the scene cannot load as vendored. This stub
# preserves only the interface the scene needs — the exported properties
# the scene sets on each Health node (max_health, flash_on_hit) — and
# implements no damage, healing, or death behavior. Added by the vault to
# make the vendored demo loadable; not upstream.
# Upstream: seloc0des/godot-combat-lite.
extends Node


@export var max_health: float = 100.0
@export var flash_on_hit: bool = true
