# Vault-added stub (not upstream): the vendored SELODEV Dungeon Starter
# ships without game/dungeon/*.gd, so the scene cannot load as vendored.
# This stub preserves only the interface the scene needs — a CanvasLayer
# script with no exported properties set on it — and implements no gameplay
# (no heart display, no Save/Load wiring). Added by the vault to make the
# vendored demo loadable; not upstream.
extends CanvasLayer
