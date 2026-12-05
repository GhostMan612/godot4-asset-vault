# Vault-added stub (not upstream): the vendored SELODEV Dungeon Starter
# ships without addons/, so the scene cannot load as vendored. This stub
# preserves only the interface the scene needs — the exported properties
# the scene sets on each enemy's Brain node (chase_speed) plus detect_radius,
# named as a Brain tunable in the vendored MAKE-IT-YOURS.md — and implements
# no AI. The detect_radius default is a vault-chosen placeholder. Added by
# the vault to make the vendored demo loadable; not upstream.
# Upstream: seloc0des/godot-enemy-ai-lite.
extends Node


@export var chase_speed: float = 100.0
@export var detect_radius: float = 200.0
