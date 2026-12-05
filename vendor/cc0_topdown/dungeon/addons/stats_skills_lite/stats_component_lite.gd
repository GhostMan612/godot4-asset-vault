# Vault-added stub (not upstream): the vendored SELODEV Dungeon Starter
# ships without addons/, so the scene cannot load as vendored. This stub
# preserves only the interface the scene needs — the exported property the
# scene sets on the Player's Stats node (definitions, the array of stat
# resources) — and implements no stat computation. Added by the vault to
# make the vendored demo loadable; not upstream.
# Upstream: seloc0des/godot-stats-skills-lite.
extends Node


@export var definitions: Array[Resource] = []
