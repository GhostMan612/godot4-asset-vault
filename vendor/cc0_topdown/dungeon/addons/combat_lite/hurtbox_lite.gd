# Vault-added stub (not upstream): the vendored SELODEV Dungeon Starter
# ships without addons/, so the scene cannot load as vendored. This stub
# preserves only the interface the scene needs — the exported property the
# scene sets on each Hurt node (team) — and implements no hit detection.
# Added by the vault to make the vendored demo loadable; not upstream.
# Upstream: seloc0des/godot-combat-lite.
extends Area2D


@export var team: int = 0
