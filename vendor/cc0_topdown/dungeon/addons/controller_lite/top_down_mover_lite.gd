# Vault-added stub (not upstream): the vendored SELODEV Dungeon Starter
# ships without addons/, so the scene cannot load as vendored. This stub
# preserves only the interface the scene needs — the exported properties
# the scene sets on the Player's Mover node (speed, save_id) — and
# implements no movement. Added by the vault to make the vendored demo
# loadable; not upstream. Upstream: seloc0des/godot-controller-lite.
extends Node


@export var speed: float = 150.0
@export var save_id: String = ""
